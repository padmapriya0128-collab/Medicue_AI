import hashlib
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import KnowledgeChunk, KnowledgeDocument
from app.services.retrieval import tokenize


class KnowledgeDocumentExistsError(Exception):
    def __init__(self, document_id: str):
        self.document_id = document_id
        super().__init__("Knowledge document already exists.")


def compute_content_hash(content: str) -> str:
    return hashlib.sha256(content.strip().encode("utf-8")).hexdigest()


def split_text_chunks(
    text: str, chunk_size: int, overlap: int
) -> list[tuple[str, int, int]]:
    text = text.strip()
    if not text:
        return []

    chunks: list[tuple[str, int, int]] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            window = text[start:end]
            boundary = max(
                window.rfind("\n\n"),
                window.rfind(". "),
                window.rfind(".\n"),
            )
            if boundary >= chunk_size // 3:
                end = start + boundary + (2 if window[boundary : boundary + 2] == ". " else 1)
        piece = text[start:end].strip()
        if piece:
            chunks.append((piece, start, end))
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


async def ingest_document(
    db: AsyncSession,
    title: str,
    source: str,
    category: str,
    content: str,
    version: int,
    chunk_size: int,
    chunk_overlap: int,
) -> KnowledgeDocument:
    content = content.strip()
    content_hash = compute_content_hash(content)

    existing = await db.execute(
        select(KnowledgeDocument).where(KnowledgeDocument.content_hash == content_hash).limit(1)
    )
    existing_document = existing.scalar_one_or_none()
    if existing_document is not None:
        raise KnowledgeDocumentExistsError(str(existing_document.id))

    chunks = split_text_chunks(content, chunk_size, chunk_overlap)
    document = KnowledgeDocument(
        title=title.strip(),
        source=source.strip(),
        category=category.strip(),
        content=content,
        version=version,
        content_hash=content_hash,
        chunk_count=len(chunks),
    )
    db.add(document)
    await db.flush()

    for index, (chunk, start, end) in enumerate(chunks):
        db.add(
            KnowledgeChunk(
                document_id=document.id,
                chunk_index=index,
                content=chunk,
                char_start=start,
                char_end=end,
                token_count=len(tokenize(chunk)),
                chunk_metadata={"charStart": start, "charEnd": end},
            )
        )

    await db.commit()
    await db.refresh(document)
    return document