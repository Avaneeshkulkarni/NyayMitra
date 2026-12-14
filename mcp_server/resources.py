"""MCP Resource handlers for law://{act}/{section} and scheme://{scheme_id}."""

from __future__ import annotations

import json

from mcp_server.tools.schemes import get_application_steps
from mcp_server.tools.statutes import get_section


def read_law_resource(act: str, section: str) -> str:
    """Expose statutory Act & Section as an MCP resource."""
    data = get_section(act=act, section_number=section)
    return json.dumps(data, indent=2, ensure_ascii=False)


def read_scheme_resource(scheme_id: str) -> str:
    """Expose government scheme record as an MCP resource."""
    data = get_application_steps(scheme_id=scheme_id)
    return json.dumps(data, indent=2, ensure_ascii=False)
