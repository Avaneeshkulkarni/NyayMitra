"""Ablation study: dense vs hybrid vs hybrid+rerank and fixed-size vs structure-aware chunking."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from eval.metrics import EvalSummary
from eval.run_eval import build_inmemory_eval_session, evaluate_pipeline, load_eval_dataset

ROOT_DIR = Path(__file__).resolve().parent.parent


def run_ablations(categories: set[str] | None = None) -> list[EvalSummary]:
    """Run all 4 retrieval/chunking configurations on the evaluation set."""
    active_cats = categories or {"statute", "case_law", "scheme"}
    items = load_eval_dataset(categories=active_cats)
    session = build_inmemory_eval_session(include_fixed_baseline=True)

    configs: list[tuple[str, str, str]] = [
        ("Fixed-size + Dense", "dense", "fixed_size"),
        ("Structure-aware + Dense", "dense", "structure_aware"),
        ("Structure-aware + Hybrid (RRF)", "hybrid", "structure_aware"),
        ("Structure-aware + Hybrid + Rerank", "hybrid_rerank", "structure_aware"),
    ]

    results: list[EvalSummary] = []
    try:
        for label, mode, strategy in configs:
            summary = evaluate_pipeline(
                session,
                items,
                label=label,
                mode=mode,  # type: ignore[arg-type]
                chunk_strategy=strategy,
            )
            results.append(summary)
    finally:
        session.close()

    return results


def format_markdown_table(summaries: list[EvalSummary]) -> str:
    """Render ablation summaries as a GitHub-flavored Markdown table."""
    lines = [
        "| Configuration | Recall@5 | MRR | Citation Acc. | Faithfulness | Refusal Acc. | Latency (ms) | Cost/Query (USD) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in summaries:
        lines.append(
            f"| {s.label} | {s.recall_at_5:.3f} | {s.mrr:.3f} | {s.citation_accuracy:.3f} | "
            f"{s.faithfulness:.3f} | {s.refusal_accuracy:.3f} | {s.avg_latency_ms:.2f} | ${s.avg_cost_usd:.5f} |"
        )
    return "\n".join(lines)


def update_readme_results(table_md: str, readme_path: Path | None = None) -> None:
    """Insert or replace the ablation results table inside README.md."""
    target = readme_path or (ROOT_DIR / "README.md")
    text = target.read_text(encoding="utf-8") if target.exists() else "# NyayaMitra\n"
    block = f"<!-- EVAL_RESULTS_START -->\n{table_md}\n<!-- EVAL_RESULTS_END -->"

    pattern = re.compile(
        r"<!-- EVAL_RESULTS_START -->.*?<!-- EVAL_RESULTS_END -->",
        re.DOTALL,
    )
    if pattern.search(text):
        updated = pattern.sub(block, text)
    else:
        updated = f"{text.rstrip()}\n\n## Evaluation Ablation Results\n\n{block}\n"
    target.write_text(updated, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NyayaMitra chunking & retrieval ablations.")
    parser.add_argument("--write-readme", action="store_true", help="Write results table to README.md")
    args = parser.parse_args()

    summaries = run_ablations()
    table = format_markdown_table(summaries)
    print(table)
    if args.write_readme:
        update_readme_results(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
