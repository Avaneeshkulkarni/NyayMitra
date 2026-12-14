"""Document analysis endpoints: in-memory tools, rich 5-color document highlighting, and exports."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from api.auth import require_verified_practitioner
from db.models import AnalyzedDocument, Matter, User
from mcp_server.context import open_db_session
from mcp_server.tools.documents import (
    analyze_contract,
    check_compliance,
    compare_documents,
    detect_contradictions,
    extract_entities,
)
from rag.analysis.compliance import check_multi_sector_compliance
from rag.analysis.document_analyzer import (
    analyze_and_highlight_document,
    export_analysis_report_markdown,
    export_analysis_report_pdf,
    export_highlighted_docx,
    export_highlighted_html,
    export_highlighted_pdf,
    extract_blocks_from_text,
    extract_structured_document,
)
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


@router.post("/analyze-rich")
async def analyze_rich_document_endpoint(
    file: UploadFile | None = File(default=None),
    text_content: str = Form(""),
    filename: str = Form("pasted_legal_document.txt"),
    matter_id: str | None = Form(default=None),
    save_to_history: bool = Form(default=True),
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Extract PDF/DOCX/TXT preserving layout, run full legal analysis, and return 5-color highlights."""
    if file is not None and file.filename:
        doc_name = Path(file.filename).name
        raw_bytes = await file.read()
        original_text, structured_blocks, fmt = extract_structured_document(doc_name, raw_bytes)
    else:
        doc_name = Path(filename or "document.txt").name
        fmt = "txt"
        original_text, structured_blocks = extract_blocks_from_text(text_content)

    if len(original_text.strip()) < 15:
        raise HTTPException(
            status_code=400,
            detail="Could not extract readable text (minimum 15 characters required).",
        )

    result = analyze_and_highlight_document(
        original_text,
        structured_blocks,
        filename=doc_name,
        file_format=fmt,
    )

    doc_id: str | None = None
    if save_to_history:
        with open_db_session() as session:
            linked_mid: uuid.UUID | None = None
            if matter_id:
                try:
                    mid = uuid.UUID(matter_id)
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail="Invalid matter_id") from exc
                m = session.get(Matter, mid)
                if m is None or (user.role != "admin" and m.owner_user_id != user.id):
                    raise HTTPException(status_code=403, detail="Unauthorized linked matter")
                linked_mid = m.id

            rec = AnalyzedDocument(
                owner_user_id=user.id,
                matter_id=linked_mid,
                filename=doc_name,
                file_format=fmt,
                original_text=result["original_text"],
                structured_blocks_json=result["structured_blocks"],
                highlights_json=result["highlights"],
                analysis_json=result["analysis"],
            )
            session.add(rec)
            session.flush()
            doc_id = str(rec.id)

    return {"id": doc_id, **result}


@router.get("/history")
def list_analyzed_documents(
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """List previously analyzed documents owned by the authenticated lawyer."""
    with open_db_session() as session:
        stmt = select(AnalyzedDocument).order_by(AnalyzedDocument.created_at.desc())
        if user.role != "admin":
            stmt = stmt.where(AnalyzedDocument.owner_user_id == user.id)
        rows = list(session.execute(stmt).scalars().all())
        return {
            "documents": [
                {
                    "id": str(r.id),
                    "matter_id": str(r.matter_id) if r.matter_id else None,
                    "filename": r.filename,
                    "file_format": r.file_format,
                    "overall_risk": r.analysis_json.get("overall_risk", "low"),
                    "highlight_counts": r.analysis_json.get("highlight_counts", {}),
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        }


@router.get("/analyzed/{doc_id}")
def get_analyzed_document(
    doc_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Retrieve a saved analyzed document with layout blocks and 5-color highlights."""
    try:
        did = uuid.UUID(doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid document ID") from exc

    with open_db_session() as session:
        rec = session.get(AnalyzedDocument, did)
        if rec is None:
            raise HTTPException(status_code=404, detail="Analyzed document not found")
        if user.role != "admin" and rec.owner_user_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied")
        return {
            "id": str(rec.id),
            "matter_id": str(rec.matter_id) if rec.matter_id else None,
            "filename": rec.filename,
            "file_format": rec.file_format,
            "original_text": rec.original_text,
            "structured_blocks": rec.structured_blocks_json,
            "highlights": rec.highlights_json,
            "analysis": rec.analysis_json,
            "created_at": rec.created_at.isoformat() if rec.created_at else None,
        }


@router.delete("/analyzed/{doc_id}")
def delete_analyzed_document(
    doc_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, str]:
    """Delete a saved analyzed document."""
    try:
        did = uuid.UUID(doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid document ID") from exc

    with open_db_session() as session:
        rec = session.get(AnalyzedDocument, did)
        if rec is None:
            raise HTTPException(status_code=404, detail="Analyzed document not found")
        if user.role != "admin" and rec.owner_user_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied")
        session.delete(rec)
        session.flush()
        return {"status": "deleted", "id": doc_id}


@router.get("/analyzed/{doc_id}/download")
def download_analyzed_artifact(
    doc_id: str,
    kind: Literal["highlighted", "report"] = Query(default="highlighted"),
    format: Literal["html", "docx", "pdf", "md"] = Query(default="pdf"),
    user: User = Depends(require_verified_practitioner),
) -> Response:
    """Download either the highlighted document (HTML/DOCX/PDF) or structured analysis report (PDF/MD)."""
    try:
        did = uuid.UUID(doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid document ID") from exc

    with open_db_session() as session:
        rec = session.get(AnalyzedDocument, did)
        if rec is None:
            raise HTTPException(status_code=404, detail="Analyzed document not found")
        if user.role != "admin" and rec.owner_user_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied")

        stem = Path(rec.filename).stem or "document"
        if kind == "report":
            if format == "md":
                data = export_analysis_report_markdown(rec.filename, rec.analysis_json)
                return Response(
                    content=data,
                    media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{stem}_analysis_report.md"'},
                )
            data = export_analysis_report_pdf(rec.filename, rec.analysis_json)
            return Response(
                content=data,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{stem}_analysis_report.pdf"'},
            )

        if format == "html":
            data = export_highlighted_html(
                rec.filename, rec.original_text, rec.structured_blocks_json, rec.highlights_json, rec.analysis_json
            )
            return Response(
                content=data,
                media_type="text/html; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{stem}_highlighted.html"'},
            )
        if format == "docx":
            data = export_highlighted_docx(
                rec.filename, rec.original_text, rec.structured_blocks_json, rec.highlights_json, rec.analysis_json
            )
            return Response(
                content=data,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": f'attachment; filename="{stem}_highlighted.docx"'},
            )

        data = export_highlighted_pdf(
            rec.filename, rec.original_text, rec.structured_blocks_json, rec.highlights_json, rec.analysis_json
        )
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{stem}_highlighted.pdf"'},
        )
