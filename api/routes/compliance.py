"""AI-Powered Legal Compliance Checker endpoints with persistent saved reports."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select

from api.auth import require_verified_practitioner
from api.routes.matters import _extract_uploaded_text
from db.models import ComplianceReport, Matter, User
from mcp_server.context import open_db_session
from rag.analysis.compliance import run_comprehensive_compliance_check

router = APIRouter(prefix="/compliance", tags=["compliance"])

_COMPLIANCE_CATEGORIES = [
    "Data Privacy & DPDP Act 2023",
    "Cybersecurity & IT Act 2000",
    "Consumer Protection Act 2019",
    "Employment, Labour & POSH Laws",
    "Corporate & Commercial Contracts",
    "Financial, Tax & Regulatory Filings",
    "Healthcare & Sensitive Personal Data",
    "General Legal Compliance",
]


@router.get("/categories")
def list_compliance_categories() -> dict[str, list[str]]:
    """Return available compliance audit categories."""
    return {"categories": _COMPLIANCE_CATEGORIES}


@router.post("/analyze")
async def analyze_compliance(
    category: str = Form("Data Privacy & DPDP Act 2023"),
    title: str = Form(""),
    frameworks: str = Form('["DPDP Act", "IT Act"]'),
    business_context: str = Form(""),
    document_text: str = Form(""),
    matter_id: str | None = Form(default=None),
    save_report: bool = Form(default=True),
    file: UploadFile | None = File(default=None),
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Run AI + RAG legal compliance check from text/context and optional PDF/DOCX/TXT upload."""
    try:
        fw_list = json.loads(frameworks)
        if not isinstance(fw_list, list):
            fw_list = [str(frameworks)]
    except Exception:
        fw_list = [s.strip() for s in frameworks.split(",") if s.strip()]

    extracted_doc = document_text.strip()
    doc_filename: str | None = None
    if file is not None and file.filename:
        doc_filename = Path(file.filename).name
        raw_bytes = await file.read()
        extracted_doc = _extract_uploaded_text(doc_filename, raw_bytes).strip()

    if len(business_context.strip()) < 5 and len(extracted_doc) < 10:
        raise HTTPException(
            status_code=400,
            detail="Provide business/legal information or upload a compliance document (min 10 chars).",
        )

    with open_db_session() as session:
        linked_matter_uuid: uuid.UUID | None = None
        if matter_id:
            try:
                mid = uuid.UUID(matter_id)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Invalid matter_id") from exc
            m = session.get(Matter, mid)
            if m is None or (user.role != "admin" and m.owner_user_id != user.id):
                raise HTTPException(status_code=403, detail="Unauthorized linked matter")
            linked_matter_uuid = m.id

        result = run_comprehensive_compliance_check(
            session,
            category=category.strip(),
            frameworks=[str(f) for f in fw_list],
            business_context=business_context,
            document_text=extracted_doc,
        )

        report_id: str | None = None
        report_title = title.strip() or f"{category} — Compliance Assessment"
        if save_report:
            report = ComplianceReport(
                owner_user_id=user.id,
                matter_id=linked_matter_uuid,
                title=report_title,
                category=category.strip(),
                frameworks_json=result["frameworks"],
                business_context=business_context.strip()[:4000],
                document_filename=doc_filename,
                document_excerpt=extracted_doc[:1500],
                overall_status=result["overall_status"],
                summary=result["summary"],
                findings_json=result,
            )
            session.add(report)
            session.flush()
            report_id = str(report.id)

        return {
            "report_id": report_id,
            "title": report_title,
            "document_filename": doc_filename,
            **result,
        }


@router.get("/reports")
def list_compliance_reports(
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """List saved compliance reports owned by the current lawyer."""
    with open_db_session() as session:
        stmt = select(ComplianceReport).order_by(ComplianceReport.created_at.desc())
        if user.role != "admin":
            stmt = stmt.where(ComplianceReport.owner_user_id == user.id)
        rows = list(session.execute(stmt).scalars().all())
        return {
            "reports": [
                {
                    "id": str(r.id),
                    "matter_id": str(r.matter_id) if r.matter_id else None,
                    "title": r.title,
                    "category": r.category,
                    "frameworks": r.frameworks_json,
                    "document_filename": r.document_filename,
                    "overall_status": r.overall_status,
                    "summary": r.summary,
                    "counts": r.findings_json.get("counts", {}),
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        }


@router.get("/reports/{report_id}")
def get_compliance_report(
    report_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Retrieve full details of a saved compliance report."""
    try:
        rid = uuid.UUID(report_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid report ID") from exc

    with open_db_session() as session:
        r = session.get(ComplianceReport, rid)
        if r is None:
            raise HTTPException(status_code=404, detail="Compliance report not found")
        if user.role != "admin" and r.owner_user_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied")
        return {
            "report": {
                "id": str(r.id),
                "matter_id": str(r.matter_id) if r.matter_id else None,
                "title": r.title,
                "category": r.category,
                "frameworks": r.frameworks_json,
                "business_context": r.business_context,
                "document_filename": r.document_filename,
                "overall_status": r.overall_status,
                "summary": r.summary,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                **dict(r.findings_json or {}),
            }
        }


@router.delete("/reports/{report_id}")
def delete_compliance_report(
    report_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, str]:
    """Delete a saved compliance report."""
    try:
        rid = uuid.UUID(report_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid report ID") from exc

    with open_db_session() as session:
        r = session.get(ComplianceReport, rid)
        if r is None:
            raise HTTPException(status_code=404, detail="Compliance report not found")
        if user.role != "admin" and r.owner_user_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied")
        session.delete(r)
        session.flush()
        return {"status": "deleted", "id": report_id}
