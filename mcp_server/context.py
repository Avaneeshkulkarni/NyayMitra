"""Shared runtime context (DB session factory and RAG pipeline) for MCP server tools."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

from sqlalchemy.orm import Session

from db.session import get_session
from rag.pipeline import NyayaMitraPipeline

SessionProvider = Callable[[], AbstractContextManager[Session]]

_session_provider: SessionProvider | None = None
_pipeline: NyayaMitraPipeline | None = None


def set_runtime_context(
    *,
    session_provider: SessionProvider | None = None,
    pipeline: NyayaMitraPipeline | None = None,
) -> None:
    """Override session provider or pipeline (used in tests and custom runners)."""
    global _session_provider, _pipeline
    _session_provider = session_provider
    _pipeline = pipeline


def get_pipeline() -> NyayaMitraPipeline:
    """Return shared lazy-initialized NyayaMitraPipeline."""
    global _pipeline
    if _pipeline is None:
        _pipeline = NyayaMitraPipeline()
    return _pipeline


@contextmanager
def open_db_session() -> Iterator[Session]:
    """Open a DB session using the configured or default provider."""
    if _session_provider is not None:
        with _session_provider() as session:
            yield session
    else:
        with get_session() as session:
            yield session
