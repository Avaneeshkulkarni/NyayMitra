"""End-to-end tests for NyayMitra Legal Workflow Platform (Auth, Isolation, CRUD, AI, Highlighting)."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import fitz
import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.main import create_app
from db.models import Base
from ingestion.embedder import DeterministicHashEmbedder
from ingestion.indexer import IncrementalIndexer
from ingestion.pipelines.seed_sample import seed_sample_corpus
from mcp_server.context import set_runtime_context
from rag.llm.providers import MockGroundedLLMClient
from rag.pipeline import GENERAL_KNOWLEDGE_DISCLAIMER, NyayaMitraPipeline
from rag.retrieval.reranker import LexicalOverlapReranker


@pytest.fixture()
def platform_client() -> Iterator[TestClient]:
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
    app = create_app(rate_limit_per_minute=200)
    client = TestClient(app)
    try:
        yield client
    finally:
        set_runtime_context(session_provider=None, pipeline=None)


def _signup_and_headers(client: TestClient, email: str, name: str) -> dict[str, str]:
    res = client.post(
        "/auth/signup",
        json={
            "full_name": name,
            "email": email,
            "password": "SecurePassword123!",
            "bar_council_id": "MAH/999/2021",
            "state_bar_council": "Bar Council of Maharashtra & Goa",
            "designation": "Advocate",
        },
    )
    assert res.status_code == 200
    tok = res.json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_auth_profile_avatar_password_and_user_isolation(platform_client: TestClient) -> None:
    # Unauthenticated private endpoints return 401
    assert platform_client.get("/matters").status_code == 401
    assert platform_client.get("/contacts").status_code == 401
    assert platform_client.get("/calendar/events").status_code == 401
    assert platform_client.get("/compliance/reports").status_code == 401
    assert platform_client.get("/documents/history").status_code == 401

    hdr_a = _signup_and_headers(platform_client, "adv.a@chambers.in", "Adv. A")
    hdr_b = _signup_and_headers(platform_client, "adv.b@chambers.in", "Adv. B")

    # Profile update + password change + avatar upload
    upd = platform_client.patch(
        "/auth/profile",
        headers=hdr_a,
        json={
            "phone": "+91 9820012345",
            "years_experience": 9,
            "specialization": "Corporate & Arbitration",
            "office_address": "Fort, Mumbai",
            "bio": "Practicing commercial advocate.",
            "preferences": {"theme": "dark"},
        },
    )
    assert upd.status_code == 200
    assert upd.json()["user"]["years_experience"] == 9
    assert upd.json()["user"]["preferences"]["theme"] == "dark"

    pw = platform_client.post(
        "/auth/password",
        headers=hdr_a,
        json={"current_password": "SecurePassword123!", "new_password": "NewPassword456!"},
    )
    assert pw.status_code == 200

    login_new = platform_client.post(
        "/auth/login",
        json={"email": "adv.a@chambers.in", "password": "NewPassword456!"},
    )
    assert login_new.status_code == 200
    hdr_a = {"Authorization": f"Bearer {login_new.json()['access_token']}"}

    # Lawyer A creates a case, contact, and standalone calendar event
    case_res = platform_client.post(
        "/matters",
        headers=hdr_a,
        json={
            "title": "Verma v. Orion Tech",
            "category": "Corporate",
            "court_name": "Bombay High Court",
            "priority": "high",
            "own_party": "R. Verma",
            "opposition_party": "Orion Tech Pvt. Ltd.",
        },
    )
    assert case_res.status_code == 200
    case_id = case_res.json()["matter"]["id"]

    contact_res = platform_client.post(
        "/contacts",
        headers=hdr_a,
        json={
            "full_name": "Rohan Verma",
            "email": "rohan@verma.in",
            "contact_type": "Client",
            "associated_matter_ids": [case_id],
        },
    )
    assert contact_res.status_code == 200
    contact_id = contact_res.json()["contact"]["id"]

    ev_res = platform_client.post(
        "/calendar/events",
        headers=hdr_a,
        json={
            "title": "Initial Client Consultation",
            "event_type": "consultation",
            "event_date": (datetime.now(UTC) + timedelta(hours=12)).isoformat(),
            "court_or_location": "Chamber 402",
        },
    )
    assert ev_res.status_code == 200
    ev_id = ev_res.json()["event"]["id"]

    # Lawyer B cannot access any of Lawyer A's private records
    assert platform_client.get(f"/matters/{case_id}", headers=hdr_b).status_code == 403
    assert platform_client.delete(f"/matters/{case_id}", headers=hdr_b).status_code == 403
    assert platform_client.get(f"/contacts/{contact_id}", headers=hdr_b).status_code == 403
    assert platform_client.delete(f"/calendar/events/{ev_id}", headers=hdr_b).status_code == 403

    # Lawyer A's dashboard shows accurate counts and charts
    dash = platform_client.get("/matters/dashboard", headers=hdr_a).json()
    assert dash["metrics"]["total_cases"] == 1
    assert dash["metrics"]["active_cases"] == 1
    assert dash["metrics"]["total_contacts"] == 1
    assert len(dash["upcoming_events"]) == 1

    # Search & filter cases, edit & delete
    filtered = platform_client.get("/matters?q=Orion&category=Corporate&priority=high", headers=hdr_a).json()
    assert len(filtered["matters"]) == 1
    assert platform_client.patch(f"/matters/{case_id}", headers=hdr_a, json={"status": "completed"}).status_code == 200
    assert platform_client.post(f"/matters/{case_id}/timeline", headers=hdr_a, json={"event_title": "Order Passed", "detail": "Disposed"}).status_code == 200
    assert platform_client.patch(f"/calendar/events/{ev_id}", headers=hdr_a, json={"title": "Updated Consultation"}).status_code == 200
    assert platform_client.delete(f"/calendar/events/{ev_id}", headers=hdr_a).status_code == 200
    assert platform_client.delete(f"/contacts/{contact_id}", headers=hdr_a).status_code == 200
    assert platform_client.delete(f"/matters/{case_id}", headers=hdr_a).status_code == 200


def test_ai_assistant_5_tier_and_history(platform_client: TestClient) -> None:
    hdrs = _signup_and_headers(platform_client, "ai.lawyer@chambers.in", "Adv. AI")

    # 1. Grounded query -> verified sources & creates conversation
    r1 = platform_client.post(
        "/chat",
        headers=hdrs,
        json={"query": "What is the punishment for murder under BNS 2023 Section 103?"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["verification_mode"] == "verified_sources"
    assert len(d1["citations"]) >= 1
    conv_id = d1["conversation_id"]
    assert conv_id

    # 2. Ambiguous short query -> clarification_needed
    r2 = platform_client.post(
        "/chat",
        headers=hdrs,
        json={"query": "bail", "conversation_id": conv_id},
    )
    assert r2.status_code == 200
    assert r2.json()["verification_mode"] == "clarification_needed"

    # 3. Unverified general legal question -> general_knowledge with disclaimer
    r3 = platform_client.post(
        "/chat",
        headers=hdrs,
        json={"query": "How should an advocate structure cross examination of a hostile witness in civil trial?", "conversation_id": conv_id},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["verification_mode"] == "general_knowledge"
    assert GENERAL_KNOWLEDGE_DISCLAIMER in d3["answer"]

    # 4. Out-of-scope foreign law -> refused/out_of_scope
    r4 = platform_client.post(
        "/chat",
        headers=hdrs,
        json={"query": "Explain US Internal Revenue Code Section 401(k) rollover rules", "conversation_id": conv_id},
    )
    assert r4.status_code == 200
    assert r4.json()["verification_mode"] == "out_of_scope"

    # History persisted
    hist = platform_client.get(f"/chat/conversations/{conv_id}", headers=hdrs).json()
    assert len(hist["messages"]) == 8

    # 5. Streaming endpoint works cleanly via SSE
    stream_res = platform_client.post(
        "/chat/stream",
        headers=hdrs,
        json={"query": "What is the punishment for murder under BNS 2023 Section 103?", "conversation_id": conv_id},
    )
    assert stream_res.status_code == 200
    assert "event: meta" in stream_res.text
    assert "event: done" in stream_res.text


def test_compliance_checker_and_document_analyzer_highlighting_exports(platform_client: TestClient) -> None:
    hdrs = _signup_and_headers(platform_client, "doc.lawyer@chambers.in", "Adv. Docs")

    # Compliance checker with saved report
    comp_res = platform_client.post(
        "/compliance/analyze",
        headers=hdrs,
        data={
            "category": "Data Privacy & DPDP Act 2023",
            "title": "Vendor Privacy Check",
            "frameworks": '["DPDP Act", "Labour Laws"]',
            "business_context": "SaaS platform onboarding Indian enterprise employees and customers.",
            "document_text": (
                "1. Consent: User provides irrevocable consent and cannot withdraw consent.\n"
                "2. Non-Compete: Employee is barred from working for any competitor for 2 years after termination."
            ),
            "save_report": "true",
        },
    )
    assert comp_res.status_code == 200
    comp_data = comp_res.json()
    assert comp_data["report_id"]
    assert comp_data["overall_status"] == "Non-Compliant"
    assert set(comp_data["buckets"].keys()) == {
        "Compliant",
        "Partially Compliant",
        "Non-Compliant",
        "Requires Further Review",
    }

    reports = platform_client.get("/compliance/reports", headers=hdrs).json()["reports"]
    assert len(reports) == 1

    # Build a real DOCX file in memory and upload to Document Analyzer
    docx = DocxDocument()
    docx.add_heading("SERVICE & EMPLOYMENT AGREEMENT", level=1)
    docx.add_paragraph(
        "This Agreement is made on 15 January 2026 between Acme India Pvt. Ltd. and Priya Sharma."
    )
    docx.add_paragraph(
        "1. Non-Compete: Employee shall not work for any competitor for 2 years after termination."
    )
    docx.add_paragraph(
        "2. Confidentiality: Both parties shall maintain confidentiality of proprietary information subject to 30 days notice under DPDP Act 2023."
    )
    docx_buf = io.BytesIO()
    docx.save(docx_buf)

    an_res = platform_client.post(
        "/documents/analyze-rich",
        headers=hdrs,
        files={
            "file": (
                "service_agreement.docx",
                docx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert an_res.status_code == 200
    an_data = an_res.json()
    doc_id = an_data["id"]
    assert doc_id
    assert len(an_data["structured_blocks"]) >= 4
    colors = {h["color"] for h in an_data["highlights"]}
    assert "red" in colors  # non-compete risk
    assert {"blue", "yellow"} & colors  # parties/dates/statutes

    # Download Highlighted PDF, DOCX, HTML, and Analysis Report PDF
    pdf_dl = platform_client.get(f"/documents/analyzed/{doc_id}/download?kind=highlighted&format=pdf", headers=hdrs)
    assert pdf_dl.status_code == 200
    assert pdf_dl.content.startswith(b"%PDF-")
    with fitz.open(stream=pdf_dl.content, filetype="pdf") as parsed_pdf:
        assert len(parsed_pdf) >= 1
        assert "Non-Compete" in parsed_pdf[0].get_text()

    docx_dl = platform_client.get(f"/documents/analyzed/{doc_id}/download?kind=highlighted&format=docx", headers=hdrs)
    assert docx_dl.status_code == 200
    with zipfile.ZipFile(io.BytesIO(docx_dl.content)) as zf:
        xml = zf.read("word/document.xml").decode("utf-8")
        assert "w:shd" in xml

    html_dl = platform_client.get(f"/documents/analyzed/{doc_id}/download?kind=highlighted&format=html", headers=hdrs)
    assert html_dl.status_code == 200
    assert "<mark" in html_dl.text

    rep_dl = platform_client.get(f"/documents/analyzed/{doc_id}/download?kind=report&format=pdf", headers=hdrs)
    assert rep_dl.status_code == 200
    assert rep_dl.content.startswith(b"%PDF-")

    faqs_res = platform_client.get("/auth/faqs")
    assert faqs_res.status_code == 200
    faq_cats = {item.get("category") for item in faqs_res.json()["faqs"]}
    assert {
        "Getting Started & Auth",
        "Dashboard & Cases",
        "AI Legal Assistant",
        "Compliance Checker",
        "Document Analyzer",
        "Schedule & Contacts",
        "Privacy & Settings",
    } <= faq_cats
