"""Structured logging with automatic PII redaction for NyayaMitra."""

import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

# Regex patterns for common Indian & general PII identifiers
_PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Aadhaar: 12 digits optionally grouped 4-4-4
    (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[REDACTED_AADHAAR]"),
    # PAN: 5 letters, 4 digits, 1 letter
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[REDACTED_PAN]"),
    # Indian mobile numbers (+91 / 10-digit starting 6-9)
    (re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b"), "[REDACTED_PHONE]"),
    # Email addresses
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]

# Keys whose values must never appear in logs (eligibility inputs, uploaded docs, secrets)
_SENSITIVE_KEYS = frozenset(
    {
        "document",
        "doc_a",
        "doc_b",
        "uploaded_text",
        "eligibility_input",
        "income",
        "age",
        "gender",
        "category",
        "occupation",
        "aadhaar",
        "pan",
        "phone",
        "email",
        "api_key",
        "authorization",
    }
)


def redact_pii_text(text: str) -> str:
    """Redact Aadhaar, PAN, phone numbers, and email addresses from text."""
    redacted = text
    for pattern, replacement in _PII_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_pii_text(value)
    if isinstance(value, dict):
        return {
            k: ("[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else _redact_value(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    return value


def pii_redaction_processor(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Structlog processor that scrubs PII and sensitive keys before log emission."""
    return {
        k: ("[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else _redact_value(v))
        for k, v in event_dict.items()
    }


def configure_logging(level: str = "INFO") -> None:
    """Configure structlog and stdlib logging with PII redaction."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(level=numeric_level, format="%(message)s")

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            pii_redaction_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
