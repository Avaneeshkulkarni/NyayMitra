"""Admin RBAC verification endpoints for approving/rejecting lawyer credentials."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from api.auth import require_admin
from db.models import User
from mcp_server.context import open_db_session

router = APIRouter(prefix="/admin", tags=["admin"])


class VerifyLawyerRequest(BaseModel):
    decision: Literal["approved", "rejected"]


@router.get("/lawyers")
def list_lawyers(
    status: str | None = None,
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """List lawyer accounts for Admin verification queue review."""
    with open_db_session() as session:
        stmt = select(User).where(User.role == "lawyer").order_by(User.created_at.desc())
        if status in {"pending", "approved", "rejected"}:
            stmt = stmt.where(User.verification_status == status)
        rows = list(session.execute(stmt).scalars().all())
        return {
            "lawyers": [
                {
                    "id": str(u.id),
                    "full_name": u.full_name,
                    "email": u.email,
                    "bar_council_id": u.bar_council_id,
                    "state_bar_council": u.state_bar_council,
                    "verification_status": u.verification_status,
                    "sanad_filename": u.sanad_filename,
                    "created_at": u.created_at.isoformat() if u.created_at else None,
                    "verified_at": u.verified_at.isoformat() if u.verified_at else None,
                }
                for u in rows
            ]
        }


@router.post("/lawyers/{user_id}/verify")
def verify_lawyer(
    user_id: str,
    req: VerifyLawyerRequest,
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """Approve or reject a pending lawyer account."""
    try:
        uid = uuid.UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid user_id") from exc

    with open_db_session() as session:
        lawyer = session.get(User, uid)
        if lawyer is None or lawyer.role != "lawyer":
            raise HTTPException(status_code=404, detail="Lawyer account not found")
        lawyer.verification_status = req.decision
        lawyer.verified_at = datetime.now(UTC)
        session.flush()
        return {
            "id": str(lawyer.id),
            "full_name": lawyer.full_name,
            "verification_status": lawyer.verification_status,
            "verified_at": lawyer.verified_at.isoformat(),
        }
