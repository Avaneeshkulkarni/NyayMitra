"""API-key authentication and sliding-window rate limiting middleware for HTTP MCP transport."""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response


class APIKeyAuthMiddleware(BaseHTTPMiddleware):
    """Require X-API-Key or Bearer token on HTTP MCP endpoints."""

    def __init__(self, app: Any, *, api_key: str, exempt_paths: set[str] | None = None) -> None:
        super().__init__(app)
        self.api_key = api_key
        self.exempt_paths = exempt_paths or {"/health"}

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in self.exempt_paths:
            return await call_next(request)

        header_key = request.headers.get("x-api-key", "")
        auth_header = request.headers.get("authorization", "")
        bearer_key = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        provided = header_key or bearer_key

        if not provided or not hmac.compare_digest(provided, self.api_key):
            return JSONResponse(
                {"error": "Unauthorized: invalid or missing API key"},
                status_code=401,
            )
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-client IP sliding-window rate limiter (requests per 60 seconds)."""

    def __init__(self, app: Any, *, requests_per_minute: int = 60) -> None:
        super().__init__(app)
        self.requests_per_minute = max(1, requests_per_minute)
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window_start = now - 60.0
        bucket = self._hits[client_ip]
        while bucket and bucket[0] < window_start:
            bucket.popleft()

        if len(bucket) >= self.requests_per_minute:
            return JSONResponse(
                {"error": "Rate limit exceeded. Try again shortly."},
                status_code=429,
                headers={"Retry-After": "60"},
            )

        bucket.append(now)
        return await call_next(request)
