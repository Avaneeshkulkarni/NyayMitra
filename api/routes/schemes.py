"""Government scheme discovery and eligibility endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from mcp_server.tools.schemes import (
    check_scheme_eligibility,
    find_schemes,
    get_application_steps,
)

router = APIRouter(prefix="/schemes", tags=["schemes"])


class SchemeSearchRequest(BaseModel):
    need: str = Field(..., min_length=2, max_length=500)
    state: str = "Central"
    language: str = "en"


class SchemeEligibilityRequest(BaseModel):
    age: int = Field(..., ge=0, le=120)
    income: int = Field(..., ge=0)
    state: str = "Central"
    category: str = "General"
    occupation: str = ""
    gender: str = ""
    landholding: bool | None = None
    income_tax_payer: bool | None = None


@router.post("/find")
def find_schemes_endpoint(req: SchemeSearchRequest) -> dict[str, Any]:
    """Search welfare schemes matching a citizen's need and state."""
    return find_schemes(need=req.need, state=req.state, language=req.language)


@router.post("/eligibility")
def check_eligibility_endpoint(req: SchemeEligibilityRequest) -> dict[str, Any]:
    """Screen applicant profile against indexed scheme eligibility rules."""
    return check_scheme_eligibility(
        age=req.age,
        income=req.income,
        state=req.state,
        category=req.category,
        occupation=req.occupation,
        gender=req.gender,
        landholding=req.landholding,
        income_tax_payer=req.income_tax_payer,
    )


@router.get("/{scheme_id}/steps")
def scheme_steps_endpoint(scheme_id: str) -> dict[str, Any]:
    """Retrieve required documents and step-by-step application process."""
    return get_application_steps(scheme_id=scheme_id)
