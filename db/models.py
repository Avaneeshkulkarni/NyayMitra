"""SQLAlchemy ORM models mirroring db/migrations/001_initial_schema.sql."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for all NyayaMitra ORM models."""


class Source(Base):
    """Registered open/official legal and scheme data source."""

    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    license_terms: Mapped[str] = mapped_column(Text, nullable=False)
    last_fetched: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    documents: Mapped[list[Document]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "category IN ('statute', 'judgment', 'scheme', 'dataset', 'state_gr')",
            name="ck_sources_category",
        ),
    )


class Document(Base):
    """Ingested source document tracked by SHA-256 content_hash."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[str] = mapped_column(
        Text, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    doc_type: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    jurisdiction: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text, nullable=False, default="en")
    source_url: Mapped[str | None] = mapped_column(Text)
    raw_file_path: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    last_fetched: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    source: Mapped[Source] = relationship(back_populates="documents")
    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_documents_source_external"),
        CheckConstraint(
            "doc_type IN ('statute', 'judgment', 'scheme', 'gr', 'dataset')",
            name="ck_documents_doc_type",
        ),
    )


class Chunk(Base):
    """Structure-aware or fixed-size text chunk with vector embedding."""

    __tablename__ = "chunks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_strategy: Mapped[str] = mapped_column(
        Text, nullable=False, default="structure_aware"
    )
    doc_type: Mapped[str] = mapped_column(Text, nullable=False)
    section_ref: Mapped[str | None] = mapped_column(Text)
    citation_label: Mapped[str] = mapped_column(Text, nullable=False)
    heading: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False, default="en")
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1024))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    document: Mapped[Document] = relationship(back_populates="chunks")

    __table_args__ = (
        UniqueConstraint(
            "document_id", "chunk_strategy", "chunk_index", name="uq_chunks_doc_strategy_idx"
        ),
        CheckConstraint(
            "chunk_strategy IN ('structure_aware', 'fixed_size')",
            name="ck_chunks_strategy",
        ),
        CheckConstraint(
            "doc_type IN ('statute', 'judgment', 'scheme', 'gr', 'dataset')",
            name="ck_chunks_doc_type",
        ),
    )


class Scheme(Base):
    """Government welfare scheme with structured eligibility rules."""

    __tablename__ = "schemes"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    ministry: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text, nullable=False, default="Central")
    category: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text, nullable=False, default="en")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    eligibility_rules: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    benefits: Mapped[list[Any]] = mapped_column(JSON, default=list)
    documents_required: Mapped[list[Any]] = mapped_column(JSON, default=list)
    application_steps: Mapped[list[Any]] = mapped_column(JSON, default=list)
    official_url: Mapped[str | None] = mapped_column(Text)
    last_fetched: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class CaseCitation(Base):
    """Directed citation edge between court judgments."""

    __tablename__ = "case_citations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_case_id: Mapped[str] = mapped_column(Text, nullable=False)
    target_citation: Mapped[str] = mapped_column(Text, nullable=False)
    target_case_id: Mapped[str | None] = mapped_column(Text)
    relation: Mapped[str] = mapped_column(Text, nullable=False, default="cites")
    context_snippet: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "source_case_id",
            "target_citation",
            "relation",
            name="uq_case_citations_edge",
        ),
        CheckConstraint(
            "relation IN ('cites', 'follows', 'distinguishes', 'overruled', 'affirms')",
            name="ck_case_citations_relation",
        ),
    )


class User(Base):
    """Registered Lawyer or Admin user with Bar Council verification status and profile."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False, default="lawyer")
    bar_council_id: Mapped[str | None] = mapped_column(Text)
    state_bar_council: Mapped[str | None] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    sanad_filename: Mapped[str | None] = mapped_column(Text)
    sanad_path: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    designation: Mapped[str | None] = mapped_column(Text)
    years_experience: Mapped[int | None] = mapped_column(Integer)
    specialization: Mapped[str | None] = mapped_column(Text)
    office_address: Mapped[str | None] = mapped_column(Text)
    bio: Mapped[str | None] = mapped_column(Text)
    avatar_filename: Mapped[str | None] = mapped_column(Text)
    avatar_path: Mapped[str | None] = mapped_column(Text)
    preferences_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    matters: Mapped[list[Matter]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    contacts: Mapped[list[Contact]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    conversations: Mapped[list[ChatConversation]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    compliance_reports: Mapped[list[ComplianceReport]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    analyzed_documents: Mapped[list[AnalyzedDocument]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class Matter(Base):
    """Legal case / matter managed in the Lawyer Workflow Hub."""

    __tablename__ = "matters"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    case_number: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text, nullable=False, default="Civil")
    case_type: Mapped[str] = mapped_column(Text, nullable=False, default="Litigation")
    court_name: Mapped[str] = mapped_column(Text, nullable=False, default="")
    filing_date: Mapped[str | None] = mapped_column(Text)
    next_hearing_date: Mapped[str | None] = mapped_column(Text)
    source_channel: Mapped[str] = mapped_column(Text, nullable=False, default="manual")
    confidentiality: Mapped[str] = mapped_column(Text, nullable=False, default="confidential")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active")
    priority: Mapped[str] = mapped_column(Text, nullable=False, default="medium")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    own_party: Mapped[str] = mapped_column(Text, nullable=False, default="")
    client_email: Mapped[str] = mapped_column(Text, nullable=False, default="")
    client_phone: Mapped[str] = mapped_column(Text, nullable=False, default="")
    opposition_party: Mapped[str] = mapped_column(Text, nullable=False, default="")
    strategy_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    important_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    compliance_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    owner: Mapped[User] = relationship(back_populates="matters")
    documents: Mapped[list[MatterDocument]] = relationship(
        back_populates="matter", cascade="all, delete-orphan"
    )
    events: Mapped[list[MatterEvent]] = relationship(
        back_populates="matter", cascade="all, delete-orphan"
    )
    tasks: Mapped[list[MatterTask]] = relationship(
        back_populates="matter", cascade="all, delete-orphan"
    )
    timeline: Mapped[list[MatterTimeline]] = relationship(
        back_populates="matter", cascade="all, delete-orphan"
    )


class MatterDocument(Base):
    """Document attached to a legal matter with risk/redline analysis."""

    __tablename__ = "matter_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    matter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("matters.id", ondelete="CASCADE"), nullable=False
    )
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(Text, nullable=False, default="text/plain")
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    analysis_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    matter: Mapped[Matter] = relationship(back_populates="documents")


class MatterEvent(Base):
    """Court hearing, filing deadline, client meeting, or standalone consultation."""

    __tablename__ = "matter_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    matter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("matters.id", ondelete="CASCADE"), nullable=True
    )
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False, default="hearing")
    event_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    court_or_location: Mapped[str] = mapped_column(Text, nullable=False, default="")
    meeting_link: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reminder_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    reminder_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auto_drafted_email: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    matter: Mapped[Matter | None] = relationship(back_populates="events")


class MatterTask(Base):
    """Action item or note attached to a legal matter."""

    __tablename__ = "matter_tasks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    matter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("matters.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    due_date: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    matter: Mapped[Matter] = relationship(back_populates="tasks")


class MatterTimeline(Base):
    """Historical progression log for a legal matter."""

    __tablename__ = "matter_timeline"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    matter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("matters.id", ondelete="CASCADE"), nullable=False
    )
    event_title: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    matter: Mapped[Matter] = relationship(back_populates="timeline")


