"""Phase 7 tests: multilingual query processing, limitation/drafting/legal-aid MCP tools, FastAPI."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver import MCPServer
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.main import create_app
from db.models import Base
from ingestion.embedder import DeterministicHashEmbedder
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.seed_sample import seed_sample_corpus
from mcp_server.context import set_runtime_context
from mcp_server.server import build_mcp_server
from rag.analysis.readability import compute_readability
from rag.llm.providers import MockGroundedLLMClient
from rag.pipeline import NyayaMitraPipeline
from rag.query import detect_language, rewrite_legal_query, route_intent
from rag.retrieval.reranker import LexicalOverlapReranker
from rag.verification.safety import MANDATORY_DISCLAIMER


@pytest.fixture()
def seeded_env() -> Iterator[MCPServer]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    embedder = DeterministicHashEmbedder(dim=1024)
    indexer = IncrementalIndexer(embedder=embedder)

    with Session(engine) as session:
        seed_sample_corpus(session, indexer=indexer, include_fixed_baseline=False)
        session.commit()

    @contextmanager
    def _session_provider() -> Iterator[Session]:
        with Session(engine) as s:
            yield s

    pipeline = NyayaMitraPipeline(
        embedder=embedder,
        reranker=LexicalOverlapReranker(),
        llm=MockGroundedLLMClient(),
    )
    set_runtime_context(session_provider=_session_provider, pipeline=pipeline)
    server = build_mcp_server()
    try:
        yield server
    finally:
        set_runtime_context(session_provider=None, pipeline=None)


def test_multilingual_detection_routing_and_rewriting() -> None:
    assert detect_language("What is BNS Section 103?") == "en"
    assert detect_language("हत्या की सजा क्या है? मेरा अधिकार बताएं") == "hi"
    assert detect_language("माझी लाडकी बहीण योजना माहिती काय आहे?") == "mr"

    rewritten_hi, lang_hi = rewrite_legal_query("आरटीआई आवेदन की समय सीमा क्या है?")
    assert lang_hi == "hi"
    assert "RTI Act 2005" in rewritten_hi

    rewritten_old, _ = rewrite_legal_query("What replaced IPC 302?")
    assert "BNS 2023 Section 103" in rewritten_old

    assert route_intent("Review indemnity clause in my contract").intent == "document_analysis"
    assert route_intent("Am I eligible for PM-KISAN yojana?").intent == "scheme"
    assert route_intent("Explain Puttaswamy judgment on privacy").intent == "case_law"
    assert route_intent("Punishment under BNS Section 303").intent == "statute"

    rb = compute_readability("This is a short plain sentence. You have rights.")
    assert rb["readability_score"] >= 60.0


async def test_limitation_drafting_and_legal_aid_mcp_tools(seeded_env: MCPServer) -> None:
    server = seeded_env
    tools = {t.name for t in await server.list_tools()}
    assert {
        "calculate_limitation_period",
        "draft_legal_notice",
        "draft_rti_application",
        "draft_consumer_complaint",
        "find_legal_aid",
    } <= tools

    lim_res = await server.call_tool(
        "calculate_limitation_period",
        {"case_type": "consumer_complaint", "event_date": "2024-02-29"},
    )
    lim_data = json.loads(lim_res.content[0].text)  # type: ignore[union-attr]
    assert lim_data["found"] is True
    assert lim_data["deadline_date"] == "2026-02-28"
    assert "Section 69" in lim_data["citation"]
    assert lim_data["disclaimer"] == MANDATORY_DISCLAIMER

    notice_res = await server.call_tool(
        "draft_legal_notice",
        {
            "sender_name": "Aarav Sharma",
            "recipient_name": "ABC Electronics",
            "issue_summary": "Defective laptop delivered and refund denied under consumer law",
            "demand_or_relief": "Refund Rs. 65,000 within 15 days",
        },
    )
    notice_data = json.loads(notice_res.content[0].text)  # type: ignore[union-attr]
    assert MANDATORY_DISCLAIMER in notice_data["draft"]
    assert "ABC Electronics" in notice_data["draft"]

    rti_res = await server.call_tool(
        "draft_rti_application",
        {
            "applicant_name": "Meera Patil",
            "public_authority": "Municipal Corporation",
            "information_sought": "Status of road repair work order 2025",
            "bpl_exempt": True,
            "life_or_liberty": True,
        },
    )
    rti_data = json.loads(rti_res.content[0].text)  # type: ignore[union-attr]
    assert "48 hours" in rti_data["draft"]
    assert "Below Poverty Line" in rti_data["draft"]
    assert MANDATORY_DISCLAIMER in rti_data["draft"]

    cpa_res = await server.call_tool(
        "draft_consumer_complaint",
        {
            "complainant_name": "Rohan Verma",
            "opposite_party": "XYZ Appliances",
            "goods_or_service": "Refrigerator",
            "defect_or_deficiency": "Compressor failure within 2 months",
            "claim_amount_inr": 80000,
            "purchase_date": "2026-01-10",
        },
    )
    cpa_data = json.loads(cpa_res.content[0].text)  # type: ignore[union-attr]
    assert "District Consumer" in cpa_data["recommended_forum"]
    assert cpa_data["limitation_deadline"] == "2028-01-10"

    aid_res = await server.call_tool(
        "find_legal_aid",
        {"state": "Maharashtra", "issue": "wage dispute"},
    )
    aid_data = json.loads(aid_res.content[0].text)  # type: ignore[union-attr]
    assert "15100" in aid_data["national_authority"]["helpline"]
    assert "Maharashtra State Legal Services Authority" in aid_data["state_authority"]["authority"]


def test_fastapi_endpoints_and_multilingual_chat(seeded_env: MCPServer) -> None:
    app = create_app(rate_limit_per_minute=30)
    client = TestClient(app)

    assert client.get("/health").json()["status"] == "ok"

    chat_en = client.post("/chat", json={"query": "What is the punishment for theft under BNS 303?"})
    assert chat_en.status_code == 200
    en_json = chat_en.json()
    assert en_json["detected_language"] == "en"
    assert en_json["refused"] is False
    assert MANDATORY_DISCLAIMER in en_json["answer"]

    chat_mr = client.post(
        "/chat",
        json={"query": "माझी लाडकी बहीण योजना माहिती काय आहे?", "doc_type": "scheme"},
    )
    assert chat_mr.status_code == 200
    mr_json = chat_mr.json()
    assert mr_json["detected_language"] == "mr"
    assert mr_json["refused"] is False

    doc_res = client.post(
        "/documents/analyze",
        json={
            "document": "1. Non-Compete: Employee cannot work anywhere for 3 years after termination.",
            "mode": "contract",
        },
    )
    assert doc_res.status_code == 200
    assert doc_res.json()["overall_risk"] == "high"

    elig_res = client.post(
        "/schemes/eligibility",
        json={
            "age": 30,
            "income": 150000,
            "state": "Maharashtra",
            "category": "General",
            "occupation": "entrepreneur",
            "gender": "female",
        },
    )
    assert elig_res.status_code == 200
    assert elig_res.json()["eligible_count"] >= 1

    steps_res = client.get("/schemes/pm-kisan/steps")
    assert steps_res.status_code == 200
    assert steps_res.json()["found"] is True
