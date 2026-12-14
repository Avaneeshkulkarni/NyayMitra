"""Readability scoring and plain-language simplification metrics (English/Hindi/Marathi)."""

from __future__ import annotations

import re
from typing import Any


def compute_readability(text: str) -> dict[str, Any]:
    """Compute a Flesch-style readability score (0-100, higher = simpler) for legal text."""
    sentences = [s.strip() for s in re.split(r"[.!?।]+", text) if s.strip()]
    words = re.findall(r"\w+", text)
    num_sentences = max(len(sentences), 1)
    num_words = max(len(words), 1)
    avg_sentence_len = round(num_words / num_sentences, 2)
    long_words = sum(1 for w in words if len(w) >= 8)
    complex_ratio = round(long_words / num_words, 3)
    score = max(
        0.0,
        min(100.0, round(100.0 - (avg_sentence_len * 1.4 + complex_ratio * 60.0), 1)),
    )
    level = "Plain / Easy" if score >= 60 else ("Moderate" if score >= 40 else "Dense / Technical")
    return {
        "readability_score": score,
        "level": level,
        "avg_sentence_words": avg_sentence_len,
        "word_count": len(words),
    }
