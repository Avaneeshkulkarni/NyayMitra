"""Tests for Option 1 + Option 2 hybrid legal intelligence (bulk sync + live official fallback)."""

from __future__ import annotations

import io
import json
import tarfile
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from db.models import Base, Document
from eval.run_eval import build_inmemory_eval_session
from ingestion.embedder import DeterministicHashEmbedder
from ingestion.indexer import IncrementalIndexer
from ingestion.parsers.pdf_parser import ParsedPDF
from ingestion.pipelines.aws_bulk import sync_aws_tar_archive
from ingestion.pipelines.indiacode_bulk import resolve_indiacode_pdf_url
from rag.llm.providers import MockGroundedLLMClient
from rag.pipeline import NyayaMitraPipeline
from rag.retrieval.live_fallback import (
    GeminiLiveOfficialFallback,
    is_official_indian_source,
)
from rag.retrieval.reranker import LexicalOverlapReranker
from rag.retrieval.types import RetrievalFilters
from rag.verification.safety import MANDATORY_DISCLAIMER


def test_official_domain_allowlist() -> None:
    assert is_official_indian_source("https://www.indiacode.nic.in/handle/123456789/2187") is True
    assert is_official_indian_source("https://main.sci.gov.in/supremecourt/2024/1.pdf") is True
    assert is_official_indian_source("https://www.myscheme.gov.in/schemes/pm-kisan") is True
    assert (
        is_official_indian_source(
            "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc",
            title="indiacode.nic.in - Indian Contract Act",
        )
        is True
    )
    assert is_official_indian_source("https://en.wikipedia.org/wiki/Indian_Contract_Act") is False
    assert is_official_indian_source("https://random-legal-blog.com/article") is False


def test_gemini_live_fallback_filters_unofficial_and_grounds_official() -> None:
    def _mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "test-key"
        payload = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": "Under [Specific Relief Act, 1963, Section 10], specific performance of a contract is enforceable subject to Sections 11(2), 14, and 16."
                            }
                        ]
                    },
                    "groundingMetadata": {
                        "groundingChunks": [
                            {"web": {"uri": "https://random-blog.example.com/sra", "title": "Blog"}},
                            {
                                "web": {
                                    "uri": "https://www.indiacode.nic.in/handle/123456789/1583",
                                    "title": "indiacode.nic.in - Specific Relief Act, 1963",
                                }
                            },
                        ],
                        "groundingSupports": [
                            {
                                "segment": {"text": "Specific performance is enforceable under Section 10."},
                                "groundingChunkIndices": [1],
                            }
                        ],
                    },
                }
            ],
            "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 40},
        }
        return httpx.Response(200, json=payload)

    client = httpx.Client(transport=httpx.MockTransport(_mock_handler))
    fb = GeminiLiveOfficialFallback(api_key="test-key", http_client=client)
    res = fb.search_and_answer("Explain Specific Relief Act Section 10")
    assert res.used_fallback is True
    assert len(res.official_urls) == 1
    assert "indiacode.nic.in" in res.official_urls[0]["url"]
    assert res.chunks[0].citation_label == "Specific Relief Act, 1963, Section 10"


