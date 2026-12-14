"""Authentication, lawyer onboarding/signup, profile, avatar, password, FAQs, and support."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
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
        "q": "How do I sign up and access the NyayaMitra legal workspace?",
        "a": "Create a lawyer account on the Sign Up page with your name, email, and Bar Council details. Your private workspace for cases, AI legal research, compliance, document analysis, calendar, and contacts is isolated per account.",
    },
    {
        "q": "How does Verified Legal Practitioner onboarding work?",
        "a": "Lawyers submitting a Sanad/Bar ID for formal verification can be reviewed in the Admin queue, while verified practitioners receive the Verified Legal Practitioner badge on their profile.",
    },
    {
        "q": "Are client documents or private case records logged?",
        "a": "No. NyayaMitra strips Aadhaar, PAN, phone, email, and document payloads from logs and OpenTelemetry traces, and enforces strict per-lawyer ownership checks on every case, document, contact, and event.",
    },
    {
        "q": "Does NyayaMitra give binding legal opinions or formal compliance certification?",
        "a": "No. Outputs are informational AI-assisted legal research and preliminary assessments only. Grounded answers cite verified Indian statutes and judgments; general explanations carry an explicit non-verified disclaimer.",
    },
]

_ALLOWED_AVATAR_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=200)
    password: str = Field(..., min_length=8, max_length=128)
    bar_council_id: str | None = None
    state_bar_council: str | None = None
    designation: str = "Advocate"
    phone: str | None = None
    specialization: str | None = None


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, min_length=5, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    designation: str | None = Field(default=None, max_length=120)
    bar_council_id: str | None = Field(default=None, max_length=120)
    state_bar_council: str | None = Field(default=None, max_length=160)
    years_experience: int | None = Field(default=None, ge=0, le=80)
    specialization: str | None = Field(default=None, max_length=240)
    office_address: str | None = Field(default=None, max_length=500)
    bio: str | None = Field(default=None, max_length=2000)
    preferences: dict[str, Any] | None = None
    new_password: str | None = Field(default=None, min_length=8)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=128)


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
        "phone": user.phone or "",
        "designation": user.designation or ("Admin Reviewer" if user.role == "admin" else "Advocate"),
        "years_experience": user.years_experience,
        "specialization": user.specialization or "",
        "office_address": user.office_address or "",
        "bio": user.bio or "",
        "avatar_url": f"/auth/avatar/{user.id}" if user.avatar_path else None,
        "preferences": dict(user.preferences_json or {}),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.post("/signup")
def signup_lawyer(req: SignupRequest) -> dict[str, Any]:
    """Self-service lawyer Sign Up returning an active session token immediately."""
    clean_email = req.email.strip().lower()
    if "@" not in clean_email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address")

    with open_db_session() as session:
        ensure_default_admin(session)
        existing = session.execute(select(User).where(User.email == clean_email)).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(status_code=409, detail="An account with this email already exists")

        user = User(
            full_name=req.full_name.strip(),
            email=clean_email,
            password_hash=hash_password(req.password),
            role="lawyer",
            bar_council_id=(req.bar_council_id or "").strip() or None,
            state_bar_council=(req.state_bar_council or "").strip() or None,
            designation=(req.designation or "Advocate").strip(),
            phone=(req.phone or "").strip() or None,
            specialization=(req.specialization or "").strip() or None,
            verification_status="approved",
            preferences_json={"theme": "light", "email_reminders": True, "reminder_lead_hours": 24},
        )
        session.add(user)
        session.flush()
        token = create_access_token(
            user_id=str(user.id),
            role=user.role,
            verification_status=user.verification_status,
        )
        return {
            "message": "Account created successfully.",
            "access_token": token,
            "token_type": "bearer",
            "user": _user_dict(user),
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
    """Register a lawyer account into the Pending Admin Verification queue (Bar Council flow)."""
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
            designation="Advocate",
            verification_status="pending",
            sanad_filename=sanad_filename,
            sanad_path=sanad_path_str,
            preferences_json={"theme": "light", "email_reminders": True, "reminder_lead_hours": 24},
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
    """Authenticate lawyer or admin; blocks login if lawyer is pending or rejected."""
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


@router.post("/logout")
def logout_user(user: User = Depends(get_current_user)) -> dict[str, str]:
    """Acknowledge user logout (client clears bearer session)."""
    return {"status": "logged_out", "user_id": str(user.id)}


@router.get("/me")
def get_me(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Return the authenticated user's profile."""
    return {"user": _user_dict(user)}


