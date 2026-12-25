from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMUnavailableError
from app.ai.prompt import (
    EMERGENCY_GUIDANCE,
    INSUFFICIENT_EVIDENCE_MESSAGE,
    build_assistant_messages,
    classify_question,
    is_emergency_question,
)
from app.core.config import settings
from app.models.user import ChatMessage
from app.services.retrieval import retrieve_passages


def _citation(passage) -> dict:
    return {
        "id": passage.chunk_id,
        "documentId": passage.document_id,
        "title": passage.title,
        "source": passage.source,
        "chunkIndex": passage.chunk_index,
        "relevanceScore": passage.score,
    }


async def process_message(
    db: AsyncSession,
    conversation,
    question: str,
    llm,
) -> tuple[ChatMessage, ChatMessage]:
    user_message = ChatMessage(
        conversation_id=conversation.id,
        role="user",
        status="completed",
        content=question,
    )
    db.add(user_message)
    await db.flush()

    citations: list[dict] = []

    if is_emergency_question(question):
        assistant_message = ChatMessage(
            conversation_id=conversation.id,
            role="assistant",
            status="emergency_guidance",
            content=EMERGENCY_GUIDANCE,
            citations=[],
        )
    else:
        category = classify_question(question)
        passages = []

        if category != "app_usage":
            raw_passages = await retrieve_passages(
                db, question, settings.RAG_MAX_CHUNKS
            )
            min_score = max(settings.RAG_MIN_SCORE, 0.0)
            passages = [p for p in raw_passages if p.score > min_score]
            citations = [_citation(passage) for passage in passages]

        # Only return the insufficient-evidence fallback when the question is
        # outside health/MediCue scope AND has no relevant knowledge-base match.
        if category == "out_of_scope" and not passages:
            assistant_message = ChatMessage(
                conversation_id=conversation.id,
                role="assistant",
                status="insufficient_evidence",
                content=INSUFFICIENT_EVIDENCE_MESSAGE,
                citations=[],
            )
        else:
            effective_category = "general_health" if category == "out_of_scope" else category
            try:
                answer = await llm.generate(
                    build_assistant_messages(
                        question,
                        category=effective_category,
                        passages=passages,
                    )
                )
                assistant_message = ChatMessage(
                    conversation_id=conversation.id,
                    role="assistant",
                    status="completed",
                    content=answer,
                    citations=citations,
                )
            except LLMUnavailableError as exc:
                assistant_message = ChatMessage(
                    conversation_id=conversation.id,
                    role="assistant",
                    status="model_unavailable",
                    content=None,
                    citations=citations,
                    error_message=str(exc),
                )
            except Exception:
                assistant_message = ChatMessage(
                    conversation_id=conversation.id,
                    role="assistant",
                    status="failed",
                    content=None,
                    citations=citations,
                    error_message=(
                        "Assistant is temporarily unavailable. Please try again later."
                    ),
                )

    db.add(assistant_message)
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(assistant_message)
    return user_message, assistant_message