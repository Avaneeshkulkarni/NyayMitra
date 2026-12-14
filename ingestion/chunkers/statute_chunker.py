"""Structure-aware statute chunker (per Section / Article / sub-section)."""

from __future__ import annotations

import re
from typing import Any

from ingestion.chunkers.models import TextChunk

# Matches: "CHAPTER IV", "Chapter II - Offences", etc.
_CHAPTER_RE = re.compile(
    r"^\s*(CHAPTER|PART)\s+([IVXLCDM0-9A-Z]+)\s*(?:[-–—:.]\s*(.+))?$",
    re.IGNORECASE,
)

# Matches: "Section 103. Punishment for murder." or "103. Punishment for murder.—" or "Article 21. Protection..."
_SECTION_RE = re.compile(
    r"^\s*(?:(Section|Article|Sec\.?)\s+)?(\d+[A-Z]?)\.\s*(.+)$",
    re.IGNORECASE,
)

# Matches numbered sub-sections "(1) ...", "(2) ..."
_SUBSECTION_RE = re.compile(r"^\s*\((\d+[a-z]?)\)\s+(.+)$")


def _split_oversized_section(
    base_heading: str,
    body: str,
    max_chars: int,
) -> list[tuple[str | None, str]]:
    """Split an oversized section cleanly at sub-section boundaries when needed."""
    if len(body) <= max_chars:
        return [(None, body)]

    parts: list[tuple[str | None, str]] = []
    current_sub: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            text = "\n".join(buffer).strip()
            if text:
                parts.append((current_sub, f"{base_heading}\n{text}" if base_heading else text))
            buffer.clear()

    for line in body.splitlines():
        sub_match = _SUBSECTION_RE.match(line)
        if sub_match and sum(len(x) for x in buffer) > max_chars // 3:
            flush()
            current_sub = f"({sub_match.group(1)})"
        elif sub_match and current_sub is None and not buffer:
            current_sub = f"({sub_match.group(1)})"
        buffer.append(line)

    flush()
    return parts or [(None, body)]


def chunk_statute_text(
    text: str,
    *,
    act: str,
    act_short: str | None = None,
    year: int | None = None,
    jurisdiction: str = "Central",
    language: str = "en",
    status: str = "in_force",
    ipc_crpc_mapping: dict[str, str] | None = None,
    max_chars: int = 1800,
) -> list[TextChunk]:
    """Chunk statutory text by Section/Article with chapter & section metadata."""
    short = act_short or act
    mapping = ipc_crpc_mapping or {}
    chunks: list[TextChunk] = []

    current_chapter: str | None = None
    current_section: str | None = None
    current_heading: str | None = None
    buffer: list[str] = []

    def flush_section() -> None:
        nonlocal buffer
        raw_body = "\n".join(buffer).strip()
        buffer = []
        if not raw_body:
            return

        sec_label = current_section or "Preamble"
        unit = "Article" if "constitution" in act.lower() and sec_label != "Preamble" else "Section"
        citation_label = (
            f"{short}, Preamble"
            if sec_label == "Preamble"
            else f"{short}, {unit} {sec_label}"
        )

        sub_parts = _split_oversized_section(
            current_heading or citation_label, raw_body, max_chars=max_chars
        )
        for sub_ref, part_text in sub_parts:
            full_sec_ref = f"{sec_label}{sub_ref}" if sub_ref else sec_label
            part_citation = f"{citation_label}{sub_ref}" if sub_ref else citation_label
            meta: dict[str, Any] = {
                "act": act,
                "act_short": short,
                "chapter": current_chapter,
                "section": sec_label,
                "sub_section": sub_ref,
                "year": year,
                "jurisdiction": jurisdiction,
                "status": status,
            }
            if sec_label in mapping:
                meta["replaces_old_law"] = mapping[sec_label]

            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    chunk_strategy="structure_aware",
                    doc_type="statute",
                    section_ref=full_sec_ref,
                    citation_label=part_citation,
                    heading=current_heading,
                    content=part_text,
                    language=language,
                    metadata=meta,
                )
            )

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            if buffer:
                buffer.append("")
            continue

        chap_match = _CHAPTER_RE.match(line)
        if chap_match:
            flush_section()
            chap_title = chap_match.group(3) or ""
            current_chapter = (
                f"{chap_match.group(1).title()} {chap_match.group(2)}"
                + (f": {chap_title.strip()}" if chap_title else "")
            )
            continue

        sec_match = _SECTION_RE.match(line)
        if sec_match:
            flush_section()
            current_section = sec_match.group(2).strip()
            rest = sec_match.group(3).strip()
            # Heading is up to em-dash / period / first sentence
            heading_part = re.split(r"\s*[—–-]\s*|\.\s+", rest, maxsplit=1)[0].strip()
            current_heading = f"{sec_match.group(2)}. {heading_part}"
            buffer.append(line)
            continue

        buffer.append(line)

    flush_section()
    return chunks


def chunk_statute_records(
    act_payload: dict[str, Any],
) -> list[TextChunk]:
    """Chunk a structured statute JSON object containing explicit section entries."""
    act = str(act_payload["act"])
    short = str(act_payload.get("act_short") or act)
    year = act_payload.get("year")
    jurisdiction = str(act_payload.get("jurisdiction") or "Central")
    language = str(act_payload.get("language") or "en")
    status = str(act_payload.get("status") or "in_force")

    chunks: list[TextChunk] = []
    for sec in act_payload.get("sections", []):
        sec_num = str(sec["section"])
        unit = str(sec.get("unit") or ("Article" if "constitution" in act.lower() else "Section"))
        title = str(sec.get("title") or "").strip()
        body = str(sec.get("text") or "").strip()
        chapter = sec.get("chapter")
        sub_section = sec.get("sub_section")

        citation_label = f"{short}, {unit} {sec_num}"
        if sub_section:
            citation_label = f"{citation_label}{sub_section}"

        heading = f"{unit} {sec_num}: {title}" if title else f"{unit} {sec_num}"
        content = f"{heading}\n{body}" if title and not body.startswith(title) else body

        meta: dict[str, Any] = {
            "act": act,
            "act_short": short,
            "chapter": chapter,
            "section": sec_num,
            "sub_section": sub_section,
            "year": year,
            "jurisdiction": jurisdiction,
            "status": status,
        }
        if sec.get("old_law_equivalent"):
            meta["old_law_equivalent"] = sec["old_law_equivalent"]

        chunks.append(
            TextChunk(
                chunk_index=len(chunks),
                chunk_strategy="structure_aware",
                doc_type="statute",
                section_ref=f"{sec_num}{sub_section or ''}",
                citation_label=citation_label,
                heading=heading,
                content=content,
                language=language,
                metadata=meta,
            )
        )
    return chunks
