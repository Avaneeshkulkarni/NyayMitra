"""Dense vector retrieval via pgvector (PostgreSQL) with portable SQLite cosine fallback."""

from __future__ import annotations

import json
import math
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from db.models import Chunk, Document, Source
from ingestion.embedder import BaseEmbedder, get_embedder
from rag.retrieval.types import RetrievalFilters, RetrievedChunk


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _matches_filters(
    chunk: Chunk,
    doc: Document,
    filters: RetrievalFilters,
) -> bool:
    if chunk.chunk_strategy != filters.chunk_strategy:
        return False
    if filters.doc_type and chunk.doc_type != filters.doc_type:
        return False
    if filters.language and chunk.language != filters.language:
        return False
    if filters.state:
        chunk_state = str(
            chunk.metadata_.get("state") or doc.jurisdiction or ""
        ).lower()
        if chunk_state != filters.state.lower():
            return False
    if filters.act:
        act_full = str(chunk.metadata_.get("act") or doc.title or "").lower()
        act_short = str(chunk.metadata_.get("act_short") or "").lower()
        act_q = filters.act.lower()
        if act_q not in act_full and act_q not in act_short:
            return False
    if filters.court:
        court_name = str(chunk.metadata_.get("court") or "").lower()
        if filters.court.lower() not in court_name:
            return False
    year_val = chunk.metadata_.get("year")
    if year_val is not None:
        try:
            year_int = int(year_val)
            if filters.year_min is not None and year_int < filters.year_min:
                return False
            if filters.year_max is not None and year_int > filters.year_max:
                return False
        except (TypeError, ValueError):
            pass
    elif filters.year_min is not None or filters.year_max is not None:
        return False
    return True


def _row_to_retrieved(
    chunk: Chunk,
    doc: Document,
    source: Source,
    *,
    dense_score: float = 0.0,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=str(chunk.id),
        document_id=str(doc.id),
        doc_type=chunk.doc_type,
        citation_label=chunk.citation_label,
        section_ref=chunk.section_ref,
        heading=chunk.heading,
        content=chunk.content,
        language=chunk.language,
        metadata=dict(chunk.metadata_ or {}),
        source_name=source.name,
        last_fetched=doc.last_fetched.date().isoformat() if doc.last_fetched else None,
        dense_score=dense_score,
    )


def search_dense(
    session: Session,
    query: str,
    *,
    embedder: BaseEmbedder | None = None,
    filters: RetrievalFilters | None = None,
    top_k: int = 15,
) -> list[RetrievedChunk]:
    """Retrieve top_k chunks by dense cosine similarity with metadata filtering."""
    active_filters = filters or RetrievalFilters()
    active_embedder = embedder or get_embedder()
    query_vec = active_embedder.embed_texts([query])[0]

    bind = session.get_bind()
    dialect = bind.dialect.name if bind is not None else "sqlite"

    if dialect == "postgresql":
        vec_literal = "[" + ",".join(f"{x:.6f}" for x in query_vec) + "]"
        where_clauses = ["c.chunk_strategy = :chunk_strategy", "c.embedding IS NOT NULL"]
        params: dict[str, Any] = {
            "qvec": vec_literal,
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
                1.0 - (c.embedding <=> CAST(:qvec AS vector)) AS dense_score
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            JOIN sources s ON s.id = d.source_id
            WHERE {' AND '.join(where_clauses)}
            ORDER BY c.embedding <=> CAST(:qvec AS vector)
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
                dense_score=float(row["dense_score"] or 0.0),
            )
            for row in rows
        ]

    # Portable SQLite / ORM fallback for unit tests and local dev without Postgres
    stmt = (
        select(Chunk, Document, Source)
        .join(Document, Chunk.document_id == Document.id)
        .join(Source, Document.source_id == Source.id)
        .where(Chunk.chunk_strategy == active_filters.chunk_strategy)
    )
    scored: list[RetrievedChunk] = []
    for chunk, doc, source in session.execute(stmt).all():
        if not _matches_filters(chunk, doc, active_filters):
            continue
        emb = chunk.embedding
        if isinstance(emb, str):
            emb = json.loads(emb)
        if emb is None:
            continue
        emb_list = [float(v) for v in emb]
        score = _cosine_similarity(query_vec, emb_list)
        scored.append(_row_to_retrieved(chunk, doc, source, dense_score=score))

    scored.sort(key=lambda r: r.dense_score, reverse=True)
    return scored[:top_k]
