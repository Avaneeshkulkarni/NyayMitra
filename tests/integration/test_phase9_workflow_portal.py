"""Integration tests for Lawyer Onboarding, RBAC, Case Hub, Calendar, Multi-Compliance, and Redline Export."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver import MCPServer
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.main import create_app
from config.settings import get_settings
from db.models import Base
from ingestion.embedder import DeterministicHashEmbedder
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.seed_sample import seed_sample_corpus
from mcp_server.context import set_runtime_context
from mcp_server.server import build_mcp_server
from rag.llm.providers import MockGroundedLLMClient
from rag.pipeline import NyayaMitraPipeline
from rag.retrieval.reranker import LexicalOverlapReranker


@pytest.fixture()
def workflow_env(tmp_path: object) -> Iterator[tuple[TestClient, MCPServer]]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    embedder = DeterministicHashEmbedder(dim=1024)
    indexer = IncrementalIndexer(embedder=embedder)

    with Session(engine) as session:
        seed_sample_corpus(session, indexer=indexer, include_fixed_baseline=False)
        session.commit()

    @contextmanager
    def _session_provider() -> Iterator[Session]:
        with Session(engine) as s:
            try:
                yield s
                s.commit()
            except Exception:
                s.rollback()
                raise

    pipeline = NyayaMitraPipeline(
        embedder=embedder,
        reranker=LexicalOverlapReranker(),
        llm=MockGroundedLLMClient(),
    )
    set_runtime_context(session_provider=_session_provider, pipeline=pipeline)
    app = create_app(rate_limit_per_minute=120)
    client = TestClient(app)
    server = build_mcp_server()
    try:
        yield client, server
    finally:
        set_runtime_context(session_provider=None, pipeline=None)


def test_lawyer_onboarding_admin_rbac_and_case_workflow(
    workflow_env: tuple[TestClient, MCPServer],
) -> None:
    client, _ = workflow_env
    settings = get_settings()

    # 1. Register lawyer with Sanad upload -> Pending Admin Verification
    reg_res = client.post(
        "/auth/register",
        data={
            "full_name": "Adv. Priya Deshmukh",
            "bar_council_id": "MAH/4321/2020",
            "email": "priya.adv@example.in",
            "state_bar_council": "Bar Council of Maharashtra & Goa",
            "password": "StrongPassword123!",
        },
        files={"sanad_file": ("sanad.pdf", b"%PDF-1.4 sanad proof", "application/pdf")},
    )
    assert reg_res.status_code == 200
    lawyer_id = reg_res.json()["user"]["id"]
    assert reg_res.json()["user"]["verification_status"] == "pending"

    # 2. Pending lawyer cannot log in before Admin approval
    blocked_login = client.post(
        "/auth/login",
        json={"email": "priya.adv@example.in", "password": "StrongPassword123!"},
    )
    assert blocked_login.status_code == 403
    assert "Pending Admin Verification" in blocked_login.json()["detail"]

    # 3. Admin logs in, inspects queue, approves lawyer
    admin_login = client.post(
        "/auth/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["access_token"]

    queue = client.get(
        "/admin/lawyers?status=pending",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert queue.status_code == 200
    assert any(u["id"] == lawyer_id for u in queue.json()["lawyers"])

    approve = client.post(
        f"/admin/lawyers/{lawyer_id}/verify",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"decision": "approved"},
    )
    assert approve.status_code == 200
    assert approve.json()["verification_status"] == "approved"

    # 4. Approved lawyer logs in and cannot access admin endpoint
    lawyer_login = client.post(
        "/auth/login",
        json={"email": "priya.adv@example.in", "password": "StrongPassword123!"},
    )
    assert lawyer_login.status_code == 200
    lawyer_token = lawyer_login.json()["access_token"]
    assert lawyer_login.json()["user"]["verified_badge"] is True

    forbidden_admin = client.get(
        "/admin/lawyers",
        headers={"Authorization": f"Bearer {lawyer_token}"},
    )
    assert forbidden_admin.status_code == 403

    hdrs = {"Authorization": f"Bearer {lawyer_token}"}

    # 5. Automated WhatsApp intake -> creates Matter
    intake_res = client.post(
        "/matters/intake",
        headers=hdrs,
        json={
            "channel": "whatsapp",
            "sender": "Ramesh Kulkarni",
            "subject": "Urgent cheque bounce notice under NI Act Section 138",
            "message_body": "Urgent: Cheque of Rs. 2,50,000 from Horizon Builders Pvt. Ltd. dishonoured yesterday.",
        },
    )
    assert intake_res.status_code == 200
    matter_id = intake_res.json()["matter"]["id"]
    assert intake_res.json()["matter"]["priority"] == "high"
    assert intake_res.json()["matter"]["source_channel"] == "whatsapp"

    # 6. Upload case document + schedule urgent (<48h) hearing -> auto-drafted reminder email
    doc_res = client.post(
        f"/matters/{matter_id}/documents",
        headers=hdrs,
        data={
            "filename": "vendor_agreement.txt",
            "text_content": "1. Non-Compete: Employee shall not work for any competitor for 2 years after termination.",
        },
    )
    assert doc_res.status_code == 200
    assert doc_res.json()["document"]["analysis"]["overall_risk"] == "high"

    tomorrow_iso = (datetime.now(UTC) + timedelta(hours=24)).isoformat()
    ev_res = client.post(
        f"/matters/{matter_id}/events",
        headers=hdrs,
        json={
            "title": "NI Act 138 Filing Deadline",
            "event_type": "deadline",
            "event_date": tomorrow_iso,
            "court_or_location": "JMFC Court Pune",
        },
    )
    assert ev_res.status_code == 200
    assert "DEADLINE REMINDER" in ev_res.json()["event"]["auto_drafted_email"]

    # 7. Tasks, Parties, Strategy Notes, Compliance, Calendar, Dashboard, Support
    task_res = client.post(
        f"/matters/{matter_id}/tasks",
        headers=hdrs,
        json={"title": "Send statutory 15-day demand notice", "notes": "Verify bank return memo"},
    )
    assert task_res.status_code == 200
    task_id = task_res.json()["task"]["id"]
    assert client.patch(f"/matters/{matter_id}/tasks/{task_id}", headers=hdrs, json={"is_completed": True}).status_code == 200

    assert client.patch(
        f"/matters/{matter_id}",
        headers=hdrs,
        json={"own_party": "Ramesh Kulkarni", "opposition_party": "Horizon Builders Pvt. Ltd.", "strategy_notes": "Serve demand notice within 30 days under Sec 138(b)."},
    ).status_code == 200

    comp_res = client.post(
        f"/matters/{matter_id}/compliance",
        headers=hdrs,
        json={"frameworks": ["DPDP Act", "Labour Laws"]},
    )
    assert comp_res.status_code == 200
    assert comp_res.json()["non_compliance_issue_count"] >= 1

    detail = client.get(f"/matters/{matter_id}", headers=hdrs).json()
    assert len(detail["documents"]) == 1
    assert len(detail["events"]) == 1
    assert len(detail["timeline"]) >= 4

    cal = client.get("/matters/calendar/all", headers=hdrs).json()
    assert cal["events"][0]["is_urgent_deadline"] is True

    dash = client.get("/matters/dashboard", headers=hdrs).json()
    assert dash["metrics"]["active_matters"] == 1
    assert dash["metrics"]["upcoming_deadlines"] == 1
    assert len(dash["recent_documents"]) == 1

    assert client.get("/auth/faqs").status_code == 200
    assert client.post("/auth/support", headers=hdrs, json={"subject": "Help", "message": "Need e-filing tip"}).status_code == 200


def test_multi_sector_compliance_and_redline_pdf_docx_export(
    workflow_env: tuple[TestClient, MCPServer],
) -> None:
    client, _ = workflow_env
    contract = """
    1. Non-Compete: Employee agrees not to work in any competing business for 2 years after termination.
    2. Consent: User grants irrevocable consent to process personal data.
    3. Indemnity: Vendor shall indemnify Client for unlimited all losses whatsoever without cap.
    """

    comp_res = client.post(
        "/documents/compliance-multi",
        json={"document": contract, "frameworks": ["DPDP Act", "Labour Laws"]},
    )
    assert comp_res.status_code == 200
    comp_data = comp_res.json()
    assert comp_data["non_compliance_issue_count"] >= 2
    priorities = {i["risk_priority"] for i in comp_data["issues"]}
    assert "Critical" in priorities

    red_res = client.post("/documents/redline", json={"document": contract})
    assert red_res.status_code == 200
    assert red_res.json()["flagged_count"] >= 2

    pdf_res = client.post(
        "/documents/export",
        json={
            "title": "Sample Employment Contract",
            "document": contract,
            "manual_revisions": {"C1": "Custom revised non-compete limited to active employment."},
            "export_format": "pdf",
        },
    )
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-1.4")

    docx_res = client.post(
        "/documents/export",
        json={
            "title": "Sample Employment Contract",
            "document": contract,
            "export_format": "docx",
        },
    )
    assert docx_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(docx_res.content)) as zf:
        assert "word/document.xml" in zf.namelist()
        xml = zf.read("word/document.xml").decode("utf-8")
        assert "Section 27 of the Indian Contract Act" in xml


async def test_mcp_workflow_tools(workflow_env: tuple[TestClient, MCPServer]) -> None:
    _, server = workflow_env
    intake = await server.call_tool(
        "ingest_communication_intake",
        {
            "channel": "email",
            "sender": "Ananya Iyer",
            "subject": "Urgent: Termination notice dispute",
            "message_body": "My employer Acme India Pvt. Ltd. terminated me without notice and cited DPDP Act 2023.",
        },
    )
    data = json.loads(intake.content[0].text)  # type: ignore[union-attr]
    assert data["priority"] == "high"
    assert "Acme India" in " ".join(data["extracted_entities"]["parties"])

    rem = await server.call_tool(
        "draft_deadline_reminder_email",
        {
            "matter_title": "Iyer v. Acme",
            "event_title": "Labour Commissioner Hearing",
            "event_date": "2026-12-14",
            "court_or_location": "Mumbai Labour Court",
        },
    )
    rem_data = json.loads(rem.content[0].text)  # type: ignore[union-attr]
    assert "DEADLINE REMINDER" in rem_data["subject"]
    assert "Mumbai Labour Court" in rem_data["body"]
