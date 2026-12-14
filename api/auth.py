"""Authentication, PBKDF2 password hashing, signed bearer tokens, and RBAC dependencies."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from typing import Any

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from config.settings import get_settings
from db.models import User
from mcp_server.context import open_db_session


def hash_password(password: str) -> str:
    """Hash a password using salted PBKDF2-HMAC-SHA256."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, salt, hex_digest = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), hex_digest)
    except ValueError:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    padding = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(raw + padding)


def create_access_token(
    *,
    user_id: str,
    role: str,
    verification_status: str,
    ttl_seconds: int = 86_400,
) -> str:
    """Create an HMAC-SHA256 signed bearer token."""
    secret = get_settings().auth_secret_key.encode("utf-8")
    payload = {
        "sub": user_id,
        "role": role,
        "status": verification_status,
        "exp": int(time.time()) + ttl_seconds,
    }
    header_b64 = _b64url_encode(b'{"alg":"HS256","typ":"JWT"}')
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = _b64url_encode(hmac.new(secret, signing_input, hashlib.sha256).digest())
    return f"{header_b64}.{payload_b64}.{sig}"


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify HMAC signature and expiry of an access token."""
    try:
        header_b64, payload_b64, sig_b64 = token.split(".", 2)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid authentication token") from exc

    secret = get_settings().auth_secret_key.encode("utf-8")
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = _b64url_encode(hmac.new(secret, signing_input, hashlib.sha256).digest())
    if not hmac.compare_digest(sig_b64, expected_sig):
        raise HTTPException(status_code=401, detail="Invalid authentication signature")

    payload: dict[str, Any] = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=401, detail="Authentication token expired")
    return payload


def ensure_default_admin(session: Session) -> User:
    """Idempotently ensure the configured Admin account exists for onboarding review."""
    settings = get_settings()
    admin = session.execute(
        select(User).where(User.email == settings.admin_email.lower())
    ).scalar_one_or_none()
    if admin is None:
        admin = User(
            full_name="NyayaMitra Admin Reviewer",
            email=settings.admin_email.lower(),
            password_hash=hash_password(settings.admin_password),
            role="admin",
            bar_council_id="ADMIN-BCI-0001",
            state_bar_council="Bar Council of India",
            verification_status="approved",
        )
        session.add(admin)
        session.flush()
    return admin


def get_current_user(request: Request) -> User:
    """FastAPI dependency returning the authenticated User from Bearer token."""
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer authentication token")
    token = auth_header[7:].strip()
    claims = decode_access_token(token)
    uid = uuid.UUID(str(claims["sub"]))

    with open_db_session() as session:
        user = session.get(User, uid)
        if user is None:
            raise HTTPException(status_code=401, detail="User account not found")
        session.expunge(user)
        return user


def get_optional_current_user(request: Request) -> User | None:
    """Return authenticated User when a Bearer token is supplied, or None for anonymous callers."""
    auth_header = request.headers.get("authorization", "")
    if not auth_header:
        return None
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization header format")
    return get_current_user(request)


def require_verified_practitioner(user: User = Depends(get_current_user)) -> User:
    """RBAC guard requiring an approved lawyer or admin account."""
    if user.role != "admin" and user.verification_status != "approved":
        raise HTTPException(
            status_code=403,
            detail=f"Account status is '{user.verification_status}'. Pending Admin Verification.",
        )
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """RBAC guard restricting endpoint to Admin reviewers."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return user
