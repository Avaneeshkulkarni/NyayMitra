"""Structure-aware chunker for government schemes (one record/chunk per scheme)."""

from __future__ import annotations

from typing import Any

from ingestion.chunkers.models import TextChunk


def chunk_scheme_record(scheme: dict[str, Any]) -> list[TextChunk]:
    """Build a single comprehensive structure-aware chunk for a government scheme."""
    scheme_id = str(scheme["id"])
    name = str(scheme["name"])
    ministry = str(scheme.get("ministry") or "Government of India")
    state = str(scheme.get("state") or "Central")
    category = str(scheme.get("category") or "Welfare")
    language = str(scheme.get("language") or "en")
    summary = str(scheme.get("summary") or "").strip()

    eligibility = scheme.get("eligibility_rules", {})
    benefits = scheme.get("benefits", [])
    documents = scheme.get("documents_required", [])
    steps = scheme.get("application_steps", [])
    official_url = scheme.get("official_url")

    lines = [
        f"Scheme: {name} ({scheme_id})",
        f"State/Jurisdiction: {state} | Ministry/Department: {ministry} | Category: {category}",
        f"Summary: {summary}",
    ]
    if eligibility:
        elig_desc = eligibility.get("summary") or ", ".join(
            f"{k}: {v}" for k, v in eligibility.items()
        )
        lines.append(f"Eligibility: {elig_desc}")
    if benefits:
        lines.append("Benefits: " + "; ".join(str(b) for b in benefits))
    if documents:
        lines.append("Documents Required: " + ", ".join(str(d) for d in documents))
    if steps:
        lines.append("How to Apply: " + " -> ".join(str(s) for s in steps))
    if official_url:
        lines.append(f"Official Portal: {official_url}")

    return [
        TextChunk(
            chunk_index=0,
            chunk_strategy="structure_aware",
            doc_type="scheme",
            section_ref=scheme_id,
            citation_label=f"Scheme: {name} [{scheme_id}]",
            heading=name,
            content="\n".join(lines),
            language=language,
            metadata={
                "scheme_id": scheme_id,
                "name": name,
                "ministry": ministry,
                "state": state,
                "category": category,
                "eligibility_rules": eligibility,
                "official_url": official_url,
            },
        )
    ]
