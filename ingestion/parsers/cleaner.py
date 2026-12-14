"""Unicode normalization and legal document text cleaning."""

from __future__ import annotations

import re
import unicodedata

# Common noisy page header/footer patterns in Indian gazette & court PDFs
_HEADER_FOOTER_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*Page\s+\d+(?:\s+of\s+\d+)?\s*$", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^\s*-\s*\d+\s*-\s*$", re.MULTILINE),
    re.compile(r"^\s*THE\s+GAZETTE\s+OF\s+INDIA.*$", re.IGNORECASE | re.MULTILINE),
    re.compile(r"^\s*\[?\s*Uploaded\s+on\s+www\.indiacode\.nic\.in\s*\]?\s*$", re.IGNORECASE | re.MULTILINE),
]


def clean_legal_text(text: str) -> str:
    """Normalize Unicode (NFC), strip repetitive headers/footers, and collapse excess whitespace."""
    if not text:
        return ""

    # NFC preserves Devanagari matras and composed characters cleanly
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = cleaned.replace("\u00a0", " ").replace("\u200b", "")

    for pattern in _HEADER_FOOTER_PATTERNS:
        cleaned = pattern.sub("", cleaned)

    # De-hyphenate line breaks inside words while keeping paragraph breaks
    cleaned = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", cleaned)
    # Collapse 3+ newlines into 2
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    # Trim trailing whitespace per line
    lines = [line.rstrip() for line in cleaned.split("\n")]
    return "\n".join(lines).strip()