@router.patch("/profile")
def update_profile(
    req: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Update authenticated user's profile details, preferences, or password."""
    with open_db_session() as session:
        db_user = session.get(User, user.id)
        if db_user is None:
            raise HTTPException(status_code=404, detail="User not found")

        if req.email is not None:
            clean_email = req.email.strip().lower()
            if clean_email != db_user.email:
                conflict = session.execute(
                    select(User).where(User.email == clean_email, User.id != db_user.id)
                ).scalar_one_or_none()
                if conflict is not None:
                    raise HTTPException(status_code=409, detail="Email is already in use")
                db_user.email = clean_email

        for str_field in (
            "full_name",
            "phone",
            "designation",
            "bar_council_id",
            "state_bar_council",
            "specialization",
            "office_address",
            "bio",
        ):
            val = getattr(req, str_field)
            if val is not None:
                setattr(db_user, str_field, val.strip())

        if req.years_experience is not None:
            db_user.years_experience = req.years_experience

        if req.preferences is not None:
            merged = dict(db_user.preferences_json or {})
            merged.update(req.preferences)
            db_user.preferences_json = merged

        if req.new_password:
            db_user.password_hash = hash_password(req.new_password)

        session.flush()
        return {"message": "Profile updated successfully", "user": _user_dict(db_user)}


@router.post("/password")
def change_password(
    req: PasswordChangeRequest,
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Change authenticated user's password after verifying current password."""
    with open_db_session() as session:
        db_user = session.get(User, user.id)
        if db_user is None:
            raise HTTPException(status_code=404, detail="User not found")
        if not verify_password(req.current_password, db_user.password_hash):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        db_user.password_hash = hash_password(req.new_password)
        session.flush()
    return {"message": "Password updated successfully"}


@router.post("/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Upload or replace the authenticated user's profile picture."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No image file provided")
    ext = Path(file.filename).suffix.lower()
    if ext not in _ALLOWED_AVATAR_EXTS:
        raise HTTPException(status_code=400, detail="Unsupported image format. Use PNG, JPG, or WebP.")
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Profile picture must be under 5 MB")

    avatar_dir = get_settings().data_dir / "uploads" / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    dest = avatar_dir / f"{user.id.hex}{ext}"
    dest.write_bytes(raw)

    with open_db_session() as session:
        db_user = session.get(User, user.id)
        if db_user is None:
            raise HTTPException(status_code=404, detail="User not found")
        db_user.avatar_filename = Path(file.filename).name
        db_user.avatar_path = str(dest)
        session.flush()
        return {"message": "Profile picture updated", "user": _user_dict(db_user)}


@router.get("/avatar/{user_id}")
def get_avatar(user_id: str) -> Response:
    """Serve a user's uploaded profile picture."""
    try:
        uid = uuid.UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid user ID") from exc

    with open_db_session() as session:
        user = session.get(User, uid)
        if user is None or not user.avatar_path:
            raise HTTPException(status_code=404, detail="Avatar not found")
        path = Path(user.avatar_path)
        if not path.exists():
            raise HTTPException(status_code=404, detail="Avatar file missing")
        media = "image/png" if path.suffix.lower() == ".png" else ("image/webp" if path.suffix.lower() == ".webp" else "image/jpeg")
        return Response(content=path.read_bytes(), media_type=media)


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
