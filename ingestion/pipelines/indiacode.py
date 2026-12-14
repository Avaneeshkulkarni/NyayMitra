"""India Code statute ingestion pipeline (PDF/HTML fetch -> parse -> chunk -> index)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ingestion.base import PoliteHttpFetcher, update_source_last_fetched
from ingestion.chunkers.fixed_chunker import chunk_fixed_size
from ingestion.chunkers.statute_chunker import chunk_statute_records, chunk_statute_text
from ingestion.indexer import IncrementalIndexer, IndexResult
from ingestion.parsers.pdf_parser import parse_pdf


def ingest_statute_pdf(
    session: Session,
    *,
    pdf_path: Path,
    external_id: str,
    act: str,
    act_short: str | None = None,
    year: int | None = None,
    jurisdiction: str = "Central",
    language: str = "en",
    source_url: str | None = None,
    indexer: IncrementalIndexer | None = None,
    include_fixed_baseline: bool = False,
    force: bool = False,
) -> IndexResult:
    """Parse a statute PDF (with OCR fallback) and incrementally index its sections."""
    parsed = parse_pdf(pdf_path)
    chunks = chunk_statute_text(
        parsed.text,
        act=act,
        act_short=act_short,
        year=year,
        jurisdiction=jurisdiction,
        language=language,
    )
    active_indexer = indexer or IncrementalIndexer()
    result, _ = active_indexer.index_document(
        session,
        source_id="indiacode",
        external_id=external_id,
        doc_type="statute",
        title=act,
        canonical_text=parsed.text,
        chunks=chunks,
        jurisdiction=jurisdiction,
        language=language,
        source_url=source_url,
        raw_file_path=str(pdf_path),
        metadata={
            "act": act,
            "act_short": act_short or act,
            "year": year,
            "extractor": parsed.extractor,
            "used_ocr": parsed.used_ocr,
            "page_count": parsed.page_count,
        },
        chunk_strategy="structure_aware",
        force=force,
    )
    if include_fixed_baseline and result.status != "skipped":
        fixed_chunks = chunk_fixed_size(
            parsed.text,
            doc_type="statute",
            citation_label=act_short or act,
            heading=act,
            language=language,
            metadata={"act": act, "year": year, "jurisdiction": jurisdiction},
        )
        active_indexer.index_document(
            session,
            source_id="indiacode",
            external_id=external_id,
            doc_type="statute",
            title=act,
            canonical_text=parsed.text,
            chunks=fixed_chunks,
            jurisdiction=jurisdiction,
            language=language,
            source_url=source_url,
            raw_file_path=str(pdf_path),
            metadata={"act": act, "year": year},
            chunk_strategy="fixed_size",
            force=force,
        )
    return result


def ingest_statute_json(
    session: Session,
    json_path: Path,
    *,
    indexer: IncrementalIndexer | None = None,
    include_fixed_baseline: bool = False,
    force: bool = False,
) -> IndexResult:
    """Ingest a structured statute JSON file (used for curated Acts & sample corpus)."""
    payload: dict[str, Any] = json.loads(json_path.read_text(encoding="utf-8"))
    chunks = chunk_statute_records(payload)
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    active_indexer = indexer or IncrementalIndexer()
    act = str(payload["act"])
    short = str(payload.get("act_short") or act)
    external_id = str(payload.get("external_id") or json_path.stem)

    result, _ = active_indexer.index_document(
        session,
        source_id="indiacode",
        external_id=external_id,
        doc_type="statute",
        title=act,
        canonical_text=canonical,
        chunks=chunks,
        jurisdiction=str(payload.get("jurisdiction") or "Central"),
        language=str(payload.get("language") or "en"),
        source_url=payload.get("source_url"),
        raw_file_path=str(json_path),
        metadata={"act": act, "act_short": short, "year": payload.get("year")},
        chunk_strategy="structure_aware",
        force=force,
    )
    if include_fixed_baseline:
        full_text = "\n\n".join(c.content for c in chunks)
        fixed_chunks = chunk_fixed_size(
            full_text,
            doc_type="statute",
            citation_label=short,
            heading=act,
            language=str(payload.get("language") or "en"),
            metadata={"act": act, "act_short": short, "year": payload.get("year")},
        )
        active_indexer.index_document(
            session,
            source_id="indiacode",
            external_id=external_id,
            doc_type="statute",
            title=act,
            canonical_text=canonical,
            chunks=fixed_chunks,
            jurisdiction=str(payload.get("jurisdiction") or "Central"),
            language=str(payload.get("language") or "en"),
            source_url=payload.get("source_url"),
            raw_file_path=str(json_path),
            metadata={"act": act, "act_short": short, "year": payload.get("year")},
            chunk_strategy="fixed_size",
            force=force,
        )
    return result


def fetch_and_ingest_indiacode_pdf(
    session: Session,
    *,
    url: str,
    filename: str,
    external_id: str,
    act: str,
    act_short: str | None = None,
    year: int | None = None,
    jurisdiction: str = "Central",
    indexer: IncrementalIndexer | None = None,
    force: bool = False,
) -> IndexResult:
    """Download an India Code PDF politely (respecting robots.txt) and ingest it."""
    fetcher = PoliteHttpFetcher(source_id="indiacode")
    pdf_path = fetcher.fetch_bytes(url, filename, force=force)
    result = ingest_statute_pdf(
        session,
        pdf_path=pdf_path,
        external_id=external_id,
        act=act,
        act_short=act_short,
        year=year,
        jurisdiction=jurisdiction,
        source_url=url,
        indexer=indexer,
        force=force,
    )
    update_source_last_fetched("indiacode")
    return result
