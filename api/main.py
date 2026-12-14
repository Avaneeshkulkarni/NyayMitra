"""FastAPI application entrypoint for NyayaMitra."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.auth import ensure_default_admin
from api.middleware import PIISafeLoggingMiddleware
from api.routes.admin import router as admin_router
from api.routes.auth import router as auth_router
from api.routes.calendar import router as calendar_router
from api.routes.chat import router as chat_router
from api.routes.compliance import router as compliance_router
from api.routes.contacts import router as contacts_router
from api.routes.documents import router as documents_router
from api.routes.health import router as health_router
from api.routes.matters import router as matters_router
from api.routes.schemes import router as schemes_router
from config.logging import configure_logging
from config.settings import get_settings
from db.session import init_db
from mcp_server.context import open_db_session
from mcp_server.security import RateLimitMiddleware


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    with open_db_session() as session:
        ensure_default_admin(session)
    yield


def create_app(*, rate_limit_per_minute: int | None = None) -> FastAPI:
    """Create and configure the NyayaMitra FastAPI backend."""
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="NyayaMitra API",
        version="0.1.0",
        description="Grounded Indian legal, case-law, scheme, and document analysis API. Informational only.",
        lifespan=_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(
        RateLimitMiddleware,
        requests_per_minute=rate_limit_per_minute or settings.rate_limit_per_minute,
    )
    app.add_middleware(PIISafeLoggingMiddleware)

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(admin_router)
    app.include_router(matters_router)
    app.include_router(calendar_router)
    app.include_router(contacts_router)
    app.include_router(chat_router)
    app.include_router(compliance_router)
    app.include_router(documents_router)
    app.include_router(schemes_router)

    return app


app = create_app()
