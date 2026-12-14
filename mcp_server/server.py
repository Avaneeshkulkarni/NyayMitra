"""NyayaMitra MCPServer entrypoint supporting stdio and streamable-http transports."""

from __future__ import annotations

import argparse

import uvicorn
from mcp.server.mcpserver import MCPServer
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from config.logging import configure_logging
from config.settings import get_settings
from mcp_server.prompts import (
    am_i_eligible_prompt,
    explain_my_rights_prompt,
    review_this_contract_prompt,
)
from mcp_server.resources import read_law_resource, read_scheme_resource
from mcp_server.security import APIKeyAuthMiddleware, RateLimitMiddleware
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


def build_mcp_server() -> MCPServer:
    """Create and configure the NyayaMitra MCPServer with tools, resources, and prompts."""
    server = MCPServer(
        name="NyayaMitra",
        title="NyayaMitra Indian Legal & Scheme Assistant",
        description=(
            "Grounded RAG MCP server for Indian statutes (Constitution, BNS, BNSS, BSA, DPDP), "
            "case law, government schemes, and legal document analysis. Informational only."
        ),
        version="0.1.0",
    )

    # Phase 4 Statute tools
    server.tool()(search_statutes)
    server.tool()(get_section)
    server.tool()(compare_old_new_law)
    server.tool()(explain_in_simple_language)

    # Phase 4 Scheme tools
    server.tool()(find_schemes)
    server.tool()(check_scheme_eligibility)
    server.tool()(get_application_steps)

    # Phase 5 Case-law tools
    server.tool()(find_case_law)
    server.tool()(summarize_judgment)
    server.tool()(find_similar_cases)
    server.tool()(build_citation_graph)

    # Phase 6 & 7 Document analysis & practical utility tools
    server.tool()(analyze_contract)
    server.tool()(check_compliance)
    server.tool()(extract_entities)
    server.tool()(compare_documents)
    server.tool()(detect_contradictions)
    server.tool()(verify_citation)
    server.tool()(calculate_limitation_period)
    server.tool()(draft_legal_notice)
    server.tool()(draft_rti_application)
    server.tool()(draft_consumer_complaint)
    server.tool()(find_legal_aid)
    server.tool()(ingest_communication_intake)
    server.tool()(draft_deadline_reminder_email)

    # Resources
    server.resource("law://{act}/{section}")(read_law_resource)
    server.resource("scheme://{scheme_id}")(read_scheme_resource)

    # Prompts
    server.prompt(name="explain_my_rights")(explain_my_rights_prompt)
    server.prompt(name="review_this_contract")(review_this_contract_prompt)
    server.prompt(name="am_i_eligible")(am_i_eligible_prompt)

    return server


mcp = build_mcp_server()


def create_http_app(
    *,
    api_key: str | None = None,
    rate_limit_per_minute: int | None = None,
) -> Starlette:
    """Build Starlette streamable-http ASGI app with API-key auth and rate limiting."""
    settings = get_settings()
    active_key = api_key if api_key is not None else settings.mcp_api_key
    active_limit = (
        rate_limit_per_minute
        if rate_limit_per_minute is not None
        else settings.rate_limit_per_minute
    )

    app = mcp.streamable_http_app(streamable_http_path="/mcp")

    async def health(_request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "nyayamitra-mcp"})

    app.routes.append(Route("/health", health, methods=["GET"]))
    app.add_middleware(RateLimitMiddleware, requests_per_minute=active_limit)
    app.add_middleware(APIKeyAuthMiddleware, api_key=active_key, exempt_paths={"/health"})
    return app


def main() -> None:
    """Run MCP server via stdio or streamable-http."""
    settings = get_settings()
    configure_logging(settings.log_level)

    parser = argparse.ArgumentParser(description="NyayaMitra MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=settings.mcp_transport,
    )
    parser.add_argument("--host", default=settings.mcp_host)
    parser.add_argument("--port", type=int, default=settings.mcp_port)
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        app = create_http_app()
        uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
