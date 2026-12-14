"""Lawyer Workflow Hub routes: dashboard metrics, cases/matters CRUD, intake, docs, calendar, tasks."""

from __future__ import annotations

import tempfile
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from api.auth import require_verified_practitioner
from db.models import (
    AnalyzedDocument,
    Contact,
    Matter,
    MatterDocument,
    MatterEvent,
    MatterTask,
    MatterTimeline,
    User,
)
from ingestion.parsers.pdf_parser import parse_pdf
from mcp_server.context import open_db_session
from mcp_server.tools.workflow import (
    draft_deadline_reminder_email,
    ingest_communication_intake,
)
from rag.analysis.clauses import analyze_contract_text
from rag.analysis.compliance import check_multi_sector_compliance
from rag.analysis.redliner import build_redline_report

router = APIRouter(prefix="/matters", tags=["matters"])


class CreateMatterRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    case_number: str | None = None
    category: str = "Civil"
    case_type: str = "Litigation"
    court_name: str = ""
    filing_date: str | None = None
    next_hearing_date: str | None = None
    confidentiality: Literal["standard", "confidential", "privileged"] = "confidential"
    status: Literal["intake", "active", "pending_review", "completed", "closed"] = "active"
    priority: Literal["low", "medium", "high"] = "medium"
    summary: str = ""
    own_party: str = ""
    client_email: str = ""
    client_phone: str = ""
    opposition_party: str = ""
    strategy_notes: str = ""
    important_notes: str = ""


class UpdateMatterRequest(BaseModel):
    title: str | None = None
    case_number: str | None = None
    category: str | None = None
    case_type: str | None = None
    court_name: str | None = None
    filing_date: str | None = None
    next_hearing_date: str | None = None
    status: Literal["intake", "active", "pending_review", "completed", "closed"] | None = None
    priority: Literal["low", "medium", "high"] | None = None
    confidentiality: Literal["standard", "confidential", "privileged"] | None = None
    summary: str | None = None
    own_party: str | None = None
    client_email: str | None = None
    client_phone: str | None = None
    opposition_party: str | None = None
    strategy_notes: str | None = None
    important_notes: str | None = None


class CommunicationIntakeRequest(BaseModel):
    channel: Literal["whatsapp", "email"] = "whatsapp"
    sender: str = Field(..., min_length=1, max_length=160)
    subject: str = ""
    message_body: str = Field(..., min_length=5, max_length=20_000)


class CreateEventRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    event_type: Literal["hearing", "deadline", "client_meeting", "consultation", "filing", "other"] = "hearing"
    event_date: str  # ISO datetime or YYYY-MM-DD
    end_date: str | None = None
    court_or_location: str = ""
    meeting_link: str = ""
    description: str = ""
    reminder_minutes: int = Field(default=60, ge=0, le=10080)


class CreateTaskRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    notes: str = ""
    due_date: str | None = None


class UpdateTaskRequest(BaseModel):
    is_completed: bool | None = None
    notes: str | None = None
    title: str | None = None
    due_date: str | None = None


class CreateTimelineRequest(BaseModel):
    event_title: str = Field(..., min_length=2, max_length=200)
    detail: str = ""


class MatterComplianceRequest(BaseModel):
    frameworks: list[str] = Field(
        default_factory=lambda: ["DPDP Act", "IT Act", "Consumer Protection Act", "Labour Laws"]
    )
    text_override: str | None = None


