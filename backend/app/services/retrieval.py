import math
import re
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import KnowledgeChunk, KnowledgeDocument

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS = {
    "a","about","above","after","again","against","all","am","an","and","any","are","aren't","as","at",
    "be","because","been","before","being","below","between","both","but","by","can't","cannot",
    "could","couldn't","did","didn't","do","does","doesn't","doing","don't","down","during","each",
    "few","for","from","further","had","hadn't","has","hasn't","have","haven't","having","he","he'd",
    "he'll","he's","her","here","here's","hers","herself","him","himself","his","how","how's","i","i'd",
    "i'll","i'm","i've","if","in","into","is","isn't","it","it's","its","itself","let's","me","more",
    "most","mustn't","my","myself","no","nor","not","of","off","on","once","only","or","other","ought",
    "our","ours","ourselves","out","over","own","same","shan't","she","she'd","she'll","she's","should",
    "shouldn't","so","some","such","than","that","that's","the","their","theirs","them","themselves",
    "then","there","there's","these","they","they'd","they'll","they're","they've","this","those",
    "through","to","too","under","until","up","very","was","wasn't","we","we'd","we'll","we're","we've",
    "were","weren't","what","what's","when","when's","where","where's","which","while","who","who's",
    "whom","why","why's","with","won't","would","wouldn't","you","you'd","you'll","you're","you've",
    "your","yours","yourself","yourselves",
}


@dataclass
class RetrievedPassage:
    chunk_id: str
    document_id: str
    title: str
    source: str
    category: str
    chunk_index: int
    content: str
    score: float


def tokenize(text: str) -> list[str]:
    return [token for token in _TOKEN_RE.findall(text.lower()) if token not in _STOPWORDS]


def _bm25_scores(query: str, entries: list[tuple[KnowledgeChunk, KnowledgeDocument]]) -> list[float]:
    tokenized = [tokenize(chunk.content) for chunk, _ in entries]
    lengths = [len(tokens) for tokens in tokenized] or [1]
    average_length = sum(lengths) / len(lengths)
    document_frequency: Counter[str] = Counter()
    for tokens in tokenized:
        document_frequency.update(set(tokens))

    total_documents = len(entries)
    query_terms = set(tokenize(query))
    scores: list[float] = []

    for tokens in tokenized:
        term_frequencies = Counter(tokens)
        score = 0.0
        for term in query_terms:
            df = document_frequency.get(term, 0)
            if df == 0:
                continue
            idf = math.log(1 + (total_documents - df + 0.5) / (df + 0.5))
            frequency = term_frequencies.get(term, 0)
            if frequency == 0:
                continue
            score += idf * frequency * 2.5 / (
                frequency + 1.5 * (0.25 + 0.75 * len(tokens) / average_length)
            )
        scores.append(score)
    return scores


async def retrieve_passages(
    db: AsyncSession, query: str, limit: int
) -> list[RetrievedPassage]:
    result = await db.execute(
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .where(KnowledgeDocument.is_active.is_(True))
        .order_by(KnowledgeChunk.document_id, KnowledgeChunk.chunk_index)
    )
    entries = [(chunk, document) for chunk, document in result.all()]
    if not entries:
        return []

    scores = _bm25_scores(query, entries)
    ranked = sorted(
        zip(entries, scores), key=lambda item: item[1], reverse=True
    )[:limit]

    passages: list[RetrievedPassage] = []
    for (chunk, document), score in ranked:
        if score <= 0:
            continue
        passages.append(
            RetrievedPassage(
                chunk_id=str(chunk.id),
                document_id=str(document.id),
                title=document.title,
                source=document.source,
                category=document.category,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                score=float(score),
            )
        )
    return passages