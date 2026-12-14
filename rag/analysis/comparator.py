"""Semantic document comparison and internal contradiction detection."""

from __future__ import annotations

import math
import re
from typing import Any

from ingestion.embedder import BaseEmbedder, DeterministicHashEmbedder
from rag.analysis.clauses import classify_clause, split_clauses
from rag.verification.safety import sanitize_untrusted_text

_WORD_RE = re.compile(r"\w+")
_DURATION_RE = re.compile(r"\b(\d+)\s*(days?|months?|years?)\b", re.IGNORECASE)
_MONEY_NUM_RE = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]+)", re.IGNORECASE)
_CITY_RE = re.compile(
    r"\b(?:Mumbai|Delhi|New\s+Delhi|Bengaluru|Bangalore|Chennai|Kolkata|Hyderabad|Pune|Ahmedabad)\b",
    re.IGNORECASE,
)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def _jaccard(a: str, b: str) -> float:
    ta = set(_WORD_RE.findall(a.lower()))
    tb = set(_WORD_RE.findall(b.lower()))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _describe_semantic_shift(text_a: str, text_b: str) -> list[str]:
    notes: list[str] = []
    durs_a = _DURATION_RE.findall(text_a)
    durs_b = _DURATION_RE.findall(text_b)
    if durs_a != durs_b and (durs_a or durs_b):
        notes.append(f"Duration changed from {durs_a} to {durs_b}")

    mon_a = _MONEY_NUM_RE.findall(text_a)
    mon_b = _MONEY_NUM_RE.findall(text_b)
    if mon_a != mon_b and (mon_a or mon_b):
        notes.append(f"Monetary amount changed from {mon_a} to {mon_b}")

    cit_a = [c.lower() for c in _CITY_RE.findall(text_a)]
    cit_b = [c.lower() for c in _CITY_RE.findall(text_b)]
    if cit_a != cit_b and (cit_a or cit_b):
        notes.append(f"Location/jurisdiction changed from {cit_a} to {cit_b}")

    neg_a = bool(re.search(r"\b(?:not|never|without|no)\b", text_a, re.I))
    neg_b = bool(re.search(r"\b(?:not|never|without|no)\b", text_b, re.I))
    if neg_a != neg_b:
        notes.append("Negation / obligation polarity flipped between Document A and Document B")

    if not notes:
        notes.append("Substantive wording or obligations modified while retaining similar topic")
    return notes


def compare_documents_semantic(
    doc_a: str,
    doc_b: str,
    *,
    embedder: BaseEmbedder | None = None,
) -> dict[str, Any]:
    """Perform clause-level semantic alignment and diff between two legal documents."""
    clauses_a = split_clauses(sanitize_untrusted_text(doc_a))
    clauses_b = split_clauses(sanitize_untrusted_text(doc_b))
    active_embedder = embedder or DeterministicHashEmbedder(dim=1024)

    embs_a = active_embedder.embed_texts([c["text"] for c in clauses_a]) if clauses_a else []
    embs_b = active_embedder.embed_texts([c["text"] for c in clauses_b]) if clauses_b else []

    matched_b: set[int] = set()
    diffs: list[dict[str, Any]] = []

    for i, ca in enumerate(clauses_a):
        best_j = -1
        best_sim = -1.0
        type_a = classify_clause(ca["text"])

        for j, cb in enumerate(clauses_b):
            if j in matched_b:
                continue
            cos = _cosine(embs_a[i], embs_b[j])
            jac = _jaccard(ca["text"], cb["text"])
            type_bonus = 0.15 if type_a != "general" and type_a == classify_clause(cb["text"]) else 0.0
            sim = 0.6 * cos + 0.4 * jac + type_bonus
            if sim > best_sim:
                best_sim = sim
                best_j = j

        if best_j != -1 and best_sim >= 0.42:
            matched_b.add(best_j)
            cb = clauses_b[best_j]
            norm_a = " ".join(ca["text"].split())
            norm_b = " ".join(cb["text"].split())
            if norm_a == norm_b:
                status = "unchanged"
                changes: list[str] = []
            else:
                status = "modified"
                changes = _describe_semantic_shift(norm_a, norm_b)
            diffs.append(
                {
                    "status": status,
                    "clause_type": type_a,
                    "similarity": round(min(1.0, best_sim), 3),
                    "doc_a_clause": ca["clause_id"],
                    "doc_b_clause": cb["clause_id"],
                    "changes": changes,
                    "doc_a_excerpt": norm_a[:220],
                    "doc_b_excerpt": norm_b[:220],
                }
            )
        else:
            diffs.append(
                {
                    "status": "removed_in_b",
                    "clause_type": type_a,
                    "similarity": 0.0,
                    "doc_a_clause": ca["clause_id"],
                    "doc_b_clause": None,
                    "changes": ["Clause present in Document A was removed in Document B"],
                    "doc_a_excerpt": ca["text"][:220],
                    "doc_b_excerpt": None,
                }
            )

    for j, cb in enumerate(clauses_b):
        if j not in matched_b:
            diffs.append(
                {
                    "status": "added_in_b",
                    "clause_type": classify_clause(cb["text"]),
                    "similarity": 0.0,
                    "doc_a_clause": None,
                    "doc_b_clause": cb["clause_id"],
                    "changes": ["New clause added in Document B"],
                    "doc_a_excerpt": None,
                    "doc_b_excerpt": cb["text"][:220],
                }
            )

    modified_count = sum(1 for d in diffs if d["status"] == "modified")
    added_count = sum(1 for d in diffs if d["status"] == "added_in_b")
    removed_count = sum(1 for d in diffs if d["status"] == "removed_in_b")

    return {
        "summary": {
            "doc_a_clauses": len(clauses_a),
            "doc_b_clauses": len(clauses_b),
            "modified": modified_count,
            "added": added_count,
            "removed": removed_count,
            "unchanged": len(diffs) - modified_count - added_count - removed_count,
        },
        "diffs": diffs,
    }


