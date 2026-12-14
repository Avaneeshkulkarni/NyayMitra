"""Shared chunk dataclass for all ingestion chunkers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class TextChunk:
    """Normalized chunk ready for embedding and DB storage."""

    chunk_index: int
    chunk_strategy: str  # "structure_aware" | "fixed_size"
    doc_type: str  # "statute" | "judgment" | "scheme" | "gr" | "dataset"
    section_ref: str | None
    citation_label: str
    heading: str | None
    content: str
    language: str = "en"
    metadata: dict[str, Any] = field(default_factory=dict)
