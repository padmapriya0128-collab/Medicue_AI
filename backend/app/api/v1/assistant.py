import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMService, get_llm_service
from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.models.user import AssistantConversation, ChatMessage, User
from app.schemas.auth import (
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationResponse,
    CitationResponse,
    ChatMessageResponse,
    SendMessageRequest,
    SendMessageResponse,
)
from app.services.assistant import process_message

router = APIRouter()


def _to_message_response(message: ChatMessage) -> ChatMessageResponse:
    citations = [
        CitationResponse(**citation)
        for citation in (message.citations or [])
    ]
    return ChatMessageResponse(
        id=str(message.id),
        conversationId=str(message.conversation_id),
        role=message.role,
        status=message.status,
        content=message.content,
        citations=citations,
        errorMessage=message.error_message,
        createdAt=message.created_at.isoformat(),
    )


async def _get_conversation_or_404(
    db: AsyncSession, conversation_id: str, user: User
) -> AssistantConversation:
    try:
        parsed_id = uuid.UUID(conversation_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    result = await db.execute(
        select(AssistantConversation).where(
            AssistantConversation.id == parsed_id,
            AssistantConversation.user_id == user.id,
        )
    )
    conversation = result.scalar_one_or_none()
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return conversation


async def _list_conversations(
    db: AsyncSession, user: User
) -> list[ConversationResponse]:
    result = await db.execute(
        select(AssistantConversation)
        .where(AssistantConversation.user_id == user.id)
        .order_by(AssistantConversation.updated_at.desc())
    )
    conversations = result.scalars().all()
    if not conversations:
        return []

    counts_result = await db.execute(
        select(ChatMessage.conversation_id, func.count())
        .where(
            ChatMessage.conversation_id.in_([conversation.id for conversation in conversations])
        )
        .group_by(ChatMessage.conversation_id)
    )
    counts = {row[0]: row[1] for row in counts_result.all()}

    return [
        ConversationResponse(
            id=str(conversation.id),
            title=conversation.title,
            messageCount=counts.get(conversation.id, 0),
            createdAt=conversation.created_at.isoformat(),
            updatedAt=conversation.updated_at.isoformat(),
        )
        for conversation in conversations
    ]


async def _get_conversation_detail(
    db: AsyncSession, conversation: AssistantConversation
) -> ConversationDetailResponse:
    result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.conversation_id == conversation.id)
        .order_by(ChatMessage.created_at, ChatMessage.id)
    )
    messages = result.scalars().all()
    return ConversationDetailResponse(
        id=str(conversation.id),
        title=conversation.title,
        messageCount=len(messages),
        createdAt=conversation.created_at.isoformat(),
        updatedAt=conversation.updated_at.isoformat(),
        messages=[_to_message_response(message) for message in messages],
    )


@router.post(
    "/patient/assistant/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_patient_conversation(
    request: ConversationCreateRequest | None = None,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    title = (request.title if request else None) or "New conversation"
    conversation = AssistantConversation(
        user_id=current_user.id, title=title[:255]
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return ConversationResponse(
        id=str(conversation.id),
        title=conversation.title,
        messageCount=0,
        createdAt=conversation.created_at.isoformat(),
        updatedAt=conversation.updated_at.isoformat(),
    )


@router.get(
    "/patient/assistant/conversations",
    response_model=list[ConversationResponse],
)
async def list_patient_conversations(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    return await _list_conversations(db, current_user)


@router.get(
    "/patient/assistant/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
)
async def get_patient_conversation(
    conversation_id: str,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    conversation = await _get_conversation_or_404(
        db, conversation_id, current_user
    )
    return await _get_conversation_detail(db, conversation)


@router.post(
    "/patient/assistant/conversations/{conversation_id}/messages",
    response_model=SendMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_patient_message(
    conversation_id: str,
    request: SendMessageRequest,
    current_user: User = Depends(require_role(["patient"])),
    llm: LLMService = Depends(get_llm_service),
    db: AsyncSession = Depends(get_db),
):
    conversation = await _get_conversation_or_404(
        db, conversation_id, current_user
    )
    user_message, assistant_message = await process_message(
        db, conversation, request.content, llm
    )
    return SendMessageResponse(
        conversationId=str(conversation.id),
        userMessage=_to_message_response(user_message),
        assistantMessage=_to_message_response(assistant_message),
    )


@router.post(
    "/doctor/assistant/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_doctor_conversation(
    request: ConversationCreateRequest | None = None,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    title = (request.title if request else None) or "New conversation"
    conversation = AssistantConversation(
        user_id=current_user.id, title=title[:255]
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return ConversationResponse(
        id=str(conversation.id),
        title=conversation.title,
        messageCount=0,
        createdAt=conversation.created_at.isoformat(),
        updatedAt=conversation.updated_at.isoformat(),
    )


@router.get(
    "/doctor/assistant/conversations",
    response_model=list[ConversationResponse],
)
async def list_doctor_conversations(
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    return await _list_conversations(db, current_user)


@router.get(
    "/doctor/assistant/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
)
async def get_doctor_conversation(
    conversation_id: str,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    conversation = await _get_conversation_or_404(
        db, conversation_id, current_user
    )
    return await _get_conversation_detail(db, conversation)


@router.post(
    "/doctor/assistant/conversations/{conversation_id}/messages",
    response_model=SendMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_doctor_message(
    conversation_id: str,
    request: SendMessageRequest,
    current_user: User = Depends(require_role(["doctor"])),
    llm: LLMService = Depends(get_llm_service),
    db: AsyncSession = Depends(get_db),
):
    conversation = await _get_conversation_or_404(
        db, conversation_id, current_user
    )
    user_message, assistant_message = await process_message(
        db, conversation, request.content, llm
    )
    return SendMessageResponse(
        conversationId=str(conversation.id),
        userMessage=_to_message_response(user_message),
        assistantMessage=_to_message_response(assistant_message),
    )