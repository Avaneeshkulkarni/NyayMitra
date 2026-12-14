"""OpenTelemetry and Langfuse observability with mandatory PII redaction."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import structlog
from opentelemetry import trace
from opentelemetry.trace import Tracer

from config.logging import pii_redaction_processor
from config.settings import get_settings

_LOGGER = structlog.get_logger("nyayamitra.trace")
_TRACER: Tracer | None = None


def get_tracer() -> Tracer:
    """Return configured OpenTelemetry tracer (no-op tracer when OTEL_ENABLED=false)."""
    global _TRACER
    if _TRACER is not None:
        return _TRACER

    settings = get_settings()
    if settings.otel_enabled:
        try:
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider

            provider = TracerProvider(resource=Resource.create({"service.name": "nyayamitra"}))
            trace.set_tracer_provider(provider)
        except ImportError:
            pass

    _TRACER = trace.get_tracer("nyayamitra")
    return _TRACER


def sanitize_trace_attributes(attrs: dict[str, Any]) -> dict[str, Any]:
    """Scrub PII and sensitive document/eligibility keys before exporting spans or traces."""
    scrubbed = pii_redaction_processor(None, "trace", attrs)
    clean: dict[str, Any] = {}
    for k, v in scrubbed.items():
        if isinstance(v, (str, int, float, bool)):
            clean[k] = v
        else:
            clean[k] = str(v)
    return clean


@contextmanager
def trace_span(
    name: str,
    attributes: dict[str, Any] | None = None,
) -> Iterator[dict[str, Any]]:
    """Create a PII-safe observability span (OpenTelemetry + optional Langfuse)."""
    safe_attrs = sanitize_trace_attributes(dict(attributes or {}))
    tracer = get_tracer()
    t0 = time.perf_counter()

    with tracer.start_as_current_span(name) as span:
        for key, val in safe_attrs.items():
            span.set_attribute(key, val)
        span_bag: dict[str, Any] = dict(safe_attrs)
        try:
            yield span_bag
        finally:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            span_bag["duration_ms"] = duration_ms
            span.set_attribute("duration_ms", duration_ms)

            settings = get_settings()
            if settings.langfuse_enabled and settings.langfuse_public_key and settings.langfuse_secret_key:
                try:
                    from langfuse import Langfuse

                    lf = Langfuse(
                        public_key=settings.langfuse_public_key,
                        secret_key=settings.langfuse_secret_key,
                        host=settings.langfuse_host,
                    )
                    lf.trace(name=name, metadata=sanitize_trace_attributes(span_bag))
                except Exception as exc:
                    _LOGGER.warning("langfuse_export_failed", error=str(exc))
