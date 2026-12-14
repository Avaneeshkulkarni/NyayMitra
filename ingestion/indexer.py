"""Incremental SHA-256 document, chunk, and scheme indexer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from config.settings import load_sources_registry
from db.models import Chunk, Document, Scheme, Source
from ingestion.base import compute_sha256
from ingestion.chunkers.models import TextChunk
from ingestion.embedder import BaseEmbedder, get_embedder


@dataclass(slots=True)
class IndexResult:
    """Outcome of indexing a single document."""

    external_id: str
    status: str  # "inserted" | "updated" | "skipped"
    chunks_written: int
    content_hash: str


class IncrementalIndexer:
    """Idempotent, content-hash-driven indexer for statutes, schemes, and judgments."""

    def __init__(self, embedder: BaseEmbedder | None = None) -> None:
        self.embedder = embedder or get_embedder()

    def sync_sources(self, session: Session) -> int:
        """Upsert all sources from sources.yaml into the sources table."""
        registry = load_sources_registry()
        count = 0
        for entry in registry.sources:
            existing = session.get(Source, entry.id)
            parsed_last_fetched = (
                datetime.fromisoformat(entry.last_fetched) if entry.last_fetched else None
            )
            if existing is None:
                session.add(
                    Source(
                        id=entry.id,
                        name=entry.name,
                        category=entry.category,
                        base_url=entry.base_url,
                        license_terms=entry.license_terms.strip(),
                        last_fetched=parsed_last_fetched,
                    )
                )
            else:
                existing.name = entry.name
                existing.category = entry.category
                existing.base_url = entry.base_url
                existing.license_terms = entry.license_terms.strip()
                if parsed_last_fetched is not None:
                    existing.last_fetched = parsed_last_fetched
            count += 1
        session.flush()
        return count

    def index_document(
        self,
        session: Session,
        *,
        source_id: str,
        external_id: str,
        doc_type: str,
        title: str,
        canonical_text: str,
        chunks: list[TextChunk],
        jurisdiction: str | None = "Central",
        language: str = "en",
        source_url: str | None = None,
        raw_file_path: str | None = None,
        metadata: dict[str, Any] | None = None,
        chunk_strategy: str = "structure_aware",
        force: bool = False,
    ) -> tuple[IndexResult, Document]:
        """Index a document only if new or content_hash changed (unless force=True)."""
        content_hash = compute_sha256(canonical_text)
        existing = session.execute(
            select(Document).where(
                Document.source_id == source_id,
                Document.external_id == external_id,
            )
        ).scalar_one_or_none()

        now = datetime.now(UTC)

        if existing is not None and existing.content_hash == content_hash and not force:
            existing_strategy_chunks = session.execute(
                select(Chunk.id).where(
                    Chunk.document_id == existing.id,
                    Chunk.chunk_strategy == chunk_strategy,
                )
            ).first()
            if existing_strategy_chunks is not None:
                return (
                    IndexResult(
                        external_id=external_id,
                        status="skipped",
                        chunks_written=0,
                        content_hash=content_hash,
                    ),
                    existing,
                )

        if existing is None:
            doc = Document(
                source_id=source_id,
                external_id=external_id,
                doc_type=doc_type,
                title=title,
                jurisdiction=jurisdiction,
                language=language,
                source_url=source_url,
                raw_file_path=raw_file_path,
                content_hash=content_hash,
                metadata_=dict(metadata or {}),
                last_fetched=now,
            )
            session.add(doc)
            session.flush()
            status = "inserted"
        else:
            doc = existing
            changed_content = doc.content_hash != content_hash or force
            doc.title = title
            doc.jurisdiction = jurisdiction
            doc.language = language
            doc.source_url = source_url
            doc.raw_file_path = raw_file_path
            doc.content_hash = content_hash
            doc.metadata_ = dict(metadata or {})
            doc.last_fetched = now
            if changed_content:
                # Invalidate all old chunks when underlying document changes
                session.execute(delete(Chunk).where(Chunk.document_id == doc.id))
            else:
                session.execute(
                    delete(Chunk).where(
                        Chunk.document_id == doc.id,
                        Chunk.chunk_strategy == chunk_strategy,
                    )
                )
            session.flush()
            status = "updated"

        embeddings = self.embedder.embed_texts([c.content for c in chunks]) if chunks else []
        for idx, (chunk, emb) in enumerate(zip(chunks, embeddings, strict=True)):
            session.add(
                Chunk(
                    document_id=doc.id,
                    chunk_index=idx,
                    chunk_strategy=chunk.chunk_strategy,
                    doc_type=chunk.doc_type,
                    section_ref=chunk.section_ref,
                    citation_label=chunk.citation_label,
                    heading=chunk.heading,
                    content=chunk.content,
                    language=chunk.language,
                    metadata_=chunk.metadata,
                    embedding=emb,
                )
            )
        session.flush()
        return (
            IndexResult(
                external_id=external_id,
                status=status,
                chunks_written=len(chunks),
                content_hash=content_hash,
            ),
            doc,
        )

    def upsert_scheme(
        self,
        session: Session,
        *,
        scheme_payload: dict[str, Any],
        document_id: Any,
    ) -> Scheme:
        """Create or update structured Scheme row for deterministic eligibility lookup."""
        scheme_id = str(scheme_payload["id"])
        existing = session.get(Scheme, scheme_id)
        now = datetime.now(UTC)
        if existing is None:
            scheme = Scheme(
                id=scheme_id,
                document_id=document_id,
                name=str(scheme_payload["name"]),
                ministry=scheme_payload.get("ministry"),
                state=str(scheme_payload.get("state") or "Central"),
                category=scheme_payload.get("category"),
                language=str(scheme_payload.get("language") or "en"),
                summary=str(scheme_payload.get("summary") or ""),
                eligibility_rules=dict(scheme_payload.get("eligibility_rules") or {}),
                benefits=list(scheme_payload.get("benefits") or []),
                documents_required=list(scheme_payload.get("documents_required") or []),
                application_steps=list(scheme_payload.get("application_steps") or []),
                official_url=scheme_payload.get("official_url"),
                last_fetched=now,
            )
            session.add(scheme)
        else:
            scheme = existing
            scheme.document_id = document_id
            scheme.name = str(scheme_payload["name"])
            scheme.ministry = scheme_payload.get("ministry")
            scheme.state = str(scheme_payload.get("state") or "Central")
            scheme.category = scheme_payload.get("category")
            scheme.language = str(scheme_payload.get("language") or "en")
            scheme.summary = str(scheme_payload.get("summary") or "")
            scheme.eligibility_rules = dict(scheme_payload.get("eligibility_rules") or {})
            scheme.benefits = list(scheme_payload.get("benefits") or [])
            scheme.documents_required = list(scheme_payload.get("documents_required") or [])
            scheme.application_steps = list(scheme_payload.get("application_steps") or [])
            scheme.official_url = scheme_payload.get("official_url")
            scheme.last_fetched = now
        session.flush()
        return scheme
