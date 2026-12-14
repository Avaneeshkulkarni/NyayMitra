"""In-memory document analysis endpoints (zero PII persistence/logging)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, Field

from mcp_server.context import open_db_session
from mcp_server.tools.documents import (
    analyze_contract,
    check_compliance,
    compare_documents,
    detect_contradictions,
    extract_entities,
)
from rag.analysis.compliance import check_multi_sector_compliance
from rag.analysis.redliner import (
    build_redline_report,
    export_redlined_docx,
    export_redlined_pdf,
)

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentAnalyzeRequest(BaseModel):
    document: str = Field(..., min_length=10, max_length=100_000)
    mode: Literal["contract", "compliance", "entities", "contradictions"] = "contract"
    framework: str = "DPDP Act"


class DocumentCompareRequest(BaseModel):
    doc_a: str = Field(..., min_length=10, max_length=100_000)
    doc_b: str = Field(..., min_length=10, max_length=100_000)


class MultiComplianceRequest(BaseModel):
    document: str = Field(..., min_length=10, max_length=100_000)
    frameworks: list[str] = Field(
        default_factory=lambda: ["DPDP Act", "IT Act", "Consumer Protection Act", "Labour Laws"]
    )


class RedlineRequest(BaseModel):
    document: str = Field(..., min_length=10, max_length=100_000)


class RedlineExportRequest(BaseModel):
    title: str = "Revised Legal Agreement"
    document: str = Field(..., min_length=10, max_length=100_000)
    manual_revisions: dict[str, str] = Field(default_factory=dict)
    export_format: Literal["pdf", "docx"] = "pdf"


@router.post("/analyze")
def analyze_document_endpoint(req: DocumentAnalyzeRequest) -> dict[str, Any]:
    """Analyze an uploaded/pasted legal document without persisting or logging its text."""
    if req.mode == "compliance":
        return check_compliance(req.document, framework=req.framework)
    if req.mode == "entities":
        return extract_entities(req.document)
    if req.mode == "contradictions":
        return detect_contradictions(req.document)
    return analyze_contract(req.document)


@router.post("/compliance-multi")
def multi_sector_compliance_endpoint(req: MultiComplianceRequest) -> dict[str, Any]:
    """Run multi-sector compliance audit with Critical/High/Medium/Low priority tags and AI fixes."""
    with open_db_session() as session:
        return check_multi_sector_compliance(session, req.document, req.frameworks)


@router.post("/redline")
def redline_document_endpoint(req: RedlineRequest) -> dict[str, Any]:
    """Generate clause-level inline risk highlights and recommended revised text."""
    return build_redline_report(req.document)


@router.post("/export")
def export_redlined_document_endpoint(req: RedlineExportRequest) -> Response:
    """Export revised legal document with highlighted risks and AI fix notes as PDF or DOCX."""
    report = build_redline_report(req.document)
    clauses = list(report["clauses"])
    if req.export_format == "docx":
        data = export_redlined_docx(req.title, clauses, req.manual_revisions)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="nyayamitra_redlined.docx"'},
        )
    data = export_redlined_pdf(req.title, clauses, req.manual_revisions)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="nyayamitra_redlined.pdf"'},
    )


@router.post("/compare")
def compare_documents_endpoint(req: DocumentCompareRequest) -> dict[str, Any]:
    """Run semantic clause-level comparison between two legal documents."""
    return compare_documents(req.doc_a, req.doc_b)
