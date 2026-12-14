"""Evaluation runner and CI regression gate for NyayaMitra."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from db.models import Base
from eval.metrics import EvalSummary, compute_faithfulness, recall_at_k, reciprocal_rank
from ingestion.embedder import BaseEmbedder, DeterministicHashEmbedder
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.seed_sample import seed_sample_corpus
from rag.llm.providers import MockGroundedLLMClient
from rag.pipeline import NyayaMitraPipeline, RetrievalMode
from rag.retrieval.reranker import BaseReranker, LexicalOverlapReranker
from rag.retrieval.types import RetrievalFilters

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATASET = ROOT_DIR / "eval" / "dataset.yaml"
DEFAULT_BASELINE = ROOT_DIR / "eval" / "baseline.json"


def load_eval_dataset(
    path: Path = DEFAULT_DATASET,
    *,
    categories: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Load evaluation Q&A pairs from YAML, optionally filtered by category."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    items: list[dict[str, Any]] = list(data.get("items", []))
    if categories:
        items = [it for it in items if it.get("category") in categories]
    return items


def build_inmemory_eval_session(
    *,
    embedder: BaseEmbedder | None = None,
    include_fixed_baseline: bool = True,
) -> Session:
    """Create and seed an in-memory SQLite session with the sample corpus."""
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    session = Session(engine)
    active_embedder = embedder or DeterministicHashEmbedder(dim=1024)
    indexer = IncrementalIndexer(embedder=active_embedder)
    seed_sample_corpus(
        session,
        indexer=indexer,
        include_fixed_baseline=include_fixed_baseline,
    )
    session.commit()
    return session


def evaluate_pipeline(
    session: Session,
    items: list[dict[str, Any]],
    *,
    label: str = "hybrid_rerank",
    mode: RetrievalMode = "hybrid_rerank",
    chunk_strategy: str = "structure_aware",
    embedder: BaseEmbedder | None = None,
    reranker: BaseReranker | None = None,
    use_mock_llm: bool = True,
) -> EvalSummary:
    """Run all evaluation items and aggregate retrieval, citation, faithfulness, and refusal metrics."""
    active_embedder = embedder or DeterministicHashEmbedder(dim=1024)
    active_reranker = reranker or LexicalOverlapReranker()
    llm = MockGroundedLLMClient() if use_mock_llm else None
    pipeline = NyayaMitraPipeline(
        embedder=active_embedder,
        reranker=active_reranker,
        llm=llm,
    )

    recalls: list[float] = []
    mrrs: list[float] = []
    cit_accs: list[float] = []
    faithfulness_scores: list[float] = []
    refusal_correct: list[float] = []
    latencies: list[float] = []
    costs: list[float] = []

    answerable_count = 0
    refusal_count = 0

    for item in items:
        raw_filters = dict(item.get("filters") or {})
        filters = RetrievalFilters(
            doc_type=raw_filters.get("doc_type"),
            court=raw_filters.get("court"),
            state=raw_filters.get("state"),
            act=raw_filters.get("act"),
            chunk_strategy=chunk_strategy,
        )
        should_refuse = bool(item.get("should_refuse", False))
        expected_citations: list[str] = list(item.get("expected_citations") or [])
        expected_keywords: list[str] = list(item.get("expected_keywords") or [])

        resp = pipeline.answer(
            session,
            str(item["question"]),
            filters=filters,
            mode=mode,
            allow_live_fallback=False,
        )
        latencies.append(resp.latency_ms)
        costs.append(resp.estimated_cost_usd)

        if should_refuse:
            refusal_count += 1
            refusal_correct.append(1.0 if resp.refused else 0.0)
        else:
            answerable_count += 1
            recalls.append(recall_at_k(resp.retrieved_chunks, expected_citations, k=5))
            mrrs.append(reciprocal_rank(resp.retrieved_chunks, expected_citations, k=5))
            cit_accs.append(
                resp.verification.citation_accuracy if resp.verification else 1.0
            )
            faithfulness_scores.append(
                compute_faithfulness(
                    resp.answer,
                    resp.retrieved_chunks,
                    expected_keywords,
                    resp.verification,
                )
            )
            refusal_correct.append(0.0 if resp.refused else 1.0)

    def _avg(vals: list[float]) -> float:
        return sum(vals) / len(vals) if vals else 0.0

    return EvalSummary(
        label=label,
        total_items=len(items),
        answerable_items=answerable_count,
        refusal_items=refusal_count,
        recall_at_5=_avg(recalls),
        mrr=_avg(mrrs),
        citation_accuracy=_avg(cit_accs),
        faithfulness=_avg(faithfulness_scores),
        refusal_accuracy=_avg(refusal_correct),
        avg_latency_ms=_avg(latencies),
        avg_cost_usd=_avg(costs),
    )


def check_regression(summary: EvalSummary, baseline_path: Path = DEFAULT_BASELINE) -> list[str]:
    """Compare summary metrics against baseline.json and return failure messages if any regressed."""
    baseline: dict[str, float] = json.loads(baseline_path.read_text(encoding="utf-8"))
    failures: list[str] = []
    current = summary.to_dict()
    for metric, min_val in baseline.items():
        actual = float(current.get(metric, 0.0))
        if actual < float(min_val):
            failures.append(f"{metric}: {actual:.4f} < baseline {min_val:.4f}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NyayaMitra evaluation suite.")
    parser.add_argument(
        "--categories",
        nargs="+",
        default=["statute", "case_law", "scheme"],
        help="Categories to evaluate (statute, case_law, scheme)",
    )
    parser.add_argument("--check-baseline", action="store_true", help="Fail on baseline regression")
    args = parser.parse_args()

    items = load_eval_dataset(categories=set(args.categories))
    session = build_inmemory_eval_session(include_fixed_baseline=False)
    try:
        summary = evaluate_pipeline(session, items, label="hybrid_rerank")
    finally:
        session.close()

    print(json.dumps(summary.to_dict(), indent=2))
    if args.check_baseline:
        failures = check_regression(summary)
        if failures:
            print("REGRESSION DETECTED:", "; ".join(failures), file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
