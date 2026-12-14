"""Phase 4 integration tests: MCP statute & scheme tools, resources, prompts, auth & rate limit."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

from db.models import Base
from ingestion.embedder import DeterministicHashEmbedder
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.seed_sample import seed_sample_corpus
from mcp_server.context import set_runtime_context
from mcp_server.server import build_mcp_server, create_http_app
from rag.llm.providers import MockGroundedLLMClient
from rag.pipeline import NyayaMitraPipeline
from rag.retrieval.reranker import LexicalOverlapReranker
from rag.verification.safety import MANDATORY_DISCLAIMER


@pytest.fixture()
def seeded_mcp() -> Iterator[MCPServer]:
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


async def test_mcp_discovery_tools_resources_prompts(seeded_mcp: MCPServer) -> None:
    server = seeded_mcp
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert {
        "search_statutes",
        "get_section",
        "compare_old_new_law",
        "explain_in_simple_language",
        "find_schemes",
        "check_scheme_eligibility",
        "get_application_steps",
    } <= tool_names

    templates = await server.list_resource_templates()
    uris = {str(rt.uri_template) for rt in templates}
    assert "law://{act}/{section}" in uris
    assert "scheme://{scheme_id}" in uris

    prompts = await server.list_prompts()
    prompt_names = {p.name for p in prompts}
    assert {"explain_my_rights", "review_this_contract", "am_i_eligible"} <= prompt_names


async def test_mcp_statute_tools(seeded_mcp: MCPServer) -> None:
    server = seeded_mcp

    res = await server.call_tool("get_section", {"act": "BNS 2023", "section_number": "103"})
    data = json.loads(res.content[0].text)  # type: ignore[union-attr]
    assert data["found"] is True
    assert data["citation"] == "BNS 2023, Section 103"
    assert data["disclaimer"] == MANDATORY_DISCLAIMER

    cmp_res = await server.call_tool("compare_old_new_law", {"ipc_or_crpc_section": "IPC 302"})
    cmp_data = json.loads(cmp_res.content[0].text)  # type: ignore[union-attr]
    assert cmp_data["found"] is True
    assert cmp_data["mappings"][0]["new_section"] == "103"
    assert "Punishment for murder" in (cmp_data["mappings"][0]["new_provision_text"] or "")

    search_res = await server.call_tool(
        "search_statutes",
        {"query": "What is the time limit for RTI reply?", "act": "RTI"},
    )
    search_data = json.loads(search_res.content[0].text)  # type: ignore[union-attr]
    assert search_data["refused"] is False
    assert MANDATORY_DISCLAIMER in search_data["answer"]

    simple_res = await server.call_tool(
        "explain_in_simple_language",
        {"text": "Whoever commits theft shall be punished with imprisonment up to three years.", "language": "en"},
    )
    simple_data = json.loads(simple_res.content[0].text)  # type: ignore[union-attr]
    assert "readability_score" in simple_data["output_readability"]
    assert simple_data["disclaimer"] == MANDATORY_DISCLAIMER


async def test_mcp_scheme_tools_and_resources(seeded_mcp: MCPServer) -> None:
    server = seeded_mcp

    find_res = await server.call_tool(
        "find_schemes",
        {"need": "health insurance hospitalization cover", "state": "Central"},
    )
    find_data = json.loads(find_res.content[0].text)  # type: ignore[union-attr]
    assert len(find_data["schemes"]) >= 1
    assert any("ayushman" in (s["scheme_id"] or "") for s in find_data["schemes"])

    elig_res = await server.call_tool(
        "check_scheme_eligibility",
        {
            "age": 28,
            "income": 150000,
            "state": "Maharashtra",
            "category": "OBC",
            "occupation": "entrepreneur",
            "gender": "female",
        },
    )
    elig_data = json.loads(elig_res.content[0].text)  # type: ignore[union-attr]
    eligible_ids = {s["scheme_id"] for s in elig_data["eligible_schemes"]}
    assert "maharashtra-majhi-ladki-bahin" in eligible_ids
    assert "ayushman-bharat-pmjay" in eligible_ids
    assert "stand-up-india" in eligible_ids

    steps_res = await server.call_tool("get_application_steps", {"scheme_id": "pm-kisan"})
    steps_data = json.loads(steps_res.content[0].text)  # type: ignore[union-attr]
    assert steps_data["found"] is True
    assert len(steps_data["application_steps"]) >= 3

    law_resource: Any = await server.read_resource("law://BNS%202023/103")
    law_payload = json.loads(next(iter(law_resource)).content)
    assert law_payload["found"] is True

    scheme_resource: Any = await server.read_resource("scheme://pm-kisan")
    scheme_payload = json.loads(next(iter(scheme_resource)).content)
    assert scheme_payload["scheme_id"] == "pm-kisan"

    prompt_res = await server.get_prompt(
        "explain_my_rights",
        {"situation": "Arrested without being told the grounds", "language": "en"},
    )
    assert "Informational only. Not legal advice." in prompt_res.messages[0].content.text  # type: ignore[union-attr]


def test_http_mcp_api_key_auth_and_rate_limit() -> None:
    app = create_http_app(api_key="nyaya-secret-key", rate_limit_per_minute=3)
    client = TestClient(app)

    # /health is exempt from auth
    r_health = client.get("/health")
    assert r_health.status_code == 200

    # Missing/wrong key -> 401
    r_unauth = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r_unauth.status_code == 401

    r_bad = client.post(
        "/mcp",
        headers={"X-API-Key": "wrong-key"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert r_bad.status_code == 401

    # Valid key passes auth middleware (even if Starlette lifespan/session isn't started)
    # After 3 requests from same IP, rate limiter returns 429
    for _ in range(2):
        r_ok = client.get("/health", headers={"X-API-Key": "nyaya-secret-key"})
        assert r_ok.status_code == 200
    r_limited = client.get("/health", headers={"X-API-Key": "nyaya-secret-key"})
    assert r_limited.status_code == 429
