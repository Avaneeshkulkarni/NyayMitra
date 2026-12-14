"""Fixed-size baseline chunker for retrieval ablation experiments."""

from __future__ import annotations

from typing import Any

from ingestion.chunkers.models import TextChunk


def chunk_fixed_size(
    text: str,
    *,
    doc_type: str,
    citation_label: str,
    heading: str | None = None,
    language: str = "en",
    metadata: dict[str, Any] | None = None,
    chunk_size: int = 800,
    overlap: int = 150,
) -> list[TextChunk]:
    """Split text into fixed-size character windows with overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    chunks: list[TextChunk] = []
    step = chunk_size - overlap
    start = 0
    idx = 0
    base_meta = dict(metadata or {})

    while start < len(cleaned):
        window = cleaned[start : start + chunk_size].strip()
        if window:
            chunks.append(
                TextChunk(
                    chunk_index=idx,
                    chunk_strategy="fixed_size",
                    doc_type=doc_type,
                    section_ref=None,
                    citation_label=citation_label,
                    heading=heading,
                    content=window,
                    language=language,
                    metadata=base_meta,
                )
            )
            idx += 1
        if start + chunk_size >= len(cleaned):
            break
        start += step

    return chunks