def test_hybrid_pipeline_local_first_then_live_fallback() -> None:
    session = build_inmemory_eval_session(include_fixed_baseline=False)

    def _mock_handler(_req: httpx.Request) -> httpx.Response:
        body = json.loads(_req.content.decode("utf-8"))
        q = body["contents"][0]["parts"][0]["text"]
        if "401(k)" in q:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": "Insufficient information in official Indian sources to answer this question."}
                                ]
                            },
                            "groundingMetadata": {"groundingChunks": [], "groundingSupports": []},
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "Under [Transfer of Property Act, 1882, Section 54], sale is a transfer of ownership in exchange for a price paid or promised."}
                            ]
                        },
                        "groundingMetadata": {
                            "groundingChunks": [
                                {
                                    "web": {
                                        "uri": "https://www.indiacode.nic.in/handle/123456789/2338",
                                        "title": "indiacode.nic.in - Transfer of Property Act",
                                    }
                                }
                            ],
                            "groundingSupports": [
                                {
                                    "segment": {"text": "Sale is a transfer of ownership in exchange for a price."},
                                    "groundingChunkIndices": [0],
                                }
                            ],
                        },
                    }
                ]
            },
        )

    fb = GeminiLiveOfficialFallback(
        api_key="test-key",
        http_client=httpx.Client(transport=httpx.MockTransport(_mock_handler)),
    )
    pipeline = NyayaMitraPipeline(
        embedder=DeterministicHashEmbedder(),
        reranker=LexicalOverlapReranker(),
        llm=MockGroundedLLMClient(),
        live_fallback=fb,
    )

    try:
        # 1. Local hit -> stays on local_index
        local_resp = pipeline.answer(
            session,
            "What is the penalty for dishonour of cheque under NI Act Section 138?",
            filters=RetrievalFilters(doc_type="statute"),
            allow_live_fallback=True,
        )
        assert local_resp.retrieval_source == "local_index"
        assert local_resp.refused is False

        # 2. Local miss on Indian Act -> uses live_official_fallback
        live_resp = pipeline.answer(
            session,
            "How is sale defined under Transfer of Property Act 1882 Section 54?",
            filters=RetrievalFilters(doc_type="statute"),
            allow_live_fallback=True,
        )
        assert live_resp.retrieval_source == "live_official_fallback"
        assert live_resp.refused is False
        assert len(live_resp.official_urls) == 1
        assert MANDATORY_DISCLAIMER in live_resp.answer

        # 3. Out-of-scope foreign law -> still refuses
        ref_resp = pipeline.answer(
            session,
            "Explain US Internal Revenue Code Section 401(k) rollover",
            filters=RetrievalFilters(doc_type="statute"),
            allow_live_fallback=True,
        )
        assert ref_resp.refused is True
        assert ref_resp.retrieval_source == "refused"
    finally:
        session.close()


def test_aws_tar_bulk_sync_and_indiacode_bitstream_resolver(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Build a synthetic tar containing 2 judgment PDFs
    tar_path = tmp_path / "sc_2024_english.tar"
    with tarfile.open(tar_path, "w") as tf:
        for name in ("2024_INSC_101.pdf", "2024_INSC_102.pdf"):
            data = f"%PDF-1.4 dummy {name}".encode()
            info = tarfile.TarInfo(name=f"english/{name}")
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))

    def _fake_parse_pdf(pdf_path: Path, **_kwargs: object) -> ParsedPDF:
        return ParsedPDF(
            text=(
                f"DATE: 2024-03-15\nCORAM: Justice A. Khanna\n"
                f"FACTS:\nCase {pdf_path.stem} facts.\n"
                f"REASONING:\nFollowing (2017) 10 SCC 1 on Article 21 proportionality.\n"
                f"HOLDING:\nAppeal disposed."
            ),
            page_count=2,
            used_ocr=False,
            extractor="pymupdf",
        )

    monkeypatch.setattr("ingestion.pipelines.aws_judgments.parse_pdf", _fake_parse_pdf)

    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    indexer = IncrementalIndexer(embedder=DeterministicHashEmbedder())

    with Session(engine) as session:
        stats1 = sync_aws_tar_archive(session, tar_path, year=2024, limit=5, indexer=indexer)
        session.commit()
        assert stats1["processed"] == 2
        assert stats1["inserted"] == 2
        assert session.scalar(select(func.count()).select_from(Document)) == 2

        # Idempotent re-run skips both
        stats2 = sync_aws_tar_archive(session, tar_path, year=2024, limit=5, indexer=indexer)
        assert stats2["skipped"] == 2

    html = '<a href="/bitstream/123456789/20062/1/A2023-45.pdf">Download Act PDF</a>'
    resolved = resolve_indiacode_pdf_url("https://www.indiacode.nic.in/handle/123456789/20062", html_text=html)
    assert resolved == "https://www.indiacode.nic.in/bitstream/123456789/20062/1/A2023-45.pdf"
