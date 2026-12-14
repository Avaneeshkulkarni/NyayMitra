"""Hybrid retrieval fusing dense + lexical rankings with Reciprocal Rank Fusion (RRF)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from ingestion.embedder import BaseEmbedder
from rag.retrieval.dense import search_dense
from rag.retrieval.lexical import search_lexical
from rag.retrieval.types import RetrievalFilters, RetrievedChunk


def rrf_fuse(
    dense_results: list[RetrievedChunk],
    lexical_results: list[RetrievedChunk],
    *,
    k: int = 60,
    top_k: int = 20,
) -> list[RetrievedChunk]:
    """Fuse dense and lexical ranked lists using Reciprocal Rank Fusion."""
    merged: dict[str, RetrievedChunk] = {}

    for rank, item in enumerate(dense_results, start=1):
        rrf = 1.0 / (k + rank)
        existing = merged.get(item.chunk_id)
        if existing is None:
            merged[item.chunk_id] = item
            item.rrf_score = rrf
        else:
            existing.dense_score = max(existing.dense_score, item.dense_score)
            existing.rrf_score += rrf

    for rank, item in enumerate(lexical_results, start=1):
        rrf = 1.0 / (k + rank)
        existing = merged.get(item.chunk_id)
        if existing is None:
            merged[item.chunk_id] = item
            item.rrf_score = rrf
        else:
            existing.lexical_score = max(existing.lexical_score, item.lexical_score)
            existing.rrf_score += rrf

    fused = list(merged.values())
    fused.sort(key=lambda r: r.rrf_score, reverse=True)
    return fused[:top_k]


def search_hybrid(
    session: Session,
    query: str,
    *,
    embedder: BaseEmbedder | None = None,
    filters: RetrievalFilters | None = None,
    candidate_k: int = 15,
    top_k: int = 15,
    rrf_k: int = 60,
) -> list[RetrievedChunk]:
    """Run dense + lexical search and fuse via Reciprocal Rank Fusion."""
    dense_hits = search_dense(
        session,
        query,
        embedder=embedder,
        filters=filters,
        top_k=candidate_k,
    )
    lexical_hits = search_lexical(
        session,
        query,
        filters=filters,
        top_k=candidate_k,
    )
    return rrf_fuse(dense_hits, lexical_hits, k=rrf_k, top_k=top_k)
