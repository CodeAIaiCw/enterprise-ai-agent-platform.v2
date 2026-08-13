"""Embeddings + pgvector semantic retrieval."""
from __future__ import annotations

import logging
import os
from functools import lru_cache

from fastembed import TextEmbedding
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from models import KnowledgeDocument

log = logging.getLogger(__name__)

_MODEL_NAME = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")


@lru_cache(maxsize=1)
def _embedder() -> TextEmbedding:
    log.info("Loading FastEmbed model %s", _MODEL_NAME)
    return TextEmbedding(model_name=_MODEL_NAME)


def embed_text(text_in: str) -> list[float]:
    """Return a single embedding vector for the given text."""
    emb = list(_embedder().embed([text_in]))[0]
    return emb.tolist()


def embed_batch(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in _embedder().embed(texts)]


async def semantic_search(
    session: AsyncSession, query: str, k: int = 5
) -> list[tuple[KnowledgeDocument, float]]:
    """Return top-k (doc, similarity) tuples using cosine similarity via pgvector."""
    query_vec = embed_text(query)
    # cosine distance in pgvector: <=>. similarity = 1 - distance
    stmt = (
        select(
            KnowledgeDocument,
            (1 - KnowledgeDocument.embedding.cosine_distance(query_vec)).label("similarity"),
        )
        .where(KnowledgeDocument.embedding.is_not(None))
        .order_by(KnowledgeDocument.embedding.cosine_distance(query_vec))
        .limit(k)
    )
    rows = (await session.execute(stmt)).all()
    return [(row[0], float(row[1])) for row in rows]


async def count_documents(session: AsyncSession) -> int:
    result = await session.execute(text("SELECT COUNT(*) FROM knowledge_documents"))
    return int(result.scalar_one())
