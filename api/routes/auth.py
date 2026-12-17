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
        "category": "Getting Started & Auth",
        "section": "profile",
        "q": "How do I sign up, sign in, and stay secure on NyayaMitra?",
        "a": "Click Sign Up on the login screen with your full name, email, password (min 8 chars), and optional Bar Council details to enter your workspace immediately. Passwords are hashed using salted PBKDF2-HMAC-SHA256, sessions use signed HS256 bearer tokens, and every lawyer's cases, documents, contacts, calendar events, and reports are strictly isolated to their own account.",
    },
    {
        "category": "Getting Started & Auth",
        "section": "profile",
        "q": "How does Bar Council verification work for practitioners?",
        "a": "Lawyers who register through the Bar Council onboarding queue with their Enrollment ID and Sanad proof are reviewed by an Admin reviewer. Approved practitioners receive the Verified Practitioner badge on their profile and dashboard.",
    },
    {
        "category": "Dashboard & Cases",
        "section": "dashboard",
        "q": "What insights and quick actions does the Dashboard provide?",
        "a": "The Dashboard summarizes Total, Active, Pending, and Completed cases alongside visual charts (Status Donut, Practice Category breakdown, and 6-Month Activity), upcoming hearings & appointments, urgent 72-hour notifications, recent case activities, recently uploaded documents, and 1-click quick actions to create a case, upload a document, schedule an appointment, or ask the AI Assistant.",
    },
    {
        "category": "Dashboard & Cases",
        "section": "cases",
        "q": "How do I manage cases, timelines, documents, and WhatsApp/Email MCP intake?",
        "a": "In the Cases section you can add, edit, or delete cases (with confirmation), search by title/case number/parties/court, and filter/sort by status, category, priority, or hearing date. Open any case to manage its Overview & Important Notes, upload PDF/DOCX/TXT documents, schedule hearings, track tasks, log manual Case History updates, and run case-level compliance audits. You can also click MCP Intake to paste a client WhatsApp message or Email and automatically extract parties, urgency, and a new case.",
    },
    {
        "category": "AI Legal Assistant",
        "section": "assistant",
        "q": "How does the AI Legal Assistant answer Indian legal questions and handle citations?",
        "a": "The AI Legal Assistant combines NyayaMitra's hybrid RAG pipeline (dense + lexical search + reranker), Gemini LLM, MCP tools, and live official .gov.in/.nic.in search fallback. When reliable sources are retrieved, it answers with clickable inline citations. If no indexed citation is available, it provides a general legal explanation labeled 'General Legal Knowledge (Unverified)' without fabricating citations, asks clarifying questions when a query is ambiguous, and clearly states scope limitations for non-Indian or non-legal queries.",
    },
    {
        "category": "AI Legal Assistant",
        "section": "assistant",
        "q": "Does the AI Assistant support conversation history and Indian languages?",
        "a": "Yes. Each conversation is saved to your private Chat History sidebar so you can revisit past research, ask follow-up questions with multi-turn context, copy answers in one click, filter by Statutes/Case Law/Schemes, and query in English, Hindi (हिन्दी), or Marathi (मराठी).",
    },
    {
        "category": "Compliance Checker",
        "section": "compliance",
        "q": "How do I run an audit in the Compliance Checker and what do the 4 categories mean?",
        "a": "Select a compliance category (such as DPDP Act 2023, IT Act 2000, Consumer Protection Act 2019, or Labour & POSH Laws), check the relevant statutes, optionally link a case, describe your business context, and upload a PDF/DOCX/TXT policy or paste text. Findings are grouped into Compliant, Partially Compliant, Non-Compliant, and Requires Further Review—each with its risk level, legal reference, explanation, and suggested corrective action. Reports can be saved to revisit anytime.",
    },
    {
        "category": "Compliance Checker",
        "section": "compliance",
        "q": "Is the Compliance Checker output a formal legal compliance certification?",
        "a": "No. Compliance Checker results are preliminary AI-assisted assessments designed to highlight gaps, missing requirements, and legal risks for advocate review—not formal legal compliance certification.",
    },
    {
        "category": "Document Analyzer",
        "section": "analyzer",
        "q": "How does the Document Analyzer's 5-color highlighting system work?",
        "a": "Upload any PDF, DOCX, or TXT legal document (or paste text). NyayaMitra preserves your document's headings, paragraphs, and list layout and highlights key passages directly in the text: Red for critical risks or problematic clauses, Orange for important obligations or concerning provisions, Yellow for dates, deadlines, and conditions, Blue for parties, courts, and legal references, and Green for satisfactory clauses. Click any highlight to inspect its rationale and recommendation, or filter by color.",
    },
    {
        "category": "Document Analyzer",
        "section": "analyzer",
        "q": "What can I preview, compare, and download from the Document Analyzer?",
        "a": "You can switch between Highlighted Document Preview, Original Document Preview, Analysis Summary (parties, dates, provisions, risks, missing/ambiguous info, legal terminology glossary, recommendations), and Compare Versions (semantic clause diff against another draft). You can download the Highlighted Document as PDF, DOCX, or HTML, and download the full Analysis Report as PDF or Markdown.",
    },
    {
        "category": "Schedule & Contacts",
        "section": "schedule",
        "q": "How do Schedule & Calendar views and automatic deadline reminders work?",
        "a": "The Schedule module supports Monthly, Weekly, and Daily calendar views with color-coded event types (Court Hearings, Deadlines, Client Meetings, Consultations, Filings). Events can be linked to a specific case or created as standalone appointments with location/meeting links and custom reminder lead times. Events scheduled within 72 hours automatically generate a draft deadline reminder email.",
    },
    {
        "category": "Schedule & Contacts",
        "section": "contacts",
        "q": "How can I organize clients, opposing counsel, and court officials in Contacts?",
        "a": "The Contacts directory lets you add, edit, delete, and search contacts categorized as Client, Opposing Counsel, Advocate, Court Official, Witness, or Expert, store phone/email/address/firm details, link multiple cases to each contact, and keep private notes.",
    },
    {
        "category": "Privacy & Settings",
        "section": "settings",
        "q": "Are client documents or personal details logged, and how do I switch Light/Dark mode?",
        "a": "NyayaMitra strips Aadhaar, PAN, phone, email, and document payloads from API logs and OpenTelemetry traces. You can switch between Light and Dark mode anytime using the theme button in the top bar or in Settings, where your theme and reminder preferences are saved persistently to your profile.",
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
