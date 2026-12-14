"""End-to-end NyayaMitra interactive demo walkthrough (no external API keys required)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db.models import Base
from ingestion.embedder import DeterministicHashEmbedder
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.seed_sample import seed_sample_corpus
from mcp_server.context import set_runtime_context
from mcp_server.tools.caselaw import build_citation_graph, find_case_law
from mcp_server.tools.documents import analyze_contract
from mcp_server.tools.schemes import check_scheme_eligibility
from mcp_server.tools.statutes import compare_old_new_law, search_statutes
from mcp_server.tools.utilities import calculate_limitation_period
from rag.llm.providers import MockGroundedLLMClient
from rag.pipeline import NyayaMitraPipeline
from rag.retrieval.reranker import LexicalOverlapReranker


def run_demo() -> None:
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
        seeded = seed_sample_corpus(session, indexer=indexer, include_fixed_baseline=False)
        session.commit()

    @contextmanager
    def _provider() -> Iterator[Session]:
        with Session(engine) as s:
            yield s

    pipeline = NyayaMitraPipeline(
        embedder=embedder,
        reranker=LexicalOverlapReranker(),
        llm=MockGroundedLLMClient(),
    )
    set_runtime_context(session_provider=_provider, pipeline=pipeline)

    print("=== NyayaMitra Demo Walkthrough ===")
    print(f"Indexed sample corpus: {seeded}\n")

    print("1) Statute Search (RTI 30-day & 48-hr rule):")
    stat = search_statutes("What is the response time under RTI Act Section 7?", act="RTI")
    print(stat["answer"], "\n")

    print("2) Old-to-New Law Comparison (IPC 302 -> BNS 103):")
    cmp_res = compare_old_new_law("IPC 302")
    print(json.dumps(cmp_res["mappings"][0], indent=2), "\n")

    print("3) Case Law + Citation Graph (Maneka Gandhi 1978):")
    case_res = find_case_law("privacy under Article 21 proportionality", year_range="2015-2020")
    print("Top case:", case_res["cases"][0]["citation"], "-", case_res["cases"][0]["case_title"])
    graph = build_citation_graph("maneka-gandhi-1978")
    print("Followed by:", [e["source_case_id"] for e in graph["incoming"]["followed_by"]], "\n")

    print("4) Scheme Eligibility (Age 28, Income 1.5L, Maharashtra, Female, Entrepreneur):")
    elig = check_scheme_eligibility(
        age=28, income=150000, state="Maharashtra", occupation="entrepreneur", gender="female"
    )
    print("Eligible:", [s["name"] for s in elig["eligible_schemes"]], "\n")

    print("5) Contract Risk Review:")
    contract = "1. Non-Compete: Employee shall not join any competitor for 2 years after termination."
    print(json.dumps(analyze_contract(contract), indent=2), "\n")

    print("6) Limitation Calculator (Consumer Complaint from 2025-06-01):")
    print(json.dumps(calculate_limitation_period("consumer_complaint", "2025-06-01"), indent=2))


if __name__ == "__main__":
    run_demo()
