"""MCP tool modules for NyayaMitra."""

from mcp_server.tools.caselaw import (
    build_citation_graph,
    find_case_law,
    find_similar_cases,
    summarize_judgment,
)
from mcp_server.tools.documents import (
    analyze_contract,
    check_compliance,
    compare_documents,
    detect_contradictions,
    extract_entities,
)
from mcp_server.tools.schemes import (
    check_scheme_eligibility,
    find_schemes,
    get_application_steps,
)
from mcp_server.tools.statutes import (
    compare_old_new_law,
    explain_in_simple_language,
    get_section,
    search_statutes,
)
from mcp_server.tools.utilities import (
    calculate_limitation_period,
    draft_consumer_complaint,
    draft_legal_notice,
    draft_rti_application,
    find_legal_aid,
    verify_citation,
)
from mcp_server.tools.workflow import (
    draft_deadline_reminder_email,
    ingest_communication_intake,
)

__all__ = [
    "analyze_contract",
    "build_citation_graph",
    "calculate_limitation_period",
    "check_compliance",
    "check_scheme_eligibility",
    "compare_documents",
    "compare_old_new_law",
    "detect_contradictions",
    "draft_consumer_complaint",
    "draft_deadline_reminder_email",
    "draft_legal_notice",
    "draft_rti_application",
    "explain_in_simple_language",
    "extract_entities",
    "find_case_law",
    "find_legal_aid",
    "find_schemes",
    "find_similar_cases",
    "get_application_steps",
    "get_section",
    "ingest_communication_intake",
    "search_statutes",
    "summarize_judgment",
    "verify_citation",
]
