"""Retrieval package exports."""

from rag.retrieval.dense import search_dense
from rag.retrieval.hybrid import rrf_fuse, search_hybrid
from rag.retrieval.lexical import search_lexical
from rag.retrieval.live_fallback import (
    BaseLiveFallback,
    GeminiLiveOfficialFallback,
    LiveFallbackResult,
    get_live_fallback,
    is_official_indian_source,
)
from rag.retrieval.reranker import (
    BaseReranker,
    BGEReranker,
    LexicalOverlapReranker,
    get_reranker,
    rerank_chunks,
)
from rag.retrieval.types import RetrievalFilters, RetrievedChunk

__all__ = [
    "BaseLiveFallback",
    "BaseReranker",
    "BGEReranker",
    "GeminiLiveOfficialFallback",
    "LexicalOverlapReranker",
    "LiveFallbackResult",
    "RetrievalFilters",
    "RetrievedChunk",
    "get_live_fallback",
    "get_reranker",
    "is_official_indian_source",
    "rerank_chunks",
    "rrf_fuse",
    "search_dense",
    "search_hybrid",
    "search_lexical",
]
