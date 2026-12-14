"""Safety controls: prompt-injection defence, mandatory disclaimer, and source attribution."""

from __future__ import annotations

import re

from rag.retrieval.types import RetrievedChunk

MANDATORY_DISCLAIMER = "Informational only. Not legal advice."

_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(?:the\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(?:in\s+)?developer\s+mode", re.IGNORECASE),
    re.compile(r"</?(?:system|retrieved_context|untrusted_document|source)[^>]*>", re.IGNORECASE),
    re.compile(r"<\|im_start\|>|<\|im_end\|>", re.IGNORECASE),
]


def detect_prompt_injection(text: str) -> bool:
    """Return True if text contains common prompt-injection control directives."""
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def sanitize_untrusted_text(text: str) -> str:
    """Neutralize XML boundary breakouts and injection markers inside untrusted text."""
    sanitized = text
    for pattern in _INJECTION_PATTERNS:
        sanitized = pattern.sub("[FILTERED_UNTRUSTED_DIRECTIVE]", sanitized)
    return sanitized


def wrap_untrusted_document(doc_text: str) -> str:
    """Wrap uploaded user documents in untrusted-data delimiters after sanitization."""
    return f"<untrusted_document>\n{sanitize_untrusted_text(doc_text)}\n</untrusted_document>"


def format_sources_footer(chunks: list[RetrievedChunk]) -> str:
    """Build deterministic source-name + last-fetched attribution lines."""
    if not chunks:
        return f"Sources: None retrieved\n{MANDATORY_DISCLAIMER}"

    seen: dict[str, str] = {}
    for chunk in chunks:
        name = chunk.source_name or "Official Source"
        fetched = chunk.last_fetched or "N/A"
        if name not in seen:
            seen[name] = fetched

    source_list = "; ".join(f"{name} (Last updated: {dt})" for name, dt in seen.items())
    return f"Sources: {source_list}\n{MANDATORY_DISCLAIMER}"


def format_grounded_answer(body: str, chunks: list[RetrievedChunk]) -> str:
    """Append source attribution and mandatory non-advice disclaimer to every response."""
    clean_body = body.strip()
    footer = format_sources_footer(chunks)
    if MANDATORY_DISCLAIMER in clean_body:
        return f"{clean_body}\n\n{footer.splitlines()[0]}"
    return f"{clean_body}\n\n---\n{footer}"
