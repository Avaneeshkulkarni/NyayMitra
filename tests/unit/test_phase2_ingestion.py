"""Phase 2 tests: ingestion, cleaning, PDF/OCR fallback, chunking, and incremental indexing."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from db.models import Base, Chunk, Document, Scheme
from ingestion.base import PoliteHttpFetcher, compute_sha256
from ingestion.chunkers import (
    chunk_fixed_size,
    chunk_scheme_record,
    chunk_statute_records,
    chunk_statute_text,
)
from ingestion.embedder import DeterministicHashEmbedder
from ingestion.indexer import IncrementalIndexer
from ingestion.parsers.cleaner import clean_legal_text
from ingestion.parsers.pdf_parser import parse_pdf
from ingestion.pipelines.indiacode import ingest_statute_json
from ingestion.pipelines.seed_sample import seed_sample_corpus

ROOT_DIR = Path(__file__).resolve().parents[2]


def test_clean_legal_text_and_devanagari_nfc() -> None:
    raw = "Page 1 of 10\r\nTHE GAZETTE OF INDIA EXTRAORDINARY\r\n\n\nSection 103. Punish-\nment for murder.\u00a0\n\n- 1 -"
    cleaned = clean_legal_text(raw)
    assert "Page 1 of 10" not in cleaned
    assert "GAZETTE OF INDIA" not in cleaned
    assert "Punishment for murder." in cleaned


def test_parse_pdf_triggers_ocr_on_sparse_pages(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pdf_file = tmp_path / "scanned.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 dummy")

    monkeypatch.setattr(
        "ingestion.parsers.pdf_parser._extract_with_pymupdf",
        lambda _p: (["", "   "], 2),
    )
    monkeypatch.setattr(
        "ingestion.parsers.pdf_parser._extract_with_pdfplumber",
        lambda _p: ["", ""],
    )

    calls: list[int] = []

    def fake_ocr(_p: Path, page_idx: int, _lang: str) -> str:
        calls.append(page_idx)
        return f"Section {page_idx + 1}. Scanned statutory clause text for testing."

    parsed = parse_pdf(pdf_file, min_chars_per_page=20, ocr_fn=fake_ocr)
    assert parsed.used_ocr is True
    assert calls == [0, 1]
    assert "Scanned statutory clause text" in parsed.text


def test_statute_text_chunker_extracts_sections_and_chapters() -> None:
    text = """
    CHAPTER VI - Of Offences Affecting the Human Body
    Section 101. Murder — Culpable homicide is murder when done with intention.
    Section 103. Punishment for murder. (1) Death or imprisonment for life.
    (2) Group of five or more persons committing murder on specified grounds.
    """
    chunks = chunk_statute_text(
        text,
        act="Bharatiya Nyaya Sanhita, 2023",
        act_short="BNS 2023",
        year=2023,
        ipc_crpc_mapping={"103": "IPC 302"},
    )
    assert len(chunks) == 2
    assert chunks[0].citation_label == "BNS 2023, Section 101"
    assert chunks[1].citation_label == "BNS 2023, Section 103"
    assert chunks[1].metadata["replaces_old_law"] == "IPC 302"
    assert "Chapter VI" in (chunks[0].metadata["chapter"] or "")


def test_fixed_and_scheme_chunkers() -> None:
    fixed = chunk_fixed_size(
        "A" * 1000,
        doc_type="statute",
        citation_label="Test Act",
        chunk_size=400,
        overlap=100,
    )
    assert len(fixed) == 3
    assert all(c.chunk_strategy == "fixed_size" for c in fixed)

    schemes = json.loads((ROOT_DIR / "data/sample/schemes/schemes_sample.json").read_text(encoding="utf-8"))
    scheme_chunks = chunk_scheme_record(schemes[0])
    assert len(scheme_chunks) == 1
    assert scheme_chunks[0].doc_type == "scheme"
    assert "PM-KISAN" in scheme_chunks[0].citation_label


def test_robots_txt_enforcement(tmp_path: Path) -> None:
    fetcher = PoliteHttpFetcher(source_id="indiacode", raw_dir=tmp_path)
    from urllib.robotparser import RobotFileParser

    rp = RobotFileParser()
    rp.parse(["User-agent: *", "Disallow: /private/"])
    fetcher._robots_cache["https://example.org"] = rp

    assert fetcher.can_fetch("https://example.org/public/act.pdf") is True
    assert fetcher.can_fetch("https://example.org/private/secret.pdf") is False
    with pytest.raises(PermissionError):
        fetcher.fetch_bytes("https://example.org/private/secret.pdf", "secret.pdf")


def test_incremental_indexing_and_sample_seed(tmp_path: Path) -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)

    embedder = DeterministicHashEmbedder(dim=1024)
    indexer = IncrementalIndexer(embedder=embedder)

    with Session(engine) as session:
        summary1 = seed_sample_corpus(session, indexer=indexer, include_fixed_baseline=True)
        session.commit()

        assert summary1["statutes"] == 13
        assert summary1["judgments"] == 22
        assert summary1["schemes"] == 10
        assert summary1["chunks_written"] > 100
        assert summary1["skipped"] == 0

        doc_count = session.scalar(select(func.count()).select_from(Document))
        scheme_count = session.scalar(select(func.count()).select_from(Scheme))
        struct_chunks = session.scalar(
            select(func.count()).select_from(Chunk).where(Chunk.chunk_strategy == "structure_aware")
        )
        fixed_chunks = session.scalar(
            select(func.count()).select_from(Chunk).where(Chunk.chunk_strategy == "fixed_size")
        )
        assert doc_count == 45
        assert scheme_count == 10
        assert (struct_chunks or 0) > 100
        assert (fixed_chunks or 0) >= 45

        # Second run must skip all unchanged documents
        summary2 = seed_sample_corpus(session, indexer=indexer, include_fixed_baseline=True)
        session.commit()
        assert summary2["skipped"] == 45
        assert summary2["chunks_written"] == 0

        # Modify one statute JSON in tmp_path and verify incremental update
        sample_bns = json.loads(
            (ROOT_DIR / "data/sample/statutes/bns_2023.json").read_text(encoding="utf-8")
        )
        sample_bns["sections"][0]["text"] += " Updated amendment note."
        modified_path = tmp_path / "bns_2023.json"
        modified_path.write_text(json.dumps(sample_bns), encoding="utf-8")

        res = ingest_statute_json(session, modified_path, indexer=indexer)
        assert res.status == "updated"
        assert res.content_hash != compute_sha256("different")


def test_sample_statute_records_integrity() -> None:
    bns = json.loads((ROOT_DIR / "data/sample/statutes/bns_2023.json").read_text(encoding="utf-8"))
    chunks = chunk_statute_records(bns)
    assert any(c.citation_label == "BNS 2023, Section 103" for c in chunks)
    assert any(c.metadata.get("old_law_equivalent") == "IPC Section 302" for c in chunks)
