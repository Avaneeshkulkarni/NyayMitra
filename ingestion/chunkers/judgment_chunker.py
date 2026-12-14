"""Structure-aware judgment chunker (facts / issues / reasoning / holding + metadata & topics)."""

from __future__ import annotations

import re
from typing import Any

from ingestion.chunkers.models import TextChunk

_SECTION_SPLIT_RE = re.compile(
    r"^\s*(FACTS|ISSUES|REASONING|RATIO\s+DECIDENDI|RATIO|HOLDING|ORDER|CONCLUSION)\s*[:\-—]?\s*$",
    re.IGNORECASE | re.MULTILINE,
)

_CITATION_RE = re.compile(
    r"(?:\(\d{4}\)\s*\d+\s*SCC\s*\d+|\d{4}\s+INSC\s+\d+|AIR\s+\d{4}\s+SC\s+\d+|\d{4}\s+Supp\s+\(\d+\)\s+SCC\s+\d+)",
    re.IGNORECASE,
)
_BENCH_RE = re.compile(r"(?:CORAM|BENCH)\s*[:\-]\s*([^\n]+)", re.IGNORECASE)
_DATE_RE = re.compile(r"(?:DECIDED\s+ON|DATE)\s*[:\-]\s*(\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]+\s+\d{4})", re.IGNORECASE)
_STATUTE_CITED_RE = re.compile(
    r"\b(?:Article\s+\d+[A-Z]?(?:\(\d+\))?|Section\s+\d+[A-Z]?(?:\(\d+\))?\s+(?:of\s+)?(?:the\s+)?[A-Z][A-Za-z\s,]{2,40}Act(?:\s*,?\s*\d{4})?|(?:IPC|CrPC|BNS|BNSS|BSA|IT Act|DPDP Act)\s*(?:Section\s+\d+[A-Z]?)?)",
    re.IGNORECASE,
)

_TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "constitutional_law": ("basic structure", "article 14", "article 19", "article 21", "fundamental right", "writ"),
    "privacy_and_tech": ("privacy", "electronic evidence", "section 66a", "section 65b", "intermediary", "internet"),
    "criminal_procedure_and_bail": ("arrest", "bail", "anticipatory bail", "fir", "section 41", "cognizable", "quashing"),
    "labour_and_gender_rights": ("sexual harassment", "workplace", "equality", "maintenance", "gender"),
    "environment_and_tort": ("absolute liability", "hazardous", "pollution", "environment"),
    "consumer_and_medical": ("consumer", "medical services", "deficiency"),
    "reservations_and_affirmative_action": ("reservation", "creamy layer", "backward class"),
}


def tag_judgment_topics(text: str, explicit_topics: list[str] | None = None) -> list[str]:
    """Assign normalized topic/issue tags based on explicit metadata and text cues."""
    tags = list(explicit_topics or [])
    low = text.lower()
    for topic, cues in _TOPIC_KEYWORDS.items():
        if any(cue in low for cue in cues) and topic not in tags:
            tags.append(topic)
    return tags or ["general_law"]


def _normalize_part_name(raw: str) -> str:
    low = raw.strip().lower()
    if "fact" in low:
        return "facts"
    if "issue" in low:
        return "issues"
    if "reason" in low or "ratio" in low:
        return "reasoning"
    return "holding"


