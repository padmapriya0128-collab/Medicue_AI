import hmac
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.core.config import settings
from app.core.database import get_db
from app.models.user import KnowledgeDocument, User
from app.schemas.auth import (
    ErrorResponse,
    KnowledgeDocumentCreateRequest,
    KnowledgeDocumentResponse,
)
from app.services.knowledge import (
    KnowledgeDocumentExistsError,
    ingest_document,
)

router = APIRouter()


async def require_ingestion_token(
    x_ingestion_token: Optional[str] = Header(default=None, alias="X-Ingestion-Token"),
    authorization: Optional[str] = Header(default=None),
) -> None:
    expected = settings.KNOWLEDGE_INGESTION_TOKEN
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Knowledge ingestion is not configured.",
        )

    token = x_ingestion_token
    if not token and authorization:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() == "bearer":
            token = value

    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unauthorized.",
        )


def _to_response(document: KnowledgeDocument) -> KnowledgeDocumentResponse:
    return KnowledgeDocumentResponse(
        id=str(document.id),
        title=document.title,
        source=document.source,
        category=document.category,
        version=document.version,
        isActive=document.is_active,
        chunkCount=document.chunk_count,
        createdAt=document.created_at.isoformat(),
        updatedAt=document.updated_at.isoformat(),
        deactivatedAt=(
            document.deactivated_at.isoformat()
            if document.deactivated_at
            else None
        ),
    )


@router.post(
    "/knowledge/documents",
    response_model=KnowledgeDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_knowledge_document(
    request: KnowledgeDocumentCreateRequest,
    _: None = Depends(require_ingestion_token),
    db: AsyncSession = Depends(get_db),
):
    try:
        document = await ingest_document(
            db,
            title=request.title,
            source=request.source,
            category=request.category,
            content=request.content,
            version=request.version,
            chunk_size=settings.RAG_CHUNK_SIZE,
            chunk_overlap=settings.RAG_CHUNK_OVERLAP,
        )
    except KnowledgeDocumentExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Knowledge document already exists (id={exc.document_id}).",
        )
    return _to_response(document)


@router.get(
    "/knowledge/documents",
    response_model=list[KnowledgeDocumentResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_knowledge_documents(
    active: bool = Query(default=True),
    current_user: User = Depends(require_role(["patient", "doctor"])),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(KnowledgeDocument)
        .where(KnowledgeDocument.is_active.is_(active))
        .order_by(KnowledgeDocument.created_at.desc())
    )
    return [_to_response(document) for document in result.scalars().all()]


@router.get(
    "/knowledge/documents/{document_id}",
    response_model=KnowledgeDocumentResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_knowledge_document(
    document_id: str,
    current_user: User = Depends(require_role(["patient", "doctor"])),
    db: AsyncSession = Depends(get_db),
):
    try:
        parsed_id = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge document not found.",
        )
    result = await db.execute(
        select(KnowledgeDocument).where(KnowledgeDocument.id == parsed_id)
    )
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge document not found.",
        )
    return _to_response(document)


@router.post(
    "/knowledge/documents/{document_id}/deactivate",
    response_model=KnowledgeDocumentResponse,
)
async def deactivate_knowledge_document(
    document_id: str,
    _: None = Depends(require_ingestion_token),
    db: AsyncSession = Depends(get_db),
):
    try:
        parsed_id = uuid.UUID(document_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge document not found.",
        )
    result = await db.execute(
        select(KnowledgeDocument).where(KnowledgeDocument.id == parsed_id)
    )
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge document not found.",
        )
    document.is_active = False
    document.deactivated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(document)
    return _to_response(document)