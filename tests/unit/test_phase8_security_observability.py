"""Phase 8 tests: observability PII redaction, security hardening, and MCP tool audit."""

from __future__ import annotations

import logging
from io import StringIO

from fastapi.testclient import TestClient

from api.main import create_app
from config.observability import sanitize_trace_attributes, trace_span
from mcp_server.server import build_mcp_server


def test_observability_span_redacts_pii_and_sensitive_keys() -> None:
    attrs = sanitize_trace_attributes(
        {
            "query": "Call 9876543210 or email citizen@example.com about PAN ABCDE1234F",
            "document": "Confidential employment agreement body",
            "income": 350000,
            "aadhaar": "1234 5678 9012",
            "mode": "hybrid_rerank",
        }
    )
    assert attrs["document"] == "[REDACTED]"
    assert attrs["income"] == "[REDACTED]"
    assert attrs["aadhaar"] == "[REDACTED]"
    assert "9876543210" not in str(attrs["query"])
    assert "citizen@example.com" not in str(attrs["query"])
    assert "ABCDE1234F" not in str(attrs["query"])
    assert attrs["mode"] == "hybrid_rerank"

    with trace_span("test.span", {"document": "secret", "step": "retrieve"}) as bag:
        assert bag["document"] == "[REDACTED]"
        assert bag["step"] == "retrieve"


def test_api_logging_never_leaks_document_or_eligibility_bodies() -> None:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    try:
        app = create_app(rate_limit_per_minute=30)
        client = TestClient(app)
        secret_doc = "CONFIDENTIAL_DOC_TOKEN_XYZ_9876543210_ABCDE1234F"
        resp = client.post(
            "/documents/analyze",
            json={"document": f"1. Indemnity: {secret_doc}", "mode": "contract"},
        )
        assert resp.status_code == 200
        log_output = stream.getvalue()
        assert "CONFIDENTIAL_DOC_TOKEN_XYZ" not in log_output
        assert "9876543210" not in log_output
    finally:
        root_logger.removeHandler(handler)


async def test_all_22_mcp_tools_registered_with_docstrings() -> None:
    server = build_mcp_server()
    tools = await server.list_tools()
    expected_tools = {
        # Statutes (4)
        "search_statutes",
        "get_section",
        "compare_old_new_law",
        "explain_in_simple_language",
        # Case law (4)
        "find_case_law",
        "summarize_judgment",
        "find_similar_cases",
        "build_citation_graph",
        # Schemes (3)
        "find_schemes",
        "check_scheme_eligibility",
        "get_application_steps",
        # Documents (5)
        "analyze_contract",
        "check_compliance",
        "extract_entities",
        "compare_documents",
        "detect_contradictions",
        # Utilities (5 + verify_citation = 6)
        "calculate_limitation_period",
        "draft_legal_notice",
        "draft_rti_application",
        "draft_consumer_complaint",
        "find_legal_aid",
        "verify_citation",
        # Workflow (2)
        "ingest_communication_intake",
        "draft_deadline_reminder_email",
    }
    registered_names = {t.name for t in tools}
    assert expected_tools == registered_names
    for tool in tools:
        assert tool.description and len(tool.description.strip()) > 15
