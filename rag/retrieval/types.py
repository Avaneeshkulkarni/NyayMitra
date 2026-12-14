"""Shared retrieval types and metadata filter definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class RetrievalFilters:
    """Metadata filters applicable to dense, lexical, and hybrid retrieval."""

    doc_type: str | None = None  # "statute" | "judgment" | "scheme" | "gr"
    court: str | None = None
    year_min: int | None = None
    year_max: int | None = None
    state: str | None = None
    act: str | None = None
    language: str | None = None
    chunk_strategy: str = "structure_aware"


@dataclass(slots=True)
class RetrievedChunk:
    """Retrieved chunk with scoring breakdown and source provenance."""

    chunk_id: str
    document_id: str
    doc_type: str
    citation_label: str
    section_ref: str | None
    heading: str | None
    content: str
    language: str
    metadata: dict[str, Any] = field(default_factory=dict)
    source_name: str = ""
    last_fetched: str | None = None
    dense_score: float = 0.0
    lexical_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0
