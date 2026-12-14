"""Cross-encoder reranking (BAAI/bge-reranker-v2-m3) with offline fallback and confidence gate."""

from __future__ import annotations

import math
import os
import re
from typing import Protocol

from rag.retrieval.types import RetrievedChunk

_WORD_RE = re.compile(r"\w+")
_STOPWORDS = frozenset(
    {
        "the", "is", "in", "of", "for", "and", "to", "a", "an", "under", "what", "are",
        "how", "who", "when", "where", "which", "does", "do", "can", "explain", "tell",
        "about", "give", "details", "summarize", "rules", "law", "code", "act", "section",
        "article", "scheme", "yojana",
    }
)


class BaseReranker(Protocol):
    """Protocol for query-chunk rerankers returning relevance scores in [0, 1]."""

    def score_pairs(self, query: str, chunks: list[RetrievedChunk]) -> list[float]:
        """Return relevance scores aligned with input chunks."""
        ...


class BGEReranker:
    """Lazy-loading BAAI/bge-reranker-v2-m3 cross-encoder."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3") -> None:
        self.model_name = model_name
        self._model: object | None = None

    def _load(self) -> object:
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name)
        return self._model

    def score_pairs(self, query: str, chunks: list[RetrievedChunk]) -> list[float]:
        if not chunks:
            return []
        model = self._load()
        pairs = [(query, f"{c.citation_label}\n{c.content}") for c in chunks]
        raw_scores = model.predict(pairs)  # type: ignore[attr-defined]
        # Map logits to (0, 1) via sigmoid for uniform confidence thresholding
        return [1.0 / (1.0 + math.exp(-float(s))) for s in raw_scores]


class LexicalOverlapReranker:
    """Deterministic cross-signal reranker for offline tests and lightweight runs."""

    def score_pairs(self, query: str, chunks: list[RetrievedChunk]) -> list[float]:
        q_tokens = {t for t in _WORD_RE.findall(query.lower()) if t not in _STOPWORDS}
        if not q_tokens:
            return [0.0 for _ in chunks]

        scores: list[float] = []
        for chunk in chunks:
            doc_text = f"{chunk.citation_label} {chunk.heading or ''} {chunk.content}".lower()
            doc_tokens = set(_WORD_RE.findall(doc_text))
            overlap = len(q_tokens & doc_tokens) / max(len(q_tokens), 1)
            cit_tokens = {
                t for t in _WORD_RE.findall(chunk.citation_label.lower()) if t not in _STOPWORDS
            }
            cit_hits = q_tokens & cit_tokens
            # Require either a multi-token citation match or >= 25% query overlap to award citation bonus
            cit_bonus = 0.25 if (len(cit_hits) >= 2 or (cit_hits and overlap >= 0.25)) else 0.0
            # Scale RRF/dense prior by overlap so single-word false positives do not clear threshold
            raw_prior = (
                min(chunk.rrf_score * 15.0, 0.2) if chunk.rrf_score > 0 else chunk.dense_score * 0.2
            )
            prior = raw_prior * overlap
            score = min(1.0, overlap * 0.75 + cit_bonus + prior)
            scores.append(score)
        return scores


def get_reranker(
    model_name: str = "BAAI/bge-reranker-v2-m3",
    *,
    prefer_fallback: bool = False,
) -> BaseReranker:
    """Return BGEReranker when available unless offline fallback is requested."""
    if prefer_fallback or os.getenv("NYAYAMITRA_OFFLINE_RERANKER", "").lower() in {"1", "true", "yes"}:
        return LexicalOverlapReranker()
    try:
        import sentence_transformers  # noqa: F401

        return BGEReranker(model_name=model_name)
    except ImportError:
        return LexicalOverlapReranker()


def rerank_chunks(
    query: str,
    chunks: list[RetrievedChunk],
    *,
    reranker: BaseReranker | None = None,
    top_k: int = 5,
    confidence_threshold: float = 0.25,
) -> tuple[list[RetrievedChunk], bool]:
    """Rerank candidate chunks and flag whether top confidence falls below threshold."""
    if not chunks:
        return [], True

    active_reranker = reranker or get_reranker()
    scores = active_reranker.score_pairs(query, chunks)
    for chunk, score in zip(chunks, scores, strict=True):
        chunk.rerank_score = float(score)

    ranked = sorted(chunks, key=lambda c: c.rerank_score, reverse=True)[:top_k]
    low_confidence = ranked[0].rerank_score < confidence_threshold
    return ranked, low_confidence