def chunk_judgment_text(
    text: str,
    *,
    case_id: str,
    case_title: str,
    citation: str | None = None,
    court: str = "Supreme Court of India",
    date: str | None = None,
    year: int | None = None,
    bench: list[str] | None = None,
    outcome: str | None = None,
    language: str = "en",
) -> list[TextChunk]:
    """Parse raw judgment text into facts, issues, reasoning, and holding chunks."""
    found_cit = citation
    if not found_cit:
        cit_m = _CITATION_RE.search(text)
        found_cit = cit_m.group(0).strip() if cit_m else case_id

    found_bench = bench or []
    if not found_bench:
        bm = _BENCH_RE.search(text)
        if bm:
            found_bench = [b.strip() for b in bm.group(1).split(",") if b.strip()]

    found_date = date
    if not found_date:
        dm = _DATE_RE.search(text)
        if dm:
            found_date = dm.group(1).strip()

    found_year = year
    if found_year is None and found_date:
        ym = re.search(r"\b(19\d{2}|20\d{2})\b", found_date)
        if ym:
            found_year = int(ym.group(1))
    if found_year is None:
        ym = re.search(r"\b(19\d{2}|20\d{2})\b", found_cit)
        if ym:
            found_year = int(ym.group(1))

    statutes_cited = sorted({re.sub(r"\s+", " ", s).strip() for s in _STATUTE_CITED_RE.findall(text)})
    topics = tag_judgment_topics(text)

    matches = list(_SECTION_SPLIT_RE.finditer(text))
    sections: list[tuple[str, str]] = []
    if not matches:
        sections.append(("reasoning", text.strip()))
    else:
        for i, m in enumerate(matches):
            part = _normalize_part_name(m.group(1))
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            body = text[start:end].strip()
            if body:
                sections.append((part, body))

    chunks: list[TextChunk] = []
    for part_name, body in sections:
        citation_label = f"{case_title} [{found_cit}]"
        chunks.append(
            TextChunk(
                chunk_index=len(chunks),
                chunk_strategy="structure_aware",
                doc_type="judgment",
                section_ref=part_name,
                citation_label=citation_label,
                heading=f"{case_title} — {part_name.title()}",
                content=f"{case_title} ({found_cit}) [{part_name.upper()}]\n{body}",
                language=language,
                metadata={
                    "case_id": case_id,
                    "case_title": case_title,
                    "citation": found_cit,
                    "court": court,
                    "date": found_date,
                    "year": found_year,
                    "bench": found_bench,
                    "statutes_cited": statutes_cited,
                    "outcome": outcome,
                    "topics": topics,
                    "part": part_name,
                },
            )
        )
    return chunks


def chunk_judgment_record(record: dict[str, Any]) -> list[TextChunk]:
    """Chunk a structured judgment JSON record into facts, issues, reasoning, and holding."""
    case_id = str(record["case_id"])
    case_title = str(record["case_title"])
    citation = str(record["citation"])
    court = str(record.get("court") or "Supreme Court of India")
    date_str = str(record.get("date") or "")
    year = record.get("year")
    if year is None and date_str:
        ym = re.search(r"\b(19\d{2}|20\d{2})\b", date_str)
        if ym:
            year = int(ym.group(1))
    bench = list(record.get("bench") or [])
    statutes_cited = list(record.get("statutes_cited") or [])
    outcome = record.get("outcome")
    language = str(record.get("language") or "en")

    combined_text = " ".join(
        str(record.get(k) or "") for k in ("facts", "issues", "reasoning", "holding")
    )
    topics = tag_judgment_topics(combined_text, list(record.get("topics") or []))
    citation_label = f"{case_title} [{citation}]"

    chunks: list[TextChunk] = []
    for part_name in ("facts", "issues", "reasoning", "holding"):
        body = str(record.get(part_name) or "").strip()
        if not body:
            continue
        chunks.append(
            TextChunk(
                chunk_index=len(chunks),
                chunk_strategy="structure_aware",
                doc_type="judgment",
                section_ref=part_name,
                citation_label=citation_label,
                heading=f"{case_title} — {part_name.title()}",
                content=f"{case_title} ({citation}) [{part_name.upper()}]\n{body}",
                language=language,
                metadata={
                    "case_id": case_id,
                    "case_title": case_title,
                    "citation": citation,
                    "court": court,
                    "date": date_str,
                    "year": year,
                    "bench": bench,
                    "statutes_cited": statutes_cited,
                    "outcome": outcome,
                    "topics": topics,
                    "part": part_name,
                },
            )
        )
    return chunks
