"""Keyword / full-text retrieval via Postgres tsvector and portable BM25 fallback."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from db.models import Chunk, Document, Source
from rag.retrieval.dense import _matches_filters, _row_to_retrieved
from rag.retrieval.types import RetrievalFilters, RetrievedChunk

_TOKEN_RE = re.compile(r"\w+")


def _tokenize(text_val: str) -> list[str]:
    return _TOKEN_RE.findall(text_val.lower())


def _bm25_scores(
    query_tokens: list[str],
    docs_tokens: list[list[str]],
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    if not query_tokens or not docs_tokens:
        return [0.0] * len(docs_tokens)

    n_docs = len(docs_tokens)
    avgdl = sum(len(d) for d in docs_tokens) / max(n_docs, 1)
    df: Counter[str] = Counter()
    for doc_toks in docs_tokens:
        for tok in set(doc_toks):
            df[tok] += 1

    scores: list[float] = []
    for doc_toks in docs_tokens:
        tf = Counter(doc_toks)
        dl = len(doc_toks)
        score = 0.0
        for q in query_tokens:
            if q not in tf:
                continue
            idf = math.log((n_docs - df[q] + 0.5) / (df[q] + 0.5) + 1.0)
            freq = tf[q]
            denom = freq + k1 * (1.0 - b + b * dl / max(avgdl, 1.0))
            score += idf * (freq * (k1 + 1.0)) / max(denom, 1e-9)
        scores.append(score)
    return scores


def search_lexical(
    session: Session,
    query: str,
    *,
    filters: RetrievalFilters | None = None,
    top_k: int = 15,
) -> list[RetrievedChunk]:
    """Retrieve top_k chunks using Postgres tsvector FTS or portable BM25 fallback."""
    active_filters = filters or RetrievalFilters()
    bind = session.get_bind()
    dialect = bind.dialect.name if bind is not None else "sqlite"

    if dialect == "postgresql":
        where_clauses = [
            "c.chunk_strategy = :chunk_strategy",
            "c.tsv @@ websearch_to_tsquery('simple', :query)",
        ]
        params: dict[str, Any] = {
            "query": query,
            "chunk_strategy": active_filters.chunk_strategy,
            "top_k": top_k,
        }
        if active_filters.doc_type:
            where_clauses.append("c.doc_type = :doc_type")
            params["doc_type"] = active_filters.doc_type
        if active_filters.language:
            where_clauses.append("c.language = :language")
            params["language"] = active_filters.language
        if active_filters.state:
            where_clauses.append(
                "(LOWER(COALESCE(c.metadata->>'state', d.jurisdiction, '')) = LOWER(:state))"
            )
            params["state"] = active_filters.state
        if active_filters.act:
            where_clauses.append(
                "(LOWER(COALESCE(c.metadata->>'act', d.title, '')) LIKE LOWER(:act_pat) "
                "OR LOWER(COALESCE(c.metadata->>'act_short', '')) LIKE LOWER(:act_pat))"
            )
            params["act_pat"] = f"%{active_filters.act}%"
        if active_filters.court:
            where_clauses.append("LOWER(COALESCE(c.metadata->>'court', '')) LIKE LOWER(:court_pat)")
            params["court_pat"] = f"%{active_filters.court}%"
        if active_filters.year_min is not None:
            where_clauses.append("CAST(c.metadata->>'year' AS INTEGER) >= :year_min")
            params["year_min"] = active_filters.year_min
        if active_filters.year_max is not None:
            where_clauses.append("CAST(c.metadata->>'year' AS INTEGER) <= :year_max")
            params["year_max"] = active_filters.year_max

        sql = text(
            f"""
            SELECT
                c.id::text AS chunk_id,
                c.document_id::text AS document_id,
                c.doc_type,
                c.citation_label,
                c.section_ref,
                c.heading,
                c.content,
                c.language,
                c.metadata,
                s.name AS source_name,
                to_char(d.last_fetched, 'YYYY-MM-DD') AS last_fetched,
                ts_rank_cd(c.tsv, websearch_to_tsquery('simple', :query)) AS lexical_score
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            JOIN sources s ON s.id = d.source_id
            WHERE {' AND '.join(where_clauses)}
            ORDER BY lexical_score DESC
            LIMIT :top_k
            """
        )
        rows = session.execute(sql, params).mappings().all()
        return [
            RetrievedChunk(
                chunk_id=row["chunk_id"],
                document_id=row["document_id"],
                doc_type=row["doc_type"],
                citation_label=row["citation_label"],
                section_ref=row["section_ref"],
                heading=row["heading"],
                content=row["content"],
                language=row["language"],
                metadata=dict(row["metadata"] or {}),
                source_name=row["source_name"],
                last_fetched=row["last_fetched"],
                lexical_score=float(row["lexical_score"] or 0.0),
            )
            for row in rows
        ]

    # Portable BM25 fallback on SQLite/in-memory sessions
    stmt = (
        select(Chunk, Document, Source)
        .join(Document, Chunk.document_id == Document.id)
        .join(Source, Document.source_id == Source.id)
        .where(Chunk.chunk_strategy == active_filters.chunk_strategy)
    )
    candidates: list[tuple[Chunk, Document, Source]] = []
    docs_tokens: list[list[str]] = []
    for chunk, doc, source in session.execute(stmt).all():
        if not _matches_filters(chunk, doc, active_filters):
            continue
        candidates.append((chunk, doc, source))
        full_str = f"{chunk.citation_label} {chunk.heading or ''} {chunk.content}"
        docs_tokens.append(_tokenize(full_str))

    q_tokens = _tokenize(query)
    scores = _bm25_scores(q_tokens, docs_tokens)

    results: list[RetrievedChunk] = []
    for (chunk, doc, source), score in zip(candidates, scores, strict=True):
        if score <= 0.0:
            continue
        item = _row_to_retrieved(chunk, doc, source)
        item.lexical_score = score
        results.append(item)

    results.sort(key=lambda r: r.lexical_score, reverse=True)
    return results[:top_k]