class Contact(Base):
    """Professional legal contact (Client, Opposing Counsel, Advocate, Court Official)."""

    __tablename__ = "contacts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, nullable=False, default="")
    phone: Mapped[str] = mapped_column(Text, nullable=False, default="")
    address: Mapped[str] = mapped_column(Text, nullable=False, default="")
    organization: Mapped[str] = mapped_column(Text, nullable=False, default="")
    contact_type: Mapped[str] = mapped_column(Text, nullable=False, default="Client")
    associated_matter_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    owner: Mapped[User] = relationship(back_populates="contacts")


class ChatConversation(Base):
    """Persisted AI Legal Assistant conversation thread owned by a lawyer."""

    __tablename__ = "chat_conversations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False, default="New Legal Consultation")
    doc_type_filter: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text, nullable=False, default="auto")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    owner: Mapped[User] = relationship(back_populates="conversations")
    messages: Mapped[list[ChatMessage]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class ChatMessage(Base):
    """Single message within a persisted AI Legal Assistant conversation."""

    __tablename__ = "chat_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    conversation: Mapped[ChatConversation] = relationship(back_populates="messages")


class ComplianceReport(Base):
    """Saved AI-powered compliance assessment report owned by a lawyer."""

    __tablename__ = "compliance_reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    matter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("matters.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False, default="General Corporate")
    frameworks_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    business_context: Mapped[str] = mapped_column(Text, nullable=False, default="")
    document_filename: Mapped[str | None] = mapped_column(Text)
    document_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    overall_status: Mapped[str] = mapped_column(Text, nullable=False, default="Requires Further Review")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    findings_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    owner: Mapped[User] = relationship(back_populates="compliance_reports")


class AnalyzedDocument(Base):
    """Saved document analysis with structured layout blocks and 5-color highlight spans."""

    __tablename__ = "analyzed_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    matter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("matters.id", ondelete="SET NULL"), nullable=True
    )
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    file_format: Mapped[str] = mapped_column(Text, nullable=False, default="txt")
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    structured_blocks_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    highlights_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    analysis_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    owner: Mapped[User] = relationship(back_populates="analyzed_documents")


class SupportTicket(Base):
    """Support inquiry submitted from Account Settings / FAQs."""

    __tablename__ = "support_tickets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
