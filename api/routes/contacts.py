"""Professional Legal Contacts CRUD routes with strict per-user isolation."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.auth import require_verified_practitioner
from db.models import Contact, Matter, User
from mcp_server.context import open_db_session

router = APIRouter(prefix="/contacts", tags=["contacts"])


class ContactCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    email: str = ""
    phone: str = ""
    address: str = ""
    organization: str = ""
    contact_type: str = "Client"
    associated_matter_ids: list[str] = Field(default_factory=list)
    notes: str = ""


class ContactUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    organization: str | None = None
    contact_type: str | None = None
    associated_matter_ids: list[str] | None = None
    notes: str | None = None


def _get_owned_contact(session: Session, contact_id: str, user: User) -> Contact:
    try:
        cid = uuid.UUID(contact_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid contact ID") from exc
    contact = session.get(Contact, cid)
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    if user.role != "admin" and contact.owner_user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied to this contact")
    return contact


def _contact_dict(c: Contact, matter_titles: dict[str, str]) -> dict[str, Any]:
    assoc_ids = [str(mid) for mid in (c.associated_matter_ids or [])]
    return {
        "id": str(c.id),
        "full_name": c.full_name,
        "email": c.email,
        "phone": c.phone,
        "address": c.address,
        "organization": c.organization,
        "contact_type": c.contact_type,
        "associated_matter_ids": assoc_ids,
        "associated_cases": [
            {"id": mid, "title": matter_titles.get(mid, "Case")}
            for mid in assoc_ids
            if mid in matter_titles
        ],
        "notes": c.notes,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _user_matter_title_map(session: Session, user: User) -> dict[str, str]:
    stmt = select(Matter)
    if user.role != "admin":
        stmt = stmt.where(Matter.owner_user_id == user.id)
    return {str(m.id): m.title for m in session.execute(stmt).scalars().all()}


@router.get("")
def list_contacts(
    q: str | None = Query(default=None),
    contact_type: str | None = Query(default=None),
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """List contacts owned by the authenticated lawyer."""
    with open_db_session() as session:
        stmt = select(Contact).order_by(Contact.updated_at.desc())
        if user.role != "admin":
            stmt = stmt.where(Contact.owner_user_id == user.id)
        contacts = list(session.execute(stmt).scalars().all())

        if q:
            ql = q.strip().lower()
            contacts = [
                c
                for c in contacts
                if ql in c.full_name.lower()
                or ql in c.email.lower()
                or ql in c.phone.lower()
                or ql in c.organization.lower()
                or ql in c.notes.lower()
            ]
        if contact_type and contact_type != "all":
            contacts = [c for c in contacts if c.contact_type.lower() == contact_type.lower()]

        matter_titles = _user_matter_title_map(session, user)
        return {"contacts": [_contact_dict(c, matter_titles) for c in contacts]}


@router.post("")
def create_contact(
    req: ContactCreateRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Create a new professional contact."""
    with open_db_session() as session:
        matter_titles = _user_matter_title_map(session, user)
        valid_ids = [mid for mid in req.associated_matter_ids if mid in matter_titles]
        contact = Contact(
            owner_user_id=user.id,
            full_name=req.full_name.strip(),
            email=req.email.strip(),
            phone=req.phone.strip(),
            address=req.address.strip(),
            organization=req.organization.strip(),
            contact_type=req.contact_type.strip() or "Client",
            associated_matter_ids=valid_ids,
            notes=req.notes.strip(),
        )
        session.add(contact)
        session.flush()
        return {"contact": _contact_dict(contact, matter_titles)}


@router.get("/{contact_id}")
def get_contact(
    contact_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Get full details for a single contact."""
    with open_db_session() as session:
        contact = _get_owned_contact(session, contact_id, user)
        matter_titles = _user_matter_title_map(session, user)
        return {"contact": _contact_dict(contact, matter_titles)}


@router.patch("/{contact_id}")
def update_contact(
    contact_id: str,
    req: ContactUpdateRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Update a professional contact."""
    with open_db_session() as session:
        contact = _get_owned_contact(session, contact_id, user)
        matter_titles = _user_matter_title_map(session, user)
        for field in ("full_name", "email", "phone", "address", "organization", "contact_type", "notes"):
            val = getattr(req, field)
            if val is not None:
                setattr(contact, field, val.strip())
        if req.associated_matter_ids is not None:
            contact.associated_matter_ids = [
                mid for mid in req.associated_matter_ids if mid in matter_titles
            ]
        session.flush()
        return {"contact": _contact_dict(contact, matter_titles)}


@router.delete("/{contact_id}")
def delete_contact(
    contact_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, str]:
    """Delete a professional contact."""
    with open_db_session() as session:
        contact = _get_owned_contact(session, contact_id, user)
        session.delete(contact)
        session.flush()
        return {"status": "deleted", "id": contact_id}
