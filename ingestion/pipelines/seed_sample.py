"""Seed checked-in sample corpus into PostgreSQL for instant docker-compose startup."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from config.settings import get_settings
from db.session import get_session, init_db
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.aws_judgments import ingest_judgments_json
from ingestion.pipelines.indiacode import ingest_statute_json
from ingestion.pipelines.myscheme import ingest_schemes_json


def seed_sample_corpus(
    session: Session,
    *,
    sample_dir: Path | None = None,
    indexer: IncrementalIndexer | None = None,
    include_fixed_baseline: bool = True,
) -> dict[str, int]:
    """Idempotently load sample statutes, judgments, and schemes into the database."""
    base_dir = sample_dir or (get_settings().data_dir / "sample")
    active_indexer = indexer or IncrementalIndexer()
    active_indexer.sync_sources(session)

    counts = {"statutes": 0, "judgments": 0, "schemes": 0, "chunks_written": 0, "skipped": 0}

    statutes_dir = base_dir / "statutes"
    if statutes_dir.exists():
        for json_file in sorted(statutes_dir.glob("*.json")):
            res = ingest_statute_json(
                session,
                json_file,
                indexer=active_indexer,
                include_fixed_baseline=include_fixed_baseline,
            )
            counts["statutes"] += 1
            counts["chunks_written"] += res.chunks_written
            if res.status == "skipped":
                counts["skipped"] += 1

    judgments_dir = base_dir / "judgments"
    if judgments_dir.exists():
        for json_file in sorted(judgments_dir.glob("*.json")):
            results = ingest_judgments_json(
                session,
                json_file,
                indexer=active_indexer,
                include_fixed_baseline=include_fixed_baseline,
            )
            counts["judgments"] += len(results)
            counts["chunks_written"] += sum(r.chunks_written for r in results)
            counts["skipped"] += sum(1 for r in results if r.status == "skipped")

    schemes_dir = base_dir / "schemes"
    if schemes_dir.exists():
        for json_file in sorted(schemes_dir.glob("*.json")):
            results = ingest_schemes_json(
                session,
                json_file,
                indexer=active_indexer,
                include_fixed_baseline=include_fixed_baseline,
            )
            counts["schemes"] += len(results)
            counts["chunks_written"] += sum(r.chunks_written for r in results)
            counts["skipped"] += sum(1 for r in results if r.status == "skipped")

    return counts


def main() -> None:
    """CLI entrypoint used by docker-compose seed-init service."""
    init_db()
    with get_session() as session:
        summary = seed_sample_corpus(session)
    print(f"Seed complete: {summary}")


if __name__ == "__main__":
    main()
