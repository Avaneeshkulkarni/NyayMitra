"""Bulk AWS Open Data Supreme Court / High Court judgment sync (streaming tar/PDF -> index)."""

from __future__ import annotations

import argparse
import re
import tarfile
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from config.settings import get_settings
from db.session import get_session, init_db
from ingestion.base import PoliteHttpFetcher, update_source_last_fetched
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.aws_judgments import ingest_judgment_pdf

_AWS_SC_BUCKET = "indian-supreme-court-judgments"


def _derive_case_title(member_name: str, fallback_idx: int) -> tuple[str, str]:
    stem = Path(member_name).stem
    clean_id = re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-").lower() or f"sc-case-{fallback_idx}"
    pretty = re.sub(r"[_-]+", " ", stem).strip() or f"Supreme Court Judgment {fallback_idx}"
    return clean_id, pretty[:160]


def sync_aws_tar_archive(
    session: Session,
    tar_path: Path,
    *,
    year: int,
    limit: int = 100,
    court: str = "Supreme Court of India",
    source_id: str = "aws_sc_judgments",
    indexer: IncrementalIndexer | None = None,
    force: bool = False,
) -> dict[str, int]:
    """Extract up to `limit` PDF judgments from an AWS Open Data tar archive and index incrementally."""
    active_indexer = indexer or IncrementalIndexer()
    active_indexer.sync_sources(session)

    stats = {"processed": 0, "inserted": 0, "updated": 0, "skipped": 0, "failed": 0}
    with tempfile.TemporaryDirectory() as tmp_dir, tarfile.open(tar_path, "r:*") as tf:
        tmp_root = Path(tmp_dir)
        for member in tf.getmembers():
            if stats["processed"] >= limit:
                break
            if not member.isfile() or not member.name.lower().endswith(".pdf"):
                continue

            # Guard against tar path traversal
            safe_name = Path(member.name).name
            if not safe_name:
                continue
            extracted = tmp_root / safe_name
            file_obj = tf.extractfile(member)
            if file_obj is None:
                continue
            extracted.write_bytes(file_obj.read())

            case_id, case_title = _derive_case_title(safe_name, stats["processed"] + 1)
            source_url = (
                f"https://{_AWS_SC_BUCKET}.s3.amazonaws.com/data/tar/year={year}/english/{safe_name}"
            )
            try:
                res = ingest_judgment_pdf(
                    session,
                    pdf_path=extracted,
                    case_id=f"{year}-{case_id}",
                    case_title=case_title,
                    court=court,
                    source_id=source_id,
                    source_url=source_url,
                    indexer=active_indexer,
                    force=force,
                )
                stats["processed"] += 1
                if res.status in stats:
                    stats[res.status] += 1
            except Exception:
                stats["failed"] += 1

    return stats


def sync_aws_sc_year(
    session: Session,
    *,
    year: int = 2024,
    limit: int = 100,
    indexer: IncrementalIndexer | None = None,
    force: bool = False,
) -> dict[str, int]:
    """Download the AWS Open Data Supreme Court yearly English tar archive and ingest up to `limit` PDFs."""
    url = f"https://{_AWS_SC_BUCKET}.s3.amazonaws.com/data/tar/year={year}/english/english.tar"
    fetcher = PoliteHttpFetcher(source_id="aws_sc_judgments", min_delay_seconds=0.5, timeout_seconds=180.0)
    tar_path = fetcher.fetch_bytes(url, f"sc_{year}_english.tar", force=force)
    stats = sync_aws_tar_archive(
        session,
        tar_path,
        year=year,
        limit=limit,
        indexer=indexer,
        force=force,
    )
    update_source_last_fetched("aws_sc_judgments")
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Bulk sync Supreme Court judgments from AWS Open Data.")
    parser.add_argument("--year", type=int, default=2024, help="Judgment year (1950-2026)")
    parser.add_argument("--limit", type=int, default=100, help="Max PDFs to ingest from the yearly archive")
    parser.add_argument("--force", action="store_true", help="Force re-download and re-index")
    args = parser.parse_args()

    init_db(get_settings().database_url)
    with get_session() as session:
        summary = sync_aws_sc_year(session, year=args.year, limit=args.limit, force=args.force)
    print(f"AWS SC sync complete (year={args.year}): {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