def _get_owned_matter(session: Session, matter_id: str, user: User) -> Matter:
    try:
        mid = uuid.UUID(matter_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid matter ID") from exc
    matter = session.get(Matter, mid)
    if matter is None:
        raise HTTPException(status_code=404, detail="Matter not found")
    if user.role != "admin" and matter.owner_user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied to this matter")
    return matter


def _parse_event_dt(raw: str) -> datetime:
    cleaned = raw.strip()
    if len(cleaned) == 10:
        dt = datetime.fromisoformat(f"{cleaned}T09:00:00")
    else:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


def _extract_uploaded_text(filename: str, raw_bytes: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(raw_bytes)
            tmp_path = Path(tmp.name)
        try:
            parsed = parse_pdf(tmp_path)
            return parsed.text
        except Exception:
            return raw_bytes.decode("utf-8", errors="ignore")
        finally:
            tmp_path.unlink(missing_ok=True)
    if lower.endswith(".docx"):
        import io

        from docx import Document as DocxDocument

        doc = DocxDocument(io.BytesIO(raw_bytes))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    return raw_bytes.decode("utf-8", errors="ignore")


def _matter_summary_dict(m: Matter) -> dict[str, Any]:
    return {
        "id": str(m.id),
        "title": m.title,
        "case_number": m.case_number,
        "category": m.category,
        "case_type": m.case_type,
        "court_name": m.court_name,
        "filing_date": m.filing_date,
        "next_hearing_date": m.next_hearing_date,
        "source_channel": m.source_channel,
        "confidentiality": m.confidentiality,
        "status": m.status,
        "priority": m.priority,
        "summary": m.summary,
        "own_party": m.own_party,
        "client_email": m.client_email,
        "client_phone": m.client_phone,
        "opposition_party": m.opposition_party,
        "strategy_notes": m.strategy_notes,
        "important_notes": m.important_notes,
        "compliance_summary": m.compliance_summary,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "updated_at": m.updated_at.isoformat() if m.updated_at else None,
    }


def _generate_case_number() -> str:
    year = datetime.now(UTC).year
    suffix = uuid.uuid4().hex[:4].upper()
    return f"NYM-{year}-{suffix}"


@router.get("/dashboard")
def get_dashboard(user: User = Depends(require_verified_practitioner)) -> dict[str, Any]:
    """Return Lawyer Dashboard metrics, charts, upcoming hearings, activities, notifications, and documents."""
    with open_db_session() as session:
        stmt = select(Matter).order_by(Matter.updated_at.desc())
        if user.role != "admin":
            stmt = stmt.where(Matter.owner_user_id == user.id)
        matters = list(session.execute(stmt).scalars().all())
        matter_ids = [m.id for m in matters]
        matter_title_map = {m.id: m.title for m in matters}

        events_stmt = select(MatterEvent).order_by(MatterEvent.event_date.asc())
        if user.role != "admin":
            if matter_ids:
                events_stmt = events_stmt.where(
                    or_(
                        MatterEvent.owner_user_id == user.id,
                        MatterEvent.matter_id.in_(matter_ids),
                    )
                )
            else:
                events_stmt = events_stmt.where(MatterEvent.owner_user_id == user.id)
        events = list(session.execute(events_stmt).scalars().all())

        docs: list[MatterDocument] = []
        activities: list[MatterTimeline] = []
        if matter_ids:
            docs = list(
                session.execute(
                    select(MatterDocument)
                    .where(MatterDocument.matter_id.in_(matter_ids))
                    .order_by(MatterDocument.created_at.desc())
                    .limit(8)
                )
                .scalars()
                .all()
            )
            activities = list(
                session.execute(
                    select(MatterTimeline)
                    .where(MatterTimeline.matter_id.in_(matter_ids))
                    .order_by(MatterTimeline.created_at.desc())
                    .limit(10)
                )
                .scalars()
                .all()
            )

        analyzed_stmt = select(AnalyzedDocument).order_by(AnalyzedDocument.created_at.desc()).limit(6)
        if user.role != "admin":
            analyzed_stmt = analyzed_stmt.where(AnalyzedDocument.owner_user_id == user.id)
        analyzed_docs = list(session.execute(analyzed_stmt).scalars().all())

        contacts_stmt = select(Contact)
        if user.role != "admin":
            contacts_stmt = contacts_stmt.where(Contact.owner_user_id == user.id)
        contacts_count = len(list(session.execute(contacts_stmt).scalars().all()))

        now = datetime.now(UTC)
        soon = now + timedelta(days=7)
        upcoming_events_list: list[dict[str, Any]] = []
        notifications: list[dict[str, Any]] = []
        upcoming_count = 0

        for e in events:
            ev_dt = e.event_date.replace(tzinfo=UTC) if e.event_date.tzinfo is None else e.event_date
            hours_left = round((ev_dt - now).total_seconds() / 3600.0, 1)
            if ev_dt >= now - timedelta(hours=2):
                if ev_dt <= soon:
                    upcoming_count += 1
                upcoming_events_list.append(
                    {
                        "id": str(e.id),
                        "matter_id": str(e.matter_id) if e.matter_id else None,
                        "matter_title": matter_title_map.get(e.matter_id, "General Schedule") if e.matter_id else "General Schedule",
                        "title": e.title,
                        "event_type": e.event_type,
                        "event_date": ev_dt.isoformat(),
                        "court_or_location": e.court_or_location,
                        "is_urgent": 0 <= hours_left <= 72,
                        "hours_remaining": hours_left,
                    }
                )
                if 0 <= hours_left <= 72:
                    notifications.append(
                        {
                            "id": f"ev-{e.id}",
                            "severity": "high" if hours_left <= 24 else "medium",
                            "title": f"Upcoming {e.event_type.replace('_', ' ').title()}: {e.title}",
                            "detail": f"In {hours_left}h ({ev_dt.strftime('%d %b %Y, %H:%M UTC')})"
                            + (f" at {e.court_or_location}" if e.court_or_location else ""),
                            "matter_id": str(e.matter_id) if e.matter_id else None,
                        }
                    )

        for m in matters:
            if m.priority == "high" and m.status not in {"completed", "closed"}:
                notifications.append(
                    {
                        "id": f"mat-{m.id}",
                        "severity": "medium",
                        "title": f"High-priority case: {m.title}",
                        "detail": f"Status: {m.status.replace('_', ' ')} | Case #: {m.case_number or 'Unassigned'}",
                        "matter_id": str(m.id),
                    }
                )

        # Charts data
        status_counts = Counter(m.status for m in matters)
        category_counts = Counter(m.category or "Civil" for m in matters)

        # Monthly activity for last 6 months
        month_buckets: list[dict[str, Any]] = []
        for offset in range(5, -1, -1):
            ref = now - timedelta(days=offset * 30)
            label = ref.strftime("%b %Y")
            ym = ref.strftime("%Y-%m")
            c_count = len([m for m in matters if m.created_at and m.created_at.strftime("%Y-%m") == ym])
            e_count = len([e for e in events if e.event_date and e.event_date.strftime("%Y-%m") == ym])
            month_buckets.append({"month": label, "cases": c_count, "events": e_count})

        merged_recent_docs = [
            {
                "id": str(d.id),
                "matter_id": str(d.matter_id),
                "filename": d.filename,
                "overall_risk": d.analysis_json.get("overall_risk", "unknown"),
                "source": "matter",
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in docs
        ] + [
            {
                "id": str(ad.id),
                "matter_id": str(ad.matter_id) if ad.matter_id else None,
                "filename": ad.filename,
                "overall_risk": ad.analysis_json.get("overall_risk", "analyzed"),
                "source": "analyzer",
                "created_at": ad.created_at.isoformat() if ad.created_at else None,
            }
            for ad in analyzed_docs
        ]
        merged_recent_docs.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)

        total_cases = len(matters)
        active_cases = sum(1 for m in matters if m.status == "active")
        pending_cases = sum(1 for m in matters if m.status in {"intake", "pending_review"})
        completed_cases = sum(1 for m in matters if m.status in {"completed", "closed"})

        return {
            "lawyer": {
                "id": str(user.id),
                "full_name": user.full_name,
                "email": user.email,
                "role": user.role,
                "designation": user.designation or "Advocate",
                "bar_council_id": user.bar_council_id,
                "state_bar_council": user.state_bar_council,
                "specialization": user.specialization or "",
                "avatar_url": f"/auth/avatar/{user.id}" if user.avatar_path else None,
                "verified_badge": user.verification_status == "approved",
            },
            "metrics": {
                "total_cases": total_cases,
                "active_cases": active_cases,
                "pending_cases": pending_cases,
                "completed_cases": completed_cases,
                "active_matters": sum(1 for m in matters if m.status in {"active", "intake"}),
                "pending_reviews": pending_cases,
                "upcoming_deadlines": upcoming_count,
                "high_priority_actions": sum(
                    1 for m in matters if m.priority == "high" and m.status not in {"completed", "closed"}
                ),
                "total_contacts": contacts_count,
                "total_documents": len(docs) + len(analyzed_docs),
            },
            "charts": {
                "status_distribution": [
                    {"label": "Active", "value": active_cases, "key": "active"},
                    {"label": "Pending", "value": pending_cases, "key": "pending"},
                    {"label": "Completed", "value": completed_cases, "key": "completed"},
                ],
                "category_distribution": [
                    {"label": k, "value": v} for k, v in category_counts.most_common(6)
                ],
                "monthly_activity": month_buckets,
                "raw_status_counts": dict(status_counts),
            },
            "upcoming_events": upcoming_events_list[:8],
            "recent_activities": [
                {
                    "id": str(tl.id),
                    "matter_id": str(tl.matter_id),
                    "matter_title": matter_title_map.get(tl.matter_id, "Case"),
                    "event_title": tl.event_title,
                    "detail": tl.detail,
                    "created_at": tl.created_at.isoformat() if tl.created_at else None,
                }
                for tl in activities
            ],
            "recent_documents": merged_recent_docs[:8],
            "notifications": notifications[:8],
            "matters": [_matter_summary_dict(m) for m in matters],
        }


@router.get("")
def list_matters(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    sort_by: Literal["updated_at", "created_at", "next_hearing_date", "title", "priority"] = "updated_at",
    sort_dir: Literal["asc", "desc"] = "desc",
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """List cases owned by the authenticated lawyer with search, filter, and sort."""
    with open_db_session() as session:
        stmt = select(Matter)
        if user.role != "admin":
            stmt = stmt.where(Matter.owner_user_id == user.id)
        matters = list(session.execute(stmt).scalars().all())

        if q:
            ql = q.strip().lower()
            matters = [
                m
                for m in matters
                if ql in m.title.lower()
                or ql in (m.case_number or "").lower()
                or ql in m.own_party.lower()
                or ql in m.opposition_party.lower()
                or ql in m.court_name.lower()
                or ql in m.summary.lower()
            ]
        if status and status != "all":
            matters = [m for m in matters if m.status == status]
        if category and category != "all":
            matters = [m for m in matters if (m.category or "").lower() == category.lower()]
        if priority and priority != "all":
            matters = [m for m in matters if m.priority == priority]
        if date_from:
            matters = [
                m
                for m in matters
                if (m.filing_date or (m.created_at.date().isoformat() if m.created_at else "")) >= date_from
            ]
        if date_to:
            matters = [
                m
                for m in matters
                if (m.filing_date or (m.created_at.date().isoformat() if m.created_at else "")) <= date_to
            ]

        priority_rank = {"high": 3, "medium": 2, "low": 1}
        reverse = sort_dir == "desc"

        def _sort_key(m: Matter) -> Any:
            if sort_by == "title":
                return m.title.lower()
            if sort_by == "priority":
                return priority_rank.get(m.priority, 0)
            if sort_by == "next_hearing_date":
                return m.next_hearing_date or "9999-12-31"
            if sort_by == "created_at":
                return m.created_at.isoformat() if m.created_at else ""
            return m.updated_at.isoformat() if m.updated_at else ""

        matters.sort(key=_sort_key, reverse=reverse)
        return {"matters": [_matter_summary_dict(m) for m in matters]}


@router.post("")
def create_matter(
    req: CreateMatterRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Create a new legal case/matter."""
    with open_db_session() as session:
        matter = Matter(
            owner_user_id=user.id,
            title=req.title.strip(),
            case_number=(req.case_number or "").strip() or _generate_case_number(),
            category=req.category.strip() or "Civil",
            case_type=req.case_type.strip() or "Litigation",
            court_name=req.court_name.strip(),
            filing_date=req.filing_date or datetime.now(UTC).date().isoformat(),
            next_hearing_date=req.next_hearing_date,
            source_channel="manual",
            confidentiality=req.confidentiality,
            status=req.status,
            priority=req.priority,
            summary=req.summary.strip(),
            own_party=req.own_party.strip(),
            client_email=req.client_email.strip(),
            client_phone=req.client_phone.strip(),
            opposition_party=req.opposition_party.strip(),
            strategy_notes=req.strategy_notes.strip(),
            important_notes=req.important_notes.strip(),
        )
        session.add(matter)
        session.flush()
        session.add(
            MatterTimeline(
                matter_id=matter.id,
                event_title="Case Created",
                detail=f"Case {matter.case_number} opened by {user.full_name}",
            )
        )
        session.flush()
        return {"matter": _matter_summary_dict(matter)}


@router.post("/intake")
def intake_from_communication(
    req: CommunicationIntakeRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Extract and ingest a matter automatically from WhatsApp or Email text (MCP intake)."""
    extracted = ingest_communication_intake(
        channel=req.channel,
        sender=req.sender,
        subject=req.subject,
        message_body=req.message_body,
    )
    with open_db_session() as session:
        matter = Matter(
            owner_user_id=user.id,
            title=extracted["suggested_title"],
            case_number=_generate_case_number(),
            source_channel=extracted["source_channel"],
            confidentiality="confidential",
            status="intake",
            priority=extracted["priority"],
            summary=extracted["summary"],
            own_party=extracted["own_party"],
            opposition_party=extracted["opposition_party"],
            filing_date=datetime.now(UTC).date().isoformat(),
        )
        session.add(matter)
        session.flush()
        session.add(
            MatterTimeline(
                matter_id=matter.id,
                event_title=f"Automated Intake ({extracted['source_channel'].title()})",
                detail=f"Extracted intent='{extracted['intent']}', priority='{extracted['priority']}'",
            )
        )
        session.flush()
        return {"matter": _matter_summary_dict(matter), "intake_extraction": extracted}


@router.get("/calendar/all")
def list_calendar_events(user: User = Depends(require_verified_practitioner)) -> dict[str, Any]:
    """Return centralized court calendar across all of the lawyer's cases and standalone events."""
    with open_db_session() as session:
        stmt = (
            select(MatterEvent, Matter)
            .outerjoin(Matter, MatterEvent.matter_id == Matter.id)
            .order_by(MatterEvent.event_date.asc())
        )
        if user.role != "admin":
            stmt = stmt.where(
                or_(
                    MatterEvent.owner_user_id == user.id,
                    Matter.owner_user_id == user.id,
                )
            )
        rows = list(session.execute(stmt).all())
        now = datetime.now(UTC)

        items: list[dict[str, Any]] = []
        for ev, m in rows:
            ev_dt = ev.event_date.replace(tzinfo=UTC) if ev.event_date.tzinfo is None else ev.event_date
            hours_left = round((ev_dt - now).total_seconds() / 3600.0, 1)
            items.append(
                {
                    "id": str(ev.id),
                    "matter_id": str(m.id) if m else None,
                    "matter_title": m.title if m else "General Schedule",
                    "title": ev.title,
                    "event_type": ev.event_type,
                    "event_date": ev_dt.isoformat(),
                    "end_date": ev.end_date.isoformat() if ev.end_date else None,
                    "court_or_location": ev.court_or_location,
                    "meeting_link": ev.meeting_link,
                    "description": ev.description,
                    "reminder_minutes": ev.reminder_minutes,
                    "is_urgent_deadline": 0 <= hours_left <= 72,
                    "hours_remaining": hours_left,
                    "auto_drafted_email": ev.auto_drafted_email,
                }
            )
        return {"events": items}


@router.get("/{matter_id}")
def get_matter_detail(
    matter_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Return full Single Case View Hub data (overview, docs, events, timeline, tasks, parties)."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        docs = list(
            session.execute(
                select(MatterDocument)
                .where(MatterDocument.matter_id == m.id)
                .order_by(MatterDocument.created_at.desc())
            )
            .scalars()
            .all()
        )
        events = list(
            session.execute(
                select(MatterEvent)
                .where(MatterEvent.matter_id == m.id)
                .order_by(MatterEvent.event_date.asc())
            )
            .scalars()
            .all()
        )
        tasks = list(
            session.execute(
                select(MatterTask)
                .where(MatterTask.matter_id == m.id)
                .order_by(MatterTask.created_at.asc())
            )
            .scalars()
            .all()
        )
        timeline = list(
            session.execute(
                select(MatterTimeline)
                .where(MatterTimeline.matter_id == m.id)
                .order_by(MatterTimeline.created_at.desc())
            )
            .scalars()
            .all()
        )
        return {
            "matter": _matter_summary_dict(m),
            "documents": [
                {
                    "id": str(d.id),
                    "filename": d.filename,
                    "content_type": d.content_type,
                    "extracted_text": d.extracted_text,
                    "analysis": d.analysis_json,
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                }
                for d in docs
            ],
            "events": [
                {
                    "id": str(e.id),
                    "matter_id": str(e.matter_id) if e.matter_id else None,
                    "title": e.title,
                    "event_type": e.event_type,
                    "event_date": e.event_date.isoformat(),
                    "end_date": e.end_date.isoformat() if e.end_date else None,
                    "court_or_location": e.court_or_location,
                    "meeting_link": e.meeting_link,
                    "description": e.description,
                    "reminder_minutes": e.reminder_minutes,
                    "auto_drafted_email": e.auto_drafted_email,
                }
                for e in events
            ],
            "tasks": [
                {
                    "id": str(t.id),
                    "title": t.title,
                    "notes": t.notes,
                    "is_completed": t.is_completed,
                    "due_date": t.due_date,
                }
                for t in tasks
            ],
            "timeline": [
                {
                    "id": str(tl.id),
                    "event_title": tl.event_title,
                    "detail": tl.detail,
                    "created_at": tl.created_at.isoformat() if tl.created_at else None,
                }
                for tl in timeline
            ],
        }


@router.patch("/{matter_id}")
def update_matter(
    matter_id: str,
    req: UpdateMatterRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Update case details, parties, court, dates, notes, status, or priority."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        changed_fields: list[str] = []
        for field in (
            "title",
            "case_number",
            "category",
            "case_type",
            "court_name",
            "filing_date",
            "next_hearing_date",
            "status",
            "priority",
            "confidentiality",
            "summary",
            "own_party",
            "client_email",
            "client_phone",
            "opposition_party",
            "strategy_notes",
            "important_notes",
        ):
            val = getattr(req, field)
            if val is not None:
                cleaned = val.strip() if isinstance(val, str) else val
                if getattr(m, field) != cleaned:
                    setattr(m, field, cleaned)
                    changed_fields.append(field.replace("_", " "))

        detail_msg = (
            f"Updated {', '.join(changed_fields[:5])}."
            if changed_fields
            else "Updated case details."
        )
        session.add(
            MatterTimeline(
                matter_id=m.id,
                event_title="Matter Updated",
                detail=detail_msg,
            )
        )
        session.flush()
        return {"matter": _matter_summary_dict(m)}


@router.delete("/{matter_id}")
def delete_matter(
    matter_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, str]:
    """Delete a case owned by the authenticated lawyer."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        session.delete(m)
        session.flush()
        return {"status": "deleted", "id": matter_id}


@router.post("/{matter_id}/timeline")
def add_timeline_entry(
    matter_id: str,
    req: CreateTimelineRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Record a manual case update in the case history."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        entry = MatterTimeline(
            matter_id=m.id,
            event_title=req.event_title.strip(),
            detail=req.detail.strip(),
        )
        session.add(entry)
        session.flush()
        return {
            "entry": {
                "id": str(entry.id),
                "event_title": entry.event_title,
                "detail": entry.detail,
                "created_at": entry.created_at.isoformat() if entry.created_at else None,
            }
        }


@router.post("/{matter_id}/documents")
async def upload_matter_document(
    matter_id: str,
    file: UploadFile | None = File(default=None),
    text_content: str | None = Form(default=None),
    filename: str | None = Form(default=None),
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Attach and analyze a PDF/DOCX/TXT document (or pasted text) on a matter."""
    extracted = (text_content or "").strip()
    doc_name = (filename or "uploaded_document.txt").strip()
    ctype = "text/plain"

    if file is not None and file.filename:
        doc_name = Path(file.filename).name
        ctype = file.content_type or "application/octet-stream"
        raw_bytes = await file.read()
        extracted = _extract_uploaded_text(doc_name, raw_bytes).strip()

    if len(extracted) < 5:
        raise HTTPException(status_code=400, detail="Document text is empty or unreadable")

    contract_analysis = analyze_contract_text(extracted)
    redline = build_redline_report(extracted)
    combined_analysis = {**contract_analysis, "redline": redline}

    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        doc = MatterDocument(
            matter_id=m.id,
            filename=doc_name,
            content_type=ctype,
            extracted_text=extracted,
            analysis_json=combined_analysis,
        )
        session.add(doc)
        session.add(
            MatterTimeline(
                matter_id=m.id,
                event_title=f"Document Uploaded: {doc_name}",
                detail=f"Analyzed {contract_analysis['total_clauses']} clauses (overall_risk={contract_analysis['overall_risk']})",
            )
        )
        session.flush()
        return {
            "document": {
                "id": str(doc.id),
                "filename": doc.filename,
                "analysis": combined_analysis,
            }
        }


@router.delete("/{matter_id}/documents/{doc_id}")
def delete_matter_document(
    matter_id: str,
    doc_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, str]:
    """Delete an attached case document."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        doc = session.get(MatterDocument, uuid.UUID(doc_id))
        if doc is None or doc.matter_id != m.id:
            raise HTTPException(status_code=404, detail="Document not found")
        session.delete(doc)
        session.flush()
        return {"status": "deleted", "id": doc_id}


@router.post("/{matter_id}/events")
def schedule_matter_event(
    matter_id: str,
    req: CreateEventRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Schedule a hearing/deadline; auto-drafts reminder email if within 72 hours."""
    ev_dt = _parse_event_dt(req.event_date)
    end_dt = _parse_event_dt(req.end_date) if req.end_date else None
    now = datetime.now(UTC)
    hours_until = (ev_dt - now).total_seconds() / 3600.0

    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        auto_email = ""
        if hours_until <= 72.0:
            draft = draft_deadline_reminder_email(
                matter_title=m.title,
                event_title=req.title,
                event_date=ev_dt.isoformat(),
                court_or_location=req.court_or_location,
                recipient_name=user.full_name,
            )
            auto_email = f"Subject: {draft['subject']}\n\n{draft['body']}"

        ev = MatterEvent(
            matter_id=m.id,
            owner_user_id=user.id,
            title=req.title.strip(),
            event_type=req.event_type,
            event_date=ev_dt,
            end_date=end_dt,
            court_or_location=req.court_or_location.strip(),
            meeting_link=req.meeting_link.strip(),
            description=req.description.strip(),
            reminder_minutes=req.reminder_minutes,
            reminder_sent=bool(auto_email),
            auto_drafted_email=auto_email,
        )
        session.add(ev)
        if req.event_type == "hearing":
            m.next_hearing_date = ev_dt.date().isoformat()
        session.add(
            MatterTimeline(
                matter_id=m.id,
                event_title=f"Scheduled {req.event_type.replace('_', ' ').title()}: {req.title}",
                detail=f"Date: {ev_dt.date().isoformat()} | Auto-reminder drafted: {bool(auto_email)}",
            )
        )
        session.flush()
        return {
            "event": {
                "id": str(ev.id),
                "matter_id": str(ev.matter_id),
                "title": ev.title,
                "event_type": ev.event_type,
                "event_date": ev.event_date.isoformat(),
                "end_date": ev.end_date.isoformat() if ev.end_date else None,
                "court_or_location": ev.court_or_location,
                "meeting_link": ev.meeting_link,
                "description": ev.description,
                "reminder_minutes": ev.reminder_minutes,
                "auto_drafted_email": ev.auto_drafted_email,
            }
        }


@router.post("/{matter_id}/tasks")
def add_matter_task(
    matter_id: str,
    req: CreateTaskRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Add a task or note to a matter."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        task = MatterTask(
            matter_id=m.id,
            title=req.title.strip(),
            notes=req.notes.strip(),
            due_date=req.due_date,
        )
        session.add(task)
        session.flush()
        return {
            "task": {
                "id": str(task.id),
                "title": task.title,
                "notes": task.notes,
                "is_completed": task.is_completed,
                "due_date": task.due_date,
            }
        }


@router.patch("/{matter_id}/tasks/{task_id}")
def update_matter_task(
    matter_id: str,
    task_id: str,
    req: UpdateTaskRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Toggle completion or update notes/title on a matter task."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        task = session.get(MatterTask, uuid.UUID(task_id))
        if task is None or task.matter_id != m.id:
            raise HTTPException(status_code=404, detail="Task not found")
        if req.is_completed is not None:
            task.is_completed = req.is_completed
        if req.notes is not None:
            task.notes = req.notes
        if req.title is not None:
            task.title = req.title.strip()
        if req.due_date is not None:
            task.due_date = req.due_date
        session.flush()
        return {
            "task": {
                "id": str(task.id),
                "title": task.title,
                "notes": task.notes,
                "is_completed": task.is_completed,
                "due_date": task.due_date,
            }
        }


@router.delete("/{matter_id}/tasks/{task_id}")
def delete_matter_task(
    matter_id: str,
    task_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, str]:
    """Delete a task from a matter."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        task = session.get(MatterTask, uuid.UUID(task_id))
        if task is None or task.matter_id != m.id:
            raise HTTPException(status_code=404, detail="Task not found")
        session.delete(task)
        session.flush()
        return {"status": "deleted", "id": task_id}


@router.post("/{matter_id}/compliance")
def run_matter_compliance(
    matter_id: str,
    req: MatterComplianceRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Run multi-sector compliance audit on matter documents or provided text."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        if req.text_override:
            target_text = req.text_override
        else:
            docs = list(
                session.execute(
                    select(MatterDocument).where(MatterDocument.matter_id == m.id)
                )
                .scalars()
                .all()
            )
            target_text = "\n\n".join(d.extracted_text for d in docs) or m.summary

        report = check_multi_sector_compliance(session, target_text, req.frameworks)
        m.compliance_summary = report
        session.add(
            MatterTimeline(
                matter_id=m.id,
                event_title="Compliance Audit Executed",
                detail=f"Checked {len(report['frameworks_checked'])} frameworks; found {report['non_compliance_issue_count']} issue(s).",
            )
        )
        session.flush()
        return report