def detect_document_contradictions(document: str) -> dict[str, Any]:
    """Detect internal inconsistencies (notice periods, jurisdiction cities, liability caps, irrevocability)."""
    clauses = split_clauses(sanitize_untrusted_text(document))
    contradictions: list[dict[str, Any]] = []

    # 1. Conflicting termination notice periods
    term_notices: list[tuple[str, str]] = []
    for cl in clauses:
        if classify_clause(cl["text"]) == "termination" or "notice" in cl["text"].lower():
            for num, unit in _DURATION_RE.findall(cl["text"]):
                term_notices.append((cl["clause_id"], f"{num} {unit.lower()}"))
    distinct_notices = {d for _, d in term_notices}
    if len(distinct_notices) > 1:
        contradictions.append(
            {
                "type": "conflicting_notice_periods",
                "severity": "high",
                "clauses": [cid for cid, _ in term_notices],
                "explanation": f"Conflicting notice/duration terms found across clauses: {sorted(distinct_notices)}.",
            }
        )

    # 2. Conflicting jurisdiction cities
    juris_cities: list[tuple[str, str]] = []
    for cl in clauses:
        if classify_clause(cl["text"]) == "jurisdiction":
            for city in _CITY_RE.findall(cl["text"]):
                juris_cities.append((cl["clause_id"], city.title()))
    distinct_cities = {c for _, c in juris_cities}
    if len(distinct_cities) > 1:
        contradictions.append(
            {
                "type": "conflicting_jurisdiction",
                "severity": "high",
                "clauses": [cid for cid, _ in juris_cities],
                "explanation": f"Exclusive jurisdiction refers to multiple conflicting cities: {sorted(distinct_cities)}.",
            }
        )

    # 3. Capped liability vs uncapped indemnity
    capped = [cl["clause_id"] for cl in clauses if "cap" in cl["text"].lower() or "shall not exceed" in cl["text"].lower()]
    uncapped = [cl["clause_id"] for cl in clauses if "unlimited" in cl["text"].lower() or "without cap" in cl["text"].lower()]
    if capped and uncapped:
        contradictions.append(
            {
                "type": "liability_cap_vs_uncapped_indemnity",
                "severity": "high",
                "clauses": capped + uncapped,
                "explanation": "One clause caps aggregate liability while another imposes unlimited/uncapped indemnity without an explicit carve-out.",
            }
        )

    # 4. Irrevocable vs terminable at convenience
    irrevocable = [cl["clause_id"] for cl in clauses if "irrevocable" in cl["text"].lower() or "non-terminable" in cl["text"].lower()]
    terminable = [cl["clause_id"] for cl in clauses if "at convenience" in cl["text"].lower() or "without cause" in cl["text"].lower()]
    if irrevocable and terminable:
        contradictions.append(
            {
                "type": "irrevocable_vs_terminable_at_convenience",
                "severity": "medium",
                "clauses": irrevocable + terminable,
                "explanation": "Agreement describes rights/term as irrevocable while also allowing termination for convenience/without cause.",
            }
        )

    # 5. Conflicting confidentiality / data retention vs consent withdrawal
    indefinite_ret = [cl["clause_id"] for cl in clauses if "retain indefinitely" in cl["text"].lower() or "perpetual" in cl["text"].lower()]
    erasure_cl = [cl["clause_id"] for cl in clauses if "erasure" in cl["text"].lower() or "delete upon request" in cl["text"].lower()]
    if indefinite_ret and erasure_cl:
        contradictions.append(
            {
                "type": "indefinite_retention_vs_erasure",
                "severity": "medium",
                "clauses": indefinite_ret + erasure_cl,
                "explanation": "Indefinite/perpetual retention clause conflicts with user erasure/deletion rights.",
            }
        )

    return {
        "total_clauses_checked": len(clauses),
        "contradictions_found": len(contradictions),
        "contradictions": contradictions,
    }
