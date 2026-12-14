"""Lawyer Workflow Hub routes: dashboard metrics, matters, intake, docs, calendar, tasks."""

from __future__ import annotations

import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.auth import require_verified_practitioner
from db.models import (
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
    confidentiality: Literal["standard", "confidential", "privileged"] = "confidential"
    priority: Literal["low", "medium", "high"] = "medium"
    summary: str = ""
    own_party: str = ""
    opposition_party: str = ""
    strategy_notes: str = ""


class UpdateMatterRequest(BaseModel):
    title: str | None = None
    status: Literal["intake", "active", "pending_review", "closed"] | None = None
    priority: Literal["low", "medium", "high"] | None = None
    confidentiality: Literal["standard", "confidential", "privileged"] | None = None
    summary: str | None = None
    own_party: str | None = None
    opposition_party: str | None = None
    strategy_notes: str | None = None


class CommunicationIntakeRequest(BaseModel):
    channel: Literal["whatsapp", "email"] = "whatsapp"
    sender: str = Field(..., min_length=1, max_length=160)
    subject: str = ""
    message_body: str = Field(..., min_length=5, max_length=20_000)


class CreateEventRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    event_type: Literal["hearing", "deadline", "client_meeting", "filing"] = "hearing"
    event_date: str  # ISO datetime or YYYY-MM-DD
    court_or_location: str = ""


class CreateTaskRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    notes: str = ""
    due_date: str | None = None


class UpdateTaskRequest(BaseModel):
    is_completed: bool | None = None
    notes: str | None = None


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


def _matter_summary_dict(m: Matter) -> dict[str, Any]:
    return {
        "id": str(m.id),
        "title": m.title,
        "case_number": m.case_number,
        "source_channel": m.source_channel,
        "confidentiality": m.confidentiality,
        "status": m.status,
        "priority": m.priority,
        "summary": m.summary,
        "own_party": m.own_party,
        "opposition_party": m.opposition_party,
        "strategy_notes": m.strategy_notes,
        "compliance_summary": m.compliance_summary,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "updated_at": m.updated_at.isoformat() if m.updated_at else None,
    }


@router.get("/dashboard")
def get_dashboard(user: User = Depends(require_verified_practitioner)) -> dict[str, Any]:
    """Return Lawyer Dashboard metrics, upcoming deadlines, and recent documents."""
    with open_db_session() as session:
        stmt = select(Matter).order_by(Matter.updated_at.desc())
        if user.role != "admin":
            stmt = stmt.where(Matter.owner_user_id == user.id)
        matters = list(session.execute(stmt).scalars().all())
        matter_ids = [m.id for m in matters]

        events: list[MatterEvent] = []
        docs: list[MatterDocument] = []
        if matter_ids:
            events = list(
                session.execute(
                    select(MatterEvent)
                    .where(MatterEvent.matter_id.in_(matter_ids))
                    .order_by(MatterEvent.event_date.asc())
                )
                .scalars()
                .all()
            )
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

        now = datetime.now(UTC)
        soon = now + timedelta(days=7)
        upcoming_count = sum(
            1
            for e in events
            if now <= (e.event_date.replace(tzinfo=UTC) if e.event_date.tzinfo is None else e.event_date) <= soon
        )

        return {
            "lawyer": {
                "full_name": user.full_name,
                "bar_council_id": user.bar_council_id,
                "state_bar_council": user.state_bar_council,
                "verified_badge": user.verification_status == "approved",
            },
            "metrics": {
                "active_matters": sum(1 for m in matters if m.status in {"active", "intake"}),
                "pending_reviews": sum(1 for m in matters if m.status in {"intake", "pending_review"}),
                "upcoming_deadlines": upcoming_count,
                "high_priority_actions": sum(1 for m in matters if m.priority == "high" and m.status != "closed"),
            },
            "recent_documents": [
                {
                    "id": str(d.id),
                    "matter_id": str(d.matter_id),
                    "filename": d.filename,
                    "overall_risk": d.analysis_json.get("overall_risk", "unknown"),
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                }
                for d in docs
            ],
            "matters": [_matter_summary_dict(m) for m in matters],
        }


@router.get("")
def list_matters(user: User = Depends(require_verified_practitioner)) -> dict[str, Any]:
    """List matters owned by the authenticated verified practitioner."""
    with open_db_session() as session:
        stmt = select(Matter).order_by(Matter.updated_at.desc())
        if user.role != "admin":
            stmt = stmt.where(Matter.owner_user_id == user.id)
        matters = list(session.execute(stmt).scalars().all())
        return {"matters": [_matter_summary_dict(m) for m in matters]}


@router.post("")
def create_matter(
    req: CreateMatterRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Manually create a new case/matter."""
    with open_db_session() as session:
        matter = Matter(
            owner_user_id=user.id,
            title=req.title.strip(),
            case_number=req.case_number,
            source_channel="manual",
            confidentiality=req.confidentiality,
            status="active",
            priority=req.priority,
            summary=req.summary.strip(),
            own_party=req.own_party.strip(),
            opposition_party=req.opposition_party.strip(),
            strategy_notes=req.strategy_notes.strip(),
        )
        session.add(matter)
        session.flush()
        session.add(
            MatterTimeline(
                matter_id=matter.id,
                event_title="Matter Created (Manual)",
                detail=f"Case opened by {user.full_name}",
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
            source_channel=extracted["source_channel"],
            confidentiality="confidential",
            status="intake",
            priority=extracted["priority"],
            summary=extracted["summary"],
            own_party=extracted["own_party"],
            opposition_party=extracted["opposition_party"],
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
    """Return centralized court calendar across all of the lawyer's matters with deadline alerts."""
    with open_db_session() as session:
        stmt = (
            select(MatterEvent, Matter)
            .join(Matter, MatterEvent.matter_id == Matter.id)
            .order_by(MatterEvent.event_date.asc())
        )
        if user.role != "admin":
            stmt = stmt.where(Matter.owner_user_id == user.id)
        rows = list(session.execute(stmt).all())
        now = datetime.now(UTC)

        items: list[dict[str, Any]] = []
        for ev, m in rows:
            ev_dt = ev.event_date.replace(tzinfo=UTC) if ev.event_date.tzinfo is None else ev.event_date
            hours_left = round((ev_dt - now).total_seconds() / 3600.0, 1)
            items.append(
                {
                    "id": str(ev.id),
                    "matter_id": str(m.id),
                    "matter_title": m.title,
                    "title": ev.title,
                    "event_type": ev.event_type,
                    "event_date": ev_dt.isoformat(),
                    "court_or_location": ev.court_or_location,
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
                    "title": e.title,
                    "event_type": e.event_type,
                    "event_date": e.event_date.isoformat(),
                    "court_or_location": e.court_or_location,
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
    """Update parties, strategy notes, status, or priority of a matter."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        for field in (
            "title",
            "status",
            "priority",
            "confidentiality",
            "summary",
            "own_party",
            "opposition_party",
            "strategy_notes",
        ):
            val = getattr(req, field)
            if val is not None:
                setattr(m, field, val)
        session.add(
            MatterTimeline(
                matter_id=m.id,
                event_title="Matter Updated",
                detail="Updated case overview, parties, or trial strategy notes.",
            )
        )
        session.flush()
        return {"matter": _matter_summary_dict(m)}


@router.post("/{matter_id}/documents")
async def upload_matter_document(
    matter_id: str,
    file: UploadFile | None = File(default=None),
    text_content: str | None = Form(default=None),
    filename: str | None = Form(default=None),
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Attach and analyze a PDF/TXT document (or pasted text) on a matter."""
    extracted = (text_content or "").strip()
    doc_name = (filename or "uploaded_document.txt").strip()
    ctype = "text/plain"

    if file is not None and file.filename:
        doc_name = Path(file.filename).name
        ctype = file.content_type or "application/octet-stream"
        raw_bytes = await file.read()
        if doc_name.lower().endswith(".pdf"):
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(raw_bytes)
                tmp_path = Path(tmp.name)
            try:
                parsed = parse_pdf(tmp_path)
                extracted = parsed.text
            except Exception:
                extracted = raw_bytes.decode("utf-8", errors="ignore")
            finally:
                tmp_path.unlink(missing_ok=True)
        else:
            extracted = raw_bytes.decode("utf-8", errors="ignore")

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


@router.post("/{matter_id}/events")
def schedule_matter_event(
    matter_id: str,
    req: CreateEventRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Schedule a hearing/deadline; auto-drafts reminder email if within 72 hours."""
    ev_dt = _parse_event_dt(req.event_date)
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
            title=req.title.strip(),
            event_type=req.event_type,
            event_date=ev_dt,
            court_or_location=req.court_or_location.strip(),
            reminder_sent=bool(auto_email),
            auto_drafted_email=auto_email,
        )
        session.add(ev)
        session.add(
            MatterTimeline(
                matter_id=m.id,
                event_title=f"Scheduled {req.event_type.title()}: {req.title}",
                detail=f"Date: {ev_dt.date().isoformat()} | Auto-reminder drafted: {bool(auto_email)}",
            )
        )
        session.flush()
        return {
            "event": {
                "id": str(ev.id),
                "title": ev.title,
                "event_type": ev.event_type,
                "event_date": ev.event_date.isoformat(),
                "court_or_location": ev.court_or_location,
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
    """Toggle completion or update notes on a matter task."""
    with open_db_session() as session:
        m = _get_owned_matter(session, matter_id, user)
        task = session.get(MatterTask, uuid.UUID(task_id))
        if task is None or task.matter_id != m.id:
            raise HTTPException(status_code=404, detail="Task not found")
        if req.is_completed is not None:
            task.is_completed = req.is_completed
        if req.notes is not None:
            task.notes = req.notes
        session.flush()
        return {
            "task": {
                "id": str(task.id),
                "title": task.title,
                "notes": task.notes,
                "is_completed": task.is_completed,
            }
        }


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
