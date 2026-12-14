"""Contract clause extraction, classification, and explainable Indian-law risk scoring."""

from __future__ import annotations

import re
from typing import Any

from rag.verification.safety import sanitize_untrusted_text

_CLAUSE_SPLIT_RE = re.compile(
    r"(?:^|\n)\s*(?:(?:\d+(?:\.\d+)*\.)|(?:Clause|Section|Article)\s+\d+(?:\.\d+)*[:.\-]?)\s+",
    re.IGNORECASE,
)

_CLAUSE_TYPES: list[tuple[str, tuple[str, ...]]] = [
    ("indemnity", ("indemnify", "indemnification", "hold harmless")),
    ("non_compete", ("non-compete", "non compete", "restraint of trade", "competing business", "solicit")),
    ("termination", ("terminate", "termination", "notice period", "cancellation", "for convenience")),
    ("jurisdiction", ("jurisdiction", "governing law", "courts at", "arbitration", "dispute resolution")),
    ("limitation_of_liability", ("limitation of liability", "liability cap", "aggregate liability", "consequential damages")),
    ("confidentiality", ("confidential", "non-disclosure", "nda", "proprietary information")),
    ("ip_assignment", ("intellectual property", "copyright", "work for hire", "assigns all right")),
    ("data_protection", ("personal data", "privacy", "data fiduciary", "dpdp", "data breach", "consent")),
    ("payment_terms", ("payment", "invoice", "fee", "consideration", "penalty interest", "late fee")),
    ("force_majeure", ("force majeure", "act of god")),
]

_EXPECTED_CORE_CLAUSES = (
    "termination",
    "jurisdiction",
    "limitation_of_liability",
    "confidentiality",
    "data_protection",
)


def split_clauses(document: str) -> list[dict[str, str]]:
    """Split a contract into numbered or paragraph-based clauses."""
    safe_doc = sanitize_untrusted_text(document).strip()
    if not safe_doc:
        return []

    parts = [p.strip() for p in _CLAUSE_SPLIT_RE.split(safe_doc) if p.strip()]
    if len(parts) <= 1:
        parts = [p.strip() for p in re.split(r"\n{2,}", safe_doc) if p.strip()]
    if len(parts) <= 1:
        parts = [p.strip() for p in re.split(r"(?<=\.)\s+", safe_doc) if len(p.strip()) > 20]

    clauses: list[dict[str, str]] = []
    for idx, body in enumerate(parts, start=1):
        first_line = body.splitlines()[0].strip()
        heading = first_line[:80] if len(first_line) <= 80 else f"Clause {idx}"
        clauses.append({"clause_id": f"C{idx}", "heading": heading, "text": body})
    return clauses


def classify_clause(text: str) -> str:
    """Classify a contract clause into a standardized legal category."""
    low = text.lower()
    for ctype, keywords in _CLAUSE_TYPES:
        if any(kw in low for kw in keywords):
            return ctype
    return "general"


def score_clause_risk(clause_type: str, text: str) -> tuple[str, str]:
    """Assign explainable risk level (high/medium/low) with Indian-law rationale."""
    low = text.lower()

    if clause_type == "non_compete" and any(
        cue in low for cue in ("after termination", "post-termination", "years following", "months after leaving")
    ):
        return (
            "high",
            "Post-termination non-compete restraints are generally void under Section 27 of the Indian Contract Act, 1872 (unless tied to sale of goodwill).",
        )

    if clause_type == "indemnity" and any(
        cue in low for cue in ("unlimited", "all losses whatsoever", "sole discretion", "without cap")
    ):
        return (
            "high",
            "Uncapped or one-sided indemnity exposes a party to disproportionate liability without proportionality or fault limits.",
        )

    if clause_type == "termination" and any(
        cue in low for cue in ("without notice", "without cause", "immediate effect without compensation", "solely by")
    ):
        return (
            "high",
            "Unilateral termination without notice or cure period creates severe lock-in/unfairness risk (may raise unfair-term issues under Consumer Protection Act, 2019 where applicable).",
        )

    if clause_type == "jurisdiction" and any(
        cue in low for cue in ("london", "singapore", "new york", "delaware", "england", "foreign court")
    ):
        return (
            "medium",
            "Foreign seat or court jurisdiction significantly increases dispute resolution cost for domestic Indian individuals/SMEs (compare CPA 2019 Section 34 consumer forum rights).",
        )

    if clause_type == "limitation_of_liability" and "excludes all liability" in low:
        return (
            "high",
            "Blanket exclusion of all liability (including gross negligence or statutory rights) may be unenforceable as unconscionable or contrary to public policy.",
        )

    if clause_type == "data_protection" and any(
        cue in low for cue in ("irrevocable consent", "share with any third party without notice", "waives all privacy")
    ):
        return (
            "high",
            "Conflicts with DPDP Act, 2023 Sections 5–6, which require purpose-specific notice and the right to withdraw consent.",
        )

    if clause_type in {"indemnity", "termination", "non_compete", "ip_assignment"}:
        return (
            "medium",
            f"Standard {clause_type.replace('_', ' ')} clause; verify mutuality, notice period, and statutory carve-outs.",
        )

    return ("low", "No obvious red-flag phrasing detected; review numerical thresholds and definitions.")


def analyze_contract_text(document: str) -> dict[str, Any]:
    """Extract clauses, classify types, flag risky/unfair terms, and identify missing clauses."""
    clauses = split_clauses(document)
    analyzed: list[dict[str, Any]] = []
    present_types: set[str] = set()
    high_risk_count = 0
    medium_risk_count = 0

    for item in clauses:
        ctype = classify_clause(item["text"])
        present_types.add(ctype)
        risk, rationale = score_clause_risk(ctype, item["text"])
        if risk == "high":
            high_risk_count += 1
        elif risk == "medium":
            medium_risk_count += 1
        analyzed.append(
            {
                "clause_id": item["clause_id"],
                "type": ctype,
                "risk": risk,
                "rationale": rationale,
                "excerpt": item["text"][:320],
            }
        )

    missing_clauses = [
        {
            "clause_type": req,
            "reason": f"No explicit '{req.replace('_', ' ')}' clause found; recommended for clarity and statutory compliance.",
        }
        for req in _EXPECTED_CORE_CLAUSES
        if req not in present_types
    ]

    overall_risk = "high" if high_risk_count > 0 else ("medium" if medium_risk_count > 0 or len(missing_clauses) >= 3 else "low")
    return {
        "total_clauses": len(analyzed),
        "overall_risk": overall_risk,
        "high_risk_count": high_risk_count,
        "medium_risk_count": medium_risk_count,
        "clauses": analyzed,
        "missing_clauses": missing_clauses,
    }
