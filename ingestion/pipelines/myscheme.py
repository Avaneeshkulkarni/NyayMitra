"""myScheme.gov.in ingestion pipeline (structured scheme eligibility, benefits, steps)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ingestion.base import PoliteHttpFetcher, update_source_last_fetched
from ingestion.chunkers.fixed_chunker import chunk_fixed_size
from ingestion.chunkers.scheme_chunker import chunk_scheme_record
from ingestion.indexer import IncrementalIndexer, IndexResult


def ingest_schemes_list(
    session: Session,
    schemes: list[dict[str, Any]],
    *,
    source_id: str = "myscheme",
    raw_file_path: str | None = None,
    indexer: IncrementalIndexer | None = None,
    include_fixed_baseline: bool = False,
    force: bool = False,
) -> list[IndexResult]:
    """Incrementally index a list of normalized scheme dictionaries."""
    active_indexer = indexer or IncrementalIndexer()
    results: list[IndexResult] = []

    for scheme in schemes:
        scheme_id = str(scheme["id"])
        chunks = chunk_scheme_record(scheme)
        canonical = json.dumps(scheme, sort_keys=True, ensure_ascii=False)
        res, doc = active_indexer.index_document(
            session,
            source_id=source_id,
            external_id=scheme_id,
            doc_type="scheme",
            title=str(scheme["name"]),
            canonical_text=canonical,
            chunks=chunks,
            jurisdiction=str(scheme.get("state") or "Central"),
            language=str(scheme.get("language") or "en"),
            source_url=scheme.get("official_url"),
            raw_file_path=raw_file_path,
            metadata={
                "scheme_id": scheme_id,
                "state": scheme.get("state", "Central"),
                "category": scheme.get("category"),
                "ministry": scheme.get("ministry"),
            },
            chunk_strategy="structure_aware",
            force=force,
        )
        active_indexer.upsert_scheme(session, scheme_payload=scheme, document_id=doc.id)

        if include_fixed_baseline:
            fixed_chunks = chunk_fixed_size(
                chunks[0].content,
                doc_type="scheme",
                citation_label=chunks[0].citation_label,
                heading=str(scheme["name"]),
                language=str(scheme.get("language") or "en"),
                metadata={"scheme_id": scheme_id, "state": scheme.get("state", "Central")},
            )
            active_indexer.index_document(
                session,
                source_id=source_id,
                external_id=scheme_id,
                doc_type="scheme",
                title=str(scheme["name"]),
                canonical_text=canonical,
                chunks=fixed_chunks,
                jurisdiction=str(scheme.get("state") or "Central"),
                language=str(scheme.get("language") or "en"),
                source_url=scheme.get("official_url"),
                raw_file_path=raw_file_path,
                metadata={"scheme_id": scheme_id},
                chunk_strategy="fixed_size",
                force=force,
            )
        results.append(res)

    return results


def ingest_schemes_json(
    session: Session,
    json_path: Path,
    *,
    indexer: IncrementalIndexer | None = None,
    include_fixed_baseline: bool = False,
    force: bool = False,
) -> list[IndexResult]:
    """Load schemes JSON array from disk and index incrementally."""
    payload: list[dict[str, Any]] = json.loads(json_path.read_text(encoding="utf-8"))
    return ingest_schemes_list(
        session,
        payload,
        raw_file_path=str(json_path),
        indexer=indexer,
        include_fixed_baseline=include_fixed_baseline,
        force=force,
    )


def fetch_and_ingest_myscheme_json(
    session: Session,
    *,
    url: str,
    filename: str = "myscheme_snapshot.json",
    indexer: IncrementalIndexer | None = None,
    force: bool = False,
) -> list[IndexResult]:
    """Download a myScheme JSON snapshot politely and index all schemes."""
    fetcher = PoliteHttpFetcher(source_id="myscheme")
    raw_path = fetcher.fetch_bytes(url, filename, force=force)
    results = ingest_schemes_json(session, raw_path, indexer=indexer, force=force)
    update_source_last_fetched("myscheme")
    return results
