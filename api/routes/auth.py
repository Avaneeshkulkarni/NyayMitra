"""Authentication, lawyer onboarding (Sanad upload), profile settings, FAQs, and support."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from api.auth import (
    create_access_token,
    ensure_default_admin,
    get_current_user,
    hash_password,
    verify_password,
)
from config.settings import get_settings
from db.models import SupportTicket, User
from mcp_server.context import open_db_session

router = APIRouter(prefix="/auth", tags=["auth"])

_FAQS = [
    {
        "q": "How does Verified Legal Practitioner onboarding work?",
        "a": "Lawyers register with their Bar Council Enrollment ID, State Bar Council, and Sanad/ID PDF or image. Accounts remain in 'Pending Admin Verification' until an Admin approves them.",
    },
    {
        "q": "Are client documents or WhatsApp/Email intakes logged?",
        "a": "No. NyayaMitra strips Aadhaar, PAN, phone, email, and document payloads from logs and OpenTelemetry traces.",
    },
    {
        "q": "Does NyayaMitra give binding legal opinions or verdicts?",
        "a": "No. Every output is informational only and grounded in retrieved Indian statutes, case law, or scheme rules with explicit citations.",
    },
]


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = None
    email: str | None = None
    new_password: str | None = Field(default=None, min_length=8)


class SupportRequest(BaseModel):
    subject: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=5, max_length=4000)


def _user_dict(user: User) -> dict[str, Any]:
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "bar_council_id": user.bar_council_id,
        "state_bar_council": user.state_bar_council,
        "verification_status": user.verification_status,
        "verified_badge": user.verification_status == "approved" and user.role == "lawyer",
        "sanad_filename": user.sanad_filename,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.post("/register")
async def register_lawyer(
    full_name: str = Form(...),
    bar_council_id: str = Form(...),
    email: str = Form(...),
    state_bar_council: str = Form(...),
    password: str = Form(...),
    sanad_file: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    """Register a lawyer account into the Pending Admin Verification queue."""
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")

    clean_email = email.strip().lower()
    sanad_filename: str | None = None
    sanad_path_str: str | None = None

    if sanad_file is not None and sanad_file.filename:
        safe_name = Path(sanad_file.filename).name
        upload_dir = get_settings().data_dir / "uploads" / "sanad"
        upload_dir.mkdir(parents=True, exist_ok=True)
        dest = upload_dir / f"{uuid.uuid4().hex}_{safe_name}"
        dest.write_bytes(await sanad_file.read())
        sanad_filename = safe_name
        sanad_path_str = str(dest)

    with open_db_session() as session:
        ensure_default_admin(session)
        existing = session.execute(select(User).where(User.email == clean_email)).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(status_code=409, detail="An account with this email already exists")

        user = User(
            full_name=full_name.strip(),
            email=clean_email,
            password_hash=hash_password(password),
            role="lawyer",
            bar_council_id=bar_council_id.strip(),
            state_bar_council=state_bar_council.strip(),
            verification_status="pending",
            sanad_filename=sanad_filename,
            sanad_path=sanad_path_str,
        )
        session.add(user)
        session.flush()
        result = _user_dict(user)

    return {
        "message": "Registration submitted. Status: Pending Admin Verification.",
        "user": result,
    }


@router.post("/login")
def login(req: LoginRequest) -> dict[str, Any]:
    """Authenticate lawyer or admin; blocks login if lawyer is still pending or rejected."""
    clean_email = req.email.strip().lower()
    with open_db_session() as session:
        ensure_default_admin(session)
        user = session.execute(select(User).where(User.email == clean_email)).scalar_one_or_none()
        if user is None or not verify_password(req.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Invalid email or password")

        if user.role != "admin" and user.verification_status != "approved":
            raise HTTPException(
                status_code=403,
                detail=(
                    "Account is Pending Admin Verification."
                    if user.verification_status == "pending"
                    else "Account verification was rejected by Admin."
                ),
            )

        token = create_access_token(
            user_id=str(user.id),
            role=user.role,
            verification_status=user.verification_status,
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": _user_dict(user),
        }


@router.get("/me")
def get_me(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Return the authenticated user's profile."""
    return {"user": _user_dict(user)}


@router.patch("/profile")
def update_profile(
    req: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Update authenticated user's name, email, or password."""
    with open_db_session() as session:
        db_user = session.get(User, user.id)
        if db_user is None:
            raise HTTPException(status_code=404, detail="User not found")
        if req.full_name:
            db_user.full_name = req.full_name.strip()
        if req.email:
            db_user.email = req.email.strip().lower()
        if req.new_password:
            db_user.password_hash = hash_password(req.new_password)
        session.flush()
        return {"message": "Profile updated", "user": _user_dict(db_user)}


@router.get("/faqs")
def list_faqs() -> dict[str, Any]:
    """Return integrated platform FAQs."""
    return {"faqs": _FAQS}


@router.post("/support")
def submit_support_ticket(
    req: SupportRequest,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Submit a support inquiry from Account Settings."""
    with open_db_session() as session:
        ticket = SupportTicket(
            user_id=user.id,
            subject=req.subject.strip(),
            message=req.message.strip(),
        )
        session.add(ticket)
        session.flush()
        return {"ticket_id": str(ticket.id), "status": "submitted"}
