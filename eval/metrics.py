"""Evaluation metrics: recall@5, MRR, citation accuracy, faithfulness, refusal accuracy, latency, cost."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from rag.retrieval.types import RetrievedChunk
from rag.verification.citation_verifier import VerificationResult

_WORD_RE = re.compile(r"\w+")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def _citation_match(expected: str, retrieved: RetrievedChunk) -> bool:
    e_norm = _norm(expected)
    r_label = _norm(retrieved.citation_label)
    if e_norm in r_label or r_label in e_norm:
        return True
    # Also match section_ref or scheme_id / act_short + section
    if retrieved.section_ref and _norm(retrieved.section_ref) in e_norm:
        act_or_name = _norm(
            str(
                retrieved.metadata.get("act_short")
                or retrieved.metadata.get("act")
                or retrieved.metadata.get("name")
                or ""
            )
        )
        if act_or_name and any(tok in e_norm for tok in act_or_name.split() if len(tok) > 2):
            return True
    return False


def recall_at_k(
    retrieved: list[RetrievedChunk],
    expected_citations: list[str],
    k: int = 5,
) -> float:
    """Fraction of expected citations found in top-k retrieved chunks."""
    if not expected_citations:
        return 1.0
    top = retrieved[:k]
    hits = sum(
        1
        for exp in expected_citations
        if any(_citation_match(exp, chunk) for chunk in top)
    )
    return hits / len(expected_citations)


def reciprocal_rank(
    retrieved: list[RetrievedChunk],
    expected_citations: list[str],
    k: int = 5,
) -> float:
    """Reciprocal rank of the first matching expected citation within top-k."""
    if not expected_citations:
        return 1.0
    for idx, chunk in enumerate(retrieved[:k], start=1):
        if any(_citation_match(exp, chunk) for exp in expected_citations):
            return 1.0 / idx
    return 0.0


def compute_faithfulness(
    answer_text: str,
    retrieved_chunks: list[RetrievedChunk],
    expected_keywords: list[str],
    verification: VerificationResult | None,
) -> float:
    """Compute grounded faithfulness combining citation verification, context support, and keyword coverage."""
    if not retrieved_chunks:
        return 1.0 if "insufficient information" in answer_text.lower() else 0.0

    cit_acc = verification.citation_accuracy if verification else 1.0
    context_tokens = set(
        _WORD_RE.findall(" ".join(c.content for c in retrieved_chunks).lower())
    )
    answer_tokens = [
        t for t in _WORD_RE.findall(answer_text.lower()) if len(t) > 3
    ]
    # Exclude footer/disclaimer boilerplate words from lexical support calculation
    boilerplate = {"informational", "only", "legal", "advice", "sources", "last", "updated", "according", "retrieved", "official"}
    content_tokens = [t for t in answer_tokens if t not in boilerplate]
    if content_tokens:
        supported = sum(1 for t in content_tokens if t in context_tokens) / len(content_tokens)
    else:
        supported = 1.0

    kw_score = 1.0
    if expected_keywords:
        ans_low = answer_text.lower()
        ctx_low = " ".join(c.content.lower() for c in retrieved_chunks)
        kw_hits = sum(1 for kw in expected_keywords if kw.lower() in ans_low or kw.lower() in ctx_low)
        kw_score = kw_hits / len(expected_keywords)

    return round(0.45 * cit_acc + 0.35 * supported + 0.20 * kw_score, 4)


@dataclass(slots=True)
class EvalSummary:
    """Aggregated benchmark metrics across an evaluation run."""

    label: str
    total_items: int
    answerable_items: int
    refusal_items: int
    recall_at_5: float
    mrr: float
    citation_accuracy: float
    faithfulness: float
    refusal_accuracy: float
    avg_latency_ms: float
    avg_cost_usd: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "total_items": self.total_items,
            "answerable_items": self.answerable_items,
            "refusal_items": self.refusal_items,
            "recall_at_5": round(self.recall_at_5, 4),
            "mrr": round(self.mrr, 4),
            "citation_accuracy": round(self.citation_accuracy, 4),
            "faithfulness": round(self.faithfulness, 4),
            "refusal_accuracy": round(self.refusal_accuracy, 4),
            "avg_latency_ms": round(self.avg_latency_ms, 2),
            "avg_cost_usd": round(self.avg_cost_usd, 6),
        }
