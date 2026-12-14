"""Optional state module: Maharashtra GR portal & data.gov.in ingestion."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from config.settings import load_sources_registry
from ingestion.chunkers.fixed_chunker import chunk_fixed_size
from ingestion.indexer import IncrementalIndexer, IndexResult
from ingestion.parsers.pdf_parser import parse_pdf


def is_maharashtra_gr_enabled() -> bool:
    """Return True if the optional maharashtra_gr source is enabled in sources.yaml."""
    entry = load_sources_registry().get("maharashtra_gr")
    return bool(entry and entry.enabled)


def ingest_maharashtra_gr_pdf(
    session: Session,
    *,
    pdf_path: Path,
    gr_code: str,
    title: str,
    department: str,
    language: str = "mr",
    source_url: str | None = None,
    indexer: IncrementalIndexer | None = None,
    force: bool = False,
) -> IndexResult:
    """Ingest a Maharashtra Government Resolution PDF (supports Marathi OCR fallback)."""
    parsed = parse_pdf(pdf_path, ocr_lang="mar+eng")
    chunks = chunk_fixed_size(
        parsed.text,
        doc_type="gr",
        citation_label=f"Maharashtra GR {gr_code}",
        heading=title,
        language=language,
        metadata={"gr_code": gr_code, "department": department, "state": "Maharashtra"},
        chunk_size=1000,
        overlap=150,
    )
    for chunk in chunks:
        chunk.chunk_strategy = "structure_aware"

    active_indexer = indexer or IncrementalIndexer()
    result, _ = active_indexer.index_document(
        session,
        source_id="maharashtra_gr",
        external_id=gr_code,
        doc_type="gr",
        title=title,
        canonical_text=parsed.text,
        chunks=chunks,
        jurisdiction="Maharashtra",
        language=language,
        source_url=source_url,
        raw_file_path=str(pdf_path),
        metadata={"gr_code": gr_code, "department": department, "used_ocr": parsed.used_ocr},
        chunk_strategy="structure_aware",
        force=force,
    )
    return result
