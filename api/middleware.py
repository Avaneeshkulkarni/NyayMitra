"""PII-safe FastAPI request logging middleware (never logs bodies, eligibility inputs, or docs)."""

from __future__ import annotations

import time

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

_LOGGER = structlog.get_logger("nyayamitra.api")


class PIISafeLoggingMiddleware(BaseHTTPMiddleware):
    """Log HTTP method, path, status code, and duration without reading or logging bodies."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        t0 = time.perf_counter()
        response = await call_next(request)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        _LOGGER.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            latency_ms=latency_ms,
        )
        return response
