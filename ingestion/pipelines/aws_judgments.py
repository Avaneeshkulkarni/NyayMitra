"""AWS Open Data judgment ingestion pipeline (SC & HC public S3 buckets + local JSON/PDF)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ingestion.base import PoliteHttpFetcher, update_source_last_fetched
from ingestion.chunkers.fixed_chunker import chunk_fixed_size
from ingestion.chunkers.judgment_chunker import chunk_judgment_record, chunk_judgment_text
from ingestion.indexer import IncrementalIndexer, IndexResult
from ingestion.parsers.pdf_parser import parse_pdf
from rag.analysis.citation_graph import sync_case_citations


def ingest_judgments_list(
    session: Session,
    records: list[dict[str, Any]],
    *,
    source_id: str = "aws_sc_judgments",
    raw_file_path: str | None = None,
    indexer: IncrementalIndexer | None = None,
    include_fixed_baseline: bool = False,
    force: bool = False,
) -> list[IndexResult]:
    """Incrementally index structured judgment records and sync their citation graph edges."""
    active_indexer = indexer or IncrementalIndexer()
    results: list[IndexResult] = []

    for rec in records:
        case_id = str(rec["case_id"])
        case_title = str(rec["case_title"])
        citation = str(rec["citation"])
        chunks = chunk_judgment_record(rec)
        canonical = json.dumps(rec, sort_keys=True, ensure_ascii=False)

        res, _ = active_indexer.index_document(
            session,
            source_id=source_id,
            external_id=case_id,
            doc_type="judgment",
            title=case_title,
            canonical_text=canonical,
            chunks=chunks,
            jurisdiction=str(rec.get("court") or "Supreme Court of India"),
            language=str(rec.get("language") or "en"),
            source_url=rec.get("source_url"),
            raw_file_path=raw_file_path,
            metadata={
                "case_id": case_id,
                "case_title": case_title,
                "citation": citation,
                "court": rec.get("court", "Supreme Court of India"),
                "date": rec.get("date"),
                "year": rec.get("year"),
                "bench": rec.get("bench", []),
                "statutes_cited": rec.get("statutes_cited", []),
                "outcome": rec.get("outcome"),
                "topics": rec.get("topics", []),
            },
            chunk_strategy="structure_aware",
            force=force,
        )

        if include_fixed_baseline:
            full_text = "\n\n".join(c.content for c in chunks)
            fixed_chunks = chunk_fixed_size(
                full_text,
                doc_type="judgment",
                citation_label=f"{case_title} [{citation}]",
                heading=case_title,
                language=str(rec.get("language") or "en"),
                metadata={
                    "case_id": case_id,
                    "citation": citation,
                    "court": rec.get("court", "Supreme Court of India"),
                    "year": rec.get("year"),
                },
            )
            active_indexer.index_document(
                session,
                source_id=source_id,
                external_id=case_id,
                doc_type="judgment",
                title=case_title,
                canonical_text=canonical,
                chunks=fixed_chunks,
                jurisdiction=str(rec.get("court") or "Supreme Court of India"),
                language=str(rec.get("language") or "en"),
                source_url=rec.get("source_url"),
                raw_file_path=raw_file_path,
                metadata={"case_id": case_id, "citation": citation},
                chunk_strategy="fixed_size",
                force=force,
            )

        if res.status != "skipped":
            combined_text = " ".join(
                str(rec.get(k) or "") for k in ("facts", "issues", "reasoning", "holding")
            )
            sync_case_citations(
                session,
                source_case_id=case_id,
                self_citation=citation,
                explicit_edges=list(rec.get("citations_out") or []),
                text=combined_text,
            )

        results.append(res)

    return results


def ingest_judgments_json(
    session: Session,
    json_path: Path,
    *,
    source_id: str = "aws_sc_judgments",
    indexer: IncrementalIndexer | None = None,
    include_fixed_baseline: bool = False,
    force: bool = False,
) -> list[IndexResult]:
    """Load judgment records from JSON and ingest incrementally."""
    payload: list[dict[str, Any]] = json.loads(json_path.read_text(encoding="utf-8"))
    return ingest_judgments_list(
        session,
        payload,
        source_id=source_id,
        raw_file_path=str(json_path),
        indexer=indexer,
        include_fixed_baseline=include_fixed_baseline,
        force=force,
    )


def ingest_judgment_pdf(
    session: Session,
    *,
    pdf_path: Path,
    case_id: str,
    case_title: str,
    citation: str | None = None,
    court: str = "Supreme Court of India",
    source_id: str = "aws_sc_judgments",
    source_url: str | None = None,
    indexer: IncrementalIndexer | None = None,
    force: bool = False,
) -> IndexResult:
    """Parse a judgment PDF (with OCR fallback), chunk by facts/issues/reasoning/holding, and sync graph."""
    parsed = parse_pdf(pdf_path)
    chunks = chunk_judgment_text(
        parsed.text,
        case_id=case_id,
        case_title=case_title,
        citation=citation,
        court=court,
    )
    first_meta = chunks[0].metadata if chunks else {}
    active_indexer = indexer or IncrementalIndexer()
    res, _ = active_indexer.index_document(
        session,
        source_id=source_id,
        external_id=case_id,
        doc_type="judgment",
        title=case_title,
        canonical_text=parsed.text,
        chunks=chunks,
        jurisdiction=court,
        language="en",
        source_url=source_url,
        raw_file_path=str(pdf_path),
        metadata=first_meta,
        chunk_strategy="structure_aware",
        force=force,
    )
    if res.status != "skipped":
        sync_case_citations(
            session,
            source_case_id=case_id,
            self_citation=str(first_meta.get("citation") or case_id),
            text=parsed.text,
        )
    return res


def fetch_aws_open_data_judgment(
    session: Session,
    *,
    s3_key: str,
    case_id: str,
    case_title: str,
    bucket: str = "indian-supreme-court-judgments",
    source_id: str = "aws_sc_judgments",
    court: str = "Supreme Court of India",
    indexer: IncrementalIndexer | None = None,
    force: bool = False,
) -> IndexResult:
    """Download a public judgment PDF anonymously from AWS Open Data S3 and ingest it."""
    url = f"https://{bucket}.s3.amazonaws.com/{s3_key.lstrip('/')}"
    fetcher = PoliteHttpFetcher(source_id=source_id, min_delay_seconds=0.5)
    local_path = fetcher.fetch_bytes(url, Path(s3_key).name, force=force)
    res = ingest_judgment_pdf(
        session,
        pdf_path=local_path,
        case_id=case_id,
        case_title=case_title,
        court=court,
        source_id=source_id,
        source_url=url,
        indexer=indexer,
        force=force,
    )
    update_source_last_fetched(source_id)
    return res
