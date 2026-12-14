"""Case-law MCP tools: find_case_law, summarize_judgment, find_similar_cases, build_citation_graph."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select

from db.models import Chunk, Document, Source
from mcp_server.context import get_pipeline, open_db_session
from rag.analysis.citation_graph import query_citation_graph
from rag.retrieval.hybrid import search_hybrid
from rag.retrieval.types import RetrievalFilters
from rag.verification.safety import MANDATORY_DISCLAIMER, sanitize_untrusted_text


def _parse_year_range(year_range: str | None) -> tuple[int | None, int | None]:
    if not year_range:
        return None, None
    cleaned = year_range.strip()
    m = re.match(r"^(\d{4})?\s*[-–to]+\s*(\d{4})?$", cleaned)
    if m:
        y_min = int(m.group(1)) if m.group(1) else None
        y_max = int(m.group(2)) if m.group(2) else None
        return y_min, y_max
    if re.match(r"^\d{4}$", cleaned):
        yr = int(cleaned)
        return yr, yr
    return None, None


def find_case_law(
    query: str,
    court: str | None = None,
    year_range: str | None = None,
    statute: str | None = None,
) -> dict[str, Any]:
    """Search Supreme Court and High Court judgments with optional court, year range, and statute filters.

    Args:
        query: Legal issue, doctrine, or case name to search.
        court: Optional court filter (e.g., "Supreme Court", "Bombay High Court").
        year_range: Optional year or range (e.g., "2014-2024", "2017").
        statute: Optional statute cited filter (e.g., "Article 21", "Section 41", "IT Act").
    """
    y_min, y_max = _parse_year_range(year_range)
    filters = RetrievalFilters(
        doc_type="judgment",
        court=court,
        year_min=y_min,
        year_max=y_max,
    )
    augmented_query = f"{query} {statute}".strip() if statute else query
    pipeline = get_pipeline()

    with open_db_session() as session:
        resp = pipeline.answer(session, augmented_query, filters=filters, top_k=8)

    # Deduplicate chunks by case_id while preserving highest rank
    cases_by_id: dict[str, dict[str, Any]] = {}
    statute_low = statute.strip().lower() if statute else None
    for chunk in resp.retrieved_chunks:
        cid = str(chunk.metadata.get("case_id") or chunk.document_id)
        statutes_cited = [str(s) for s in chunk.metadata.get("statutes_cited", [])]
        if statute_low and not any(statute_low in s.lower() for s in statutes_cited) and statute_low not in chunk.content.lower():
            continue
        if cid not in cases_by_id:
            cases_by_id[cid] = {
                "case_id": cid,
                "case_title": chunk.metadata.get("case_title") or chunk.heading,
                "citation": chunk.metadata.get("citation") or chunk.citation_label,
                "court": chunk.metadata.get("court"),
                "date": chunk.metadata.get("date"),
                "year": chunk.metadata.get("year"),
                "statutes_cited": statutes_cited,
                "topics": chunk.metadata.get("topics", []),
                "matched_section": chunk.section_ref,
                "score": round(chunk.rerank_score, 4),
                "excerpt": chunk.content,
                "source": chunk.source_name,
                "last_updated": chunk.last_fetched,
            }

    return {
        "query": query,
        "answer": resp.answer,
        "retrieval_source": resp.retrieval_source,
        "official_urls": resp.official_urls,
        "refused": resp.refused,
        "cases": list(cases_by_id.values())[:5],
        "citation_verified": resp.verification.passed if resp.verification else True,
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def summarize_judgment(case_id: str) -> dict[str, Any]:
    """Return structured judgment summary: facts, issues, ratio, holding, bench, and statutes cited.

    Args:
        case_id: Case identifier (e.g., "puttaswamy-2017") or citation (e.g., "(2017) 10 SCC 1").
    """
    target = case_id.strip().lower()
    with open_db_session() as session:
        docs = list(
            session.execute(select(Document, Source).join(Source, Document.source_id == Source.id).where(Document.doc_type == "judgment")).all()
        )
        matched_doc: Document | None = None
        matched_source: Source | None = None
        for doc, src in docs:
            cid = str(doc.metadata_.get("case_id") or doc.external_id).lower()
            cit = str(doc.metadata_.get("citation") or "").lower()
            if target in (cid, cit) or target in doc.title.lower():
                matched_doc = doc
                matched_source = src
                break

        if matched_doc is None or matched_source is None:
            return {
                "found": False,
                "case_id": case_id,
                "message": f"Judgment '{case_id}' was not found in the indexed corpus.",
                "disclaimer": MANDATORY_DISCLAIMER,
            }

        chunks = list(
            session.execute(
                select(Chunk)
                .where(Chunk.document_id == matched_doc.id, Chunk.chunk_strategy == "structure_aware")
                .order_by(Chunk.chunk_index)
            )
            .scalars()
            .all()
        )

    parts: dict[str, str] = {}
    for ch in chunks:
        key = (ch.section_ref or "reasoning").lower()
        body = re.sub(r"^[^\n]+\n", "", ch.content, count=1).strip()
        parts[key] = body

    meta = dict(matched_doc.metadata_ or {})
    return {
        "found": True,
        "case_id": meta.get("case_id") or matched_doc.external_id,
        "case_title": matched_doc.title,
        "citation": meta.get("citation"),
        "court": meta.get("court") or matched_doc.jurisdiction,
        "date": meta.get("date"),
        "bench": meta.get("bench", []),
        "outcome": meta.get("outcome"),
        "statutes_cited": meta.get("statutes_cited", []),
        "topics": meta.get("topics", []),
        "facts": parts.get("facts", ""),
        "issues": parts.get("issues", ""),
        "ratio": parts.get("reasoning", ""),
        "holding": parts.get("holding", ""),
        "source": matched_source.name,
        "last_updated": matched_doc.last_fetched.date().isoformat() if matched_doc.last_fetched else None,
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def find_similar_cases(case_text_or_id: str, top_k: int = 5) -> dict[str, Any]:
    """Find semantically similar Indian judgments given a case ID/citation or raw fact/issue text.

    Args:
        case_text_or_id: Either an indexed case_id/citation or descriptive legal text.
        top_k: Maximum number of similar cases to return.
    """
    cleaned_input = sanitize_untrusted_text(case_text_or_id.strip())
    pipeline = get_pipeline()
    exclude_case_id: str | None = None
    query_text = cleaned_input

    summary = summarize_judgment(cleaned_input)
    if summary.get("found"):
        exclude_case_id = str(summary["case_id"])
        query_text = " ".join(
            [
                str(summary.get("case_title") or ""),
                str(summary.get("issues") or ""),
                str(summary.get("ratio") or ""),
                str(summary.get("holding") or ""),
            ]
        ).strip()

    with open_db_session() as session:
        hits = search_hybrid(
            session,
            query_text,
            embedder=pipeline.embedder,
            filters=RetrievalFilters(doc_type="judgment"),
            candidate_k=25,
            top_k=25,
        )

    similar: list[dict[str, Any]] = []
    seen_cases: set[str] = set()
    for ch in hits:
        cid = str(ch.metadata.get("case_id") or ch.document_id)
        if exclude_case_id and cid == exclude_case_id:
            continue
        if cid in seen_cases:
            continue
        seen_cases.add(cid)
        similar.append(
            {
                "case_id": cid,
                "case_title": ch.metadata.get("case_title") or ch.heading,
                "citation": ch.metadata.get("citation") or ch.citation_label,
                "court": ch.metadata.get("court"),
                "year": ch.metadata.get("year"),
                "topics": ch.metadata.get("topics", []),
                "statutes_cited": ch.metadata.get("statutes_cited", []),
                "rrf_score": round(ch.rrf_score, 4),
                "source": ch.source_name,
                "last_updated": ch.last_fetched,
            }
        )
        if len(similar) >= top_k:
            break

    return {
        "reference": case_text_or_id,
        "resolved_case_id": exclude_case_id,
        "similar_cases": similar,
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def build_citation_graph(case_id: str) -> dict[str, Any]:
    """Build incoming and outgoing citation relationships (cited_by, follows, distinguishes, overruled) for a judgment.

    Args:
        case_id: Case identifier (e.g., "maneka-gandhi-1978") or citation (e.g., "(1978) 1 SCC 248").
    """
    with open_db_session() as session:
        graph = query_citation_graph(session, case_id)

    return {
        **graph,
        "source": "NyayaMitra Citation Graph (AWS Open Data SC/HC Judgments)",
        "disclaimer": MANDATORY_DISCLAIMER,
    }
