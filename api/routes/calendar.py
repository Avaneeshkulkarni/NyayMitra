"""Dedicated Schedule and Calendar CRUD routes (hearings, meetings, consultations, deadlines)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from api.auth import require_verified_practitioner
from db.models import Matter, MatterEvent, MatterTimeline, User
from mcp_server.context import open_db_session
from mcp_server.tools.workflow import draft_deadline_reminder_email

router = APIRouter(prefix="/calendar", tags=["calendar"])


class CalendarEventCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    event_type: Literal["hearing", "deadline", "client_meeting", "consultation", "filing", "other"] = "hearing"
    event_date: str
    end_date: str | None = None
    matter_id: str | None = None
    court_or_location: str = ""
    meeting_link: str = ""
    description: str = ""
    reminder_minutes: int = Field(default=60, ge=0, le=10080)


class CalendarEventUpdate(BaseModel):
    title: str | None = None
    event_type: Literal["hearing", "deadline", "client_meeting", "consultation", "filing", "other"] | None = None
    event_date: str | None = None
    end_date: str | None = None
    matter_id: str | None = None
    court_or_location: str | None = None
    meeting_link: str | None = None
    description: str | None = None
    reminder_minutes: int | None = Field(default=None, ge=0, le=10080)


def _parse_dt(raw: str) -> datetime:
    cleaned = raw.strip()
    if len(cleaned) == 10:
        dt = datetime.fromisoformat(f"{cleaned}T09:00:00")
    else:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


def _get_owned_event(session: Session, event_id: str, user: User) -> MatterEvent:
    try:
        eid = uuid.UUID(event_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid event ID") from exc
    ev = session.get(MatterEvent, eid)
    if ev is None:
        raise HTTPException(status_code=404, detail="Event not found")

    if user.role != "admin":
        owns_directly = ev.owner_user_id == user.id
        owns_via_matter = False
        if ev.matter_id is not None:
            m = session.get(Matter, ev.matter_id)
            owns_via_matter = m is not None and m.owner_user_id == user.id
        if not owns_directly and not owns_via_matter:
            raise HTTPException(status_code=403, detail="Access denied to this event")
    return ev


def _event_dict(ev: MatterEvent, matter_title: str = "General Schedule") -> dict[str, Any]:
    now = datetime.now(UTC)
    ev_dt = ev.event_date.replace(tzinfo=UTC) if ev.event_date.tzinfo is None else ev.event_date
    hours_left = round((ev_dt - now).total_seconds() / 3600.0, 1)
    return {
        "id": str(ev.id),
        "matter_id": str(ev.matter_id) if ev.matter_id else None,
        "matter_title": matter_title,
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


@router.get("/events")
def list_events(
    event_type: str | None = Query(default=None),
    matter_id: str | None = Query(default=None),
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """List all scheduled events owned by the current user."""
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
        pairs: list[tuple[MatterEvent, Matter | None]] = [(e, m) for e, m in rows]
        if event_type and event_type != "all":
            pairs = [(e, m) for e, m in pairs if e.event_type == event_type]
        if matter_id:
            pairs = [(e, m) for e, m in pairs if e.matter_id and str(e.matter_id) == matter_id]
        return {"events": [_event_dict(e, m.title if m else "General Schedule") for e, m in pairs]}


@router.post("/events")
def create_event(
    req: CalendarEventCreate,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Create a calendar event (with optional linked case)."""
    ev_dt = _parse_dt(req.event_date)
    end_dt = _parse_dt(req.end_date) if req.end_date else None
    hours_until = (ev_dt - datetime.now(UTC)).total_seconds() / 3600.0

    with open_db_session() as session:
        linked_matter: Matter | None = None
        if req.matter_id:
            try:
                mid = uuid.UUID(req.matter_id)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Invalid matter_id") from exc
            linked_matter = session.get(Matter, mid)
            if linked_matter is None:
                raise HTTPException(status_code=404, detail="Linked matter not found")
            if user.role != "admin" and linked_matter.owner_user_id != user.id:
                raise HTTPException(status_code=403, detail="Access denied to linked matter")

        auto_email = ""
        if hours_until <= 72.0:
            draft = draft_deadline_reminder_email(
                matter_title=linked_matter.title if linked_matter else "General Practice Schedule",
                event_title=req.title,
                event_date=ev_dt.isoformat(),
                court_or_location=req.court_or_location or req.meeting_link,
                recipient_name=user.full_name,
            )
            auto_email = f"Subject: {draft['subject']}\n\n{draft['body']}"

        ev = MatterEvent(
            matter_id=linked_matter.id if linked_matter else None,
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
        if linked_matter is not None:
            if req.event_type == "hearing":
                linked_matter.next_hearing_date = ev_dt.date().isoformat()
            session.add(
                MatterTimeline(
                    matter_id=linked_matter.id,
                    event_title=f"Scheduled {req.event_type.replace('_', ' ').title()}: {req.title}",
                    detail=f"Date: {ev_dt.isoformat()}",
                )
            )
        session.flush()
        return {"event": _event_dict(ev, linked_matter.title if linked_matter else "General Schedule")}


@router.patch("/events/{event_id}")
def update_event(
    event_id: str,
    req: CalendarEventUpdate,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Update an existing calendar event."""
    with open_db_session() as session:
        ev = _get_owned_event(session, event_id, user)
        if req.title is not None:
            ev.title = req.title.strip()
        if req.event_type is not None:
            ev.event_type = req.event_type
        if req.event_date is not None:
            ev.event_date = _parse_dt(req.event_date)
        if req.end_date is not None:
            ev.end_date = _parse_dt(req.end_date) if req.end_date else None
        if req.court_or_location is not None:
            ev.court_or_location = req.court_or_location.strip()
        if req.meeting_link is not None:
            ev.meeting_link = req.meeting_link.strip()
        if req.description is not None:
            ev.description = req.description.strip()
        if req.reminder_minutes is not None:
            ev.reminder_minutes = req.reminder_minutes
        if req.matter_id is not None:
            if req.matter_id == "":
                ev.matter_id = None
            else:
                m = session.get(Matter, uuid.UUID(req.matter_id))
                if m is None or (user.role != "admin" and m.owner_user_id != user.id):
                    raise HTTPException(status_code=403, detail="Invalid or unauthorized matter")
                ev.matter_id = m.id

        matter_title = "General Schedule"
        if ev.matter_id:
            m = session.get(Matter, ev.matter_id)
            if m:
                matter_title = m.title
        session.flush()
        return {"event": _event_dict(ev, matter_title)}


@router.delete("/events/{event_id}")
def delete_event(
    event_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, str]:
    """Delete a scheduled event."""
    with open_db_session() as session:
        ev = _get_owned_event(session, event_id, user)
        session.delete(ev)
        session.flush()
        return {"status": "deleted", "id": event_id}
