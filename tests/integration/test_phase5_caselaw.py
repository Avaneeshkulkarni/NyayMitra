"""Phase 5 integration tests: judgment ingestion, case-law MCP tools, citation graph, 100-item eval."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from mcp.server.mcpserver import MCPServer
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db.models import Base
from eval.run_eval import (
    build_inmemory_eval_session,
    check_regression,
    evaluate_pipeline,
    load_eval_dataset,
)
from ingestion.chunkers.judgment_chunker import chunk_judgment_text
from ingestion.embedder import DeterministicHashEmbedder
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.seed_sample import seed_sample_corpus
from mcp_server.context import set_runtime_context
from mcp_server.server import build_mcp_server
from rag.analysis.citation_graph import extract_citation_edges_from_text
from rag.llm.providers import MockGroundedLLMClient
from rag.pipeline import NyayaMitraPipeline
from rag.retrieval.reranker import LexicalOverlapReranker
from rag.verification.safety import MANDATORY_DISCLAIMER


@pytest.fixture()
def seeded_mcp_with_cases() -> Iterator[MCPServer]:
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


def test_raw_judgment_text_chunking_and_edge_extraction() -> None:
    raw = """
    CORAM: Justice A.K. Sikri, Justice R.F. Nariman
    DATE: 2019-05-10
    FACTS:
    Appellant challenged an arrest made without compliance with Section 41A CrPC.
    ISSUES:
    Whether arrest without written checklist violates Article 21.
    REASONING:
    Following (2014) 8 SCC 273, police officers must serve notice before arrest.
    We distinguish (1997) 1 SCC 416 on custodial memo timelines.
    HOLDING:
    Appeal allowed and bail granted.
    """
    chunks = chunk_judgment_text(
        raw,
        case_id="sample-hc-2019",
        case_title="Sample Appellant v. State",
        citation="2019 INSC 404",
    )
    assert [c.section_ref for c in chunks] == ["facts", "issues", "reasoning", "holding"]
    assert chunks[0].metadata["year"] == 2019
    assert len(chunks[0].metadata["bench"]) == 2
    assert "criminal_procedure_and_bail" in chunks[0].metadata["topics"]

    edges = extract_citation_edges_from_text("sample-hc-2019", raw, self_citation="2019 INSC 404")
    rels = {e["target_citation"]: e["relation"] for e in edges}
    assert rels["(2014) 8 SCC 273"] == "follows"
    assert rels["(1997) 1 SCC 416"] == "distinguishes"


async def test_caselaw_mcp_tools(seeded_mcp_with_cases: MCPServer) -> None:
    server = seeded_mcp_with_cases
    tools = {t.name for t in await server.list_tools()}
    assert {
        "find_case_law",
        "summarize_judgment",
        "find_similar_cases",
        "build_citation_graph",
    } <= tools

    # find_case_law with year_range and statute filter
    res = await server.call_tool(
        "find_case_law",
        {
            "query": "right to privacy Aadhaar proportionality",
            "court": "Supreme Court",
            "year_range": "2015-2020",
            "statute": "Article 21",
        },
    )
    data = json.loads(res.content[0].text)  # type: ignore[union-attr]
    assert data["refused"] is False
    assert any(c["case_id"] == "puttaswamy-2017" for c in data["cases"])
    assert data["disclaimer"] == MANDATORY_DISCLAIMER

    # summarize_judgment by citation
    sum_res = await server.call_tool("summarize_judgment", {"case_id": "(1973) 4 SCC 225"})
    sum_data = json.loads(sum_res.content[0].text)  # type: ignore[union-attr]
    assert sum_data["found"] is True
    assert sum_data["case_id"] == "kesavananda-bharati-1973"
    assert "basic structure" in sum_data["holding"].lower()
    assert sum_data["disclaimer"] == MANDATORY_DISCLAIMER

    # find_similar_cases excluding source case
    sim_res = await server.call_tool("find_similar_cases", {"case_text_or_id": "puttaswamy-2017", "top_k": 3})
    sim_data = json.loads(sim_res.content[0].text)  # type: ignore[union-attr]
    sim_ids = [c["case_id"] for c in sim_data["similar_cases"]]
    assert "puttaswamy-2017" not in sim_ids
    assert len(sim_ids) == 3

    # build_citation_graph
    graph_res = await server.call_tool("build_citation_graph", {"case_id": "maneka-gandhi-1978"})
    graph_data = json.loads(graph_res.content[0].text)  # type: ignore[union-attr]
    followed_by_ids = {e["source_case_id"] for e in graph_data["incoming"]["followed_by"]}
    assert "puttaswamy-2017" in followed_by_ids
    assert "hussainara-khatoon-1979" in followed_by_ids
    assert graph_data["is_overruled"] is False


def test_full_100_item_eval_passes_baseline() -> None:
    items = load_eval_dataset()
    assert len(items) == 100
    session = build_inmemory_eval_session(include_fixed_baseline=False)
    try:
        summary = evaluate_pipeline(session, items, label="full_100_hybrid_rerank")
        failures = check_regression(summary)
        assert not failures, f"Full 100-item eval regression: {failures}"
    finally:
        session.close()
