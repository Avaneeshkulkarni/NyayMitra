"""Live official-domain search fallback via Gemini Google Search Grounding."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from config.settings import Settings, get_settings
from rag.llm.base import estimate_cost_usd
from rag.retrieval.types import RetrievedChunk
from rag.verification.safety import sanitize_untrusted_text

_LIVE_HTTP_CLIENT = httpx.Client(
    timeout=12.0,
    limits=httpx.Limits(max_keepalive_connections=6, max_connections=12),
)

ALLOWED_DOMAIN_SUFFIXES: tuple[str, ...] = (
    ".gov.in",
    ".nic.in",
)
ALLOWED_EXACT_HOSTS: frozenset[str] = frozenset(
    {
        "indian-supreme-court-judgments.s3.amazonaws.com",
        "indian-high-court-judgments.s3.amazonaws.com",
        "sansad.in",
        "loksabha.nic.in",
        "rajyasabha.nic.in",
    }
)
_OFFICIAL_TITLE_HINTS = (
    "indiacode.nic.in",
    "sci.gov.in",
    "ecourts.gov.in",
    "myscheme.gov.in",
    "nalsa.gov.in",
    "legislative.gov.in",
    "egazette.gov.in",
    "gov.in",
    "nic.in",
    "india code",
    "supreme court of india",
    "myscheme",
)

_GROUNDING_SYSTEM_PROMPT = """You are NyayaMitra's live official-source fallback retriever.

STRICT RULES:
1. Search and cite ONLY official Indian government, legislative, and court sources (such as indiacode.nic.in, sci.gov.in, ecourts.gov.in, myscheme.gov.in, nalsa.gov.in, legislative.gov.in, egazette.gov.in, and .gov.in / .nic.in portals).
2. Cite exact Act names, section/article numbers, or Supreme Court / High Court case citations inline in square brackets, e.g. [Indian Contract Act, 1872, Section 73] or [2024 INSC 113].
3. NEVER issue verdicts or predict court outcomes.
4. If the query asks about foreign law (e.g., US, UK, Canada) or if no official Indian legal/scheme source supports an answer, reply exactly: "Insufficient information in official Indian sources to answer this question."
"""


def is_official_indian_source(uri: str, title: str = "") -> bool:
    """Return True if the URI host or grounding title belongs to an official Indian government/court domain."""
    parsed = urlparse(uri.strip())
    host = (parsed.hostname or "").lower()
    if host in ALLOWED_EXACT_HOSTS or any(host.endswith(sfx) for sfx in ALLOWED_DOMAIN_SUFFIXES):
        return True

    # Gemini Search Grounding frequently wraps verified URLs behind vertexaisearch redirect links
    if host == "vertexaisearch.cloud.google.com":
        title_low = title.lower()
        return any(hint in title_low for hint in _OFFICIAL_TITLE_HINTS)

    return False


@dataclass(slots=True)
class LiveFallbackResult:
    """Result returned by live official-domain search fallback."""

    used_fallback: bool
    answer_text: str
    chunks: list[RetrievedChunk] = field(default_factory=list)
    official_urls: list[dict[str, str]] = field(default_factory=list)
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    provider: str = "gemini"
    model: str = ""


class BaseLiveFallback(Protocol):
    """Protocol for live official-domain search fallback providers."""

    def search_and_answer(
        self,
        query: str,
        *,
        output_language: str = "en",
    ) -> LiveFallbackResult:
        """Query live official sources and return grounded answer + provenance chunks."""
        ...


class GeminiLiveOfficialFallback:
    """Queries Gemini Google Search Grounding restricted to official Indian .gov.in / .nic.in domains."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3-flash-preview",
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self._http = http_client

    def search_and_answer(
        self,
        query: str,
        *,
        output_language: str = "en",
    ) -> LiveFallbackResult:
        if not self.api_key:
            return LiveFallbackResult(used_fallback=False, answer_text="")

        lang_label = {"en": "English", "hi": "Hindi", "mr": "Marathi"}.get(
            output_language, "English"
        )
        safe_query = sanitize_untrusted_text(query)
        user_prompt = (
            f"Answer in {lang_label} using ONLY official Indian government/court sources "
            f"(site:indiacode.nic.in OR site:sci.gov.in OR site:ecourts.gov.in OR "
            f"site:myscheme.gov.in OR site:nalsa.gov.in OR site:gov.in OR site:nic.in).\n"
            f"Question: {safe_query}"
        )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": _GROUNDING_SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 1024,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }

        t0 = time.perf_counter()
        client = self._http
        resp: httpx.Response | None = None
        used_model = self.model
        if client is not None:
            resp = client.post(
                url,
                headers={"x-goog-api-key": self.api_key},
                json=payload,
                timeout=15.0,
            )
            resp.raise_for_status()
        else:
            cand_url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{self.model}:generateContent"
            )
            try:
                resp = _LIVE_HTTP_CLIENT.post(
                    cand_url,
                    headers={"x-goog-api-key": self.api_key},
                    json=payload,
                    timeout=12.0,
                )
                if resp.status_code == 400:
                    payload["generationConfig"].pop("thinkingConfig", None)
                    resp = _LIVE_HTTP_CLIENT.post(
                        cand_url,
                        headers={"x-goog-api-key": self.api_key},
                        json=payload,
                        timeout=12.0,
                    )
            except Exception:
                resp = None
            if resp is None or resp.status_code != 200:
                return LiveFallbackResult(
                    used_fallback=False,
                    answer_text="",
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                    model=used_model,
                )
        data = resp.json()
        latency_ms = (time.perf_counter() - t0) * 1000.0

        candidates = data.get("candidates") or []
        if not candidates:
            return LiveFallbackResult(used_fallback=False, answer_text="", latency_ms=latency_ms)

        cand = candidates[0]
        parts = cand.get("content", {}).get("parts", [])
        answer_text = "".join(p.get("text", "") for p in parts).strip()

        grounding = cand.get("groundingMetadata") or {}
        raw_chunks = grounding.get("groundingChunks") or []
        supports = grounding.get("groundingSupports") or []

        today_iso = datetime.now(UTC).date().isoformat()
        official_urls: list[dict[str, str]] = []
        retrieved_chunks: list[RetrievedChunk] = []

        # Collect official-domain grounding chunks
        official_indices: set[int] = set()
        for idx, g_chunk in enumerate(raw_chunks):
            web = g_chunk.get("web") or {}
            uri = str(web.get("uri") or "")
            title = str(web.get("title") or "Official Indian Source")
            if uri and is_official_indian_source(uri, title):
                official_indices.add(idx)
                official_urls.append({"title": title, "url": uri})

        # Extract grounded text segments mapped to official indices
        support_snippets: list[str] = []
        for sup in supports:
            indices = set(sup.get("groundingChunkIndices") or [])
            if indices & official_indices:
                seg_text = str((sup.get("segment") or {}).get("text") or "").strip()
                if seg_text:
                    support_snippets.append(seg_text)

        if not official_urls:
            return LiveFallbackResult(
                used_fallback=False,
                answer_text="",
                latency_ms=latency_ms,
                model=self.model,
            )

        if "insufficient information" in answer_text.lower():
            return LiveFallbackResult(
                used_fallback=False,
                answer_text=answer_text,
                latency_ms=latency_ms,
                model=self.model,
            )

        # Normalize inline citations from answer_text into chunk citation_label metadata
        bracket_cits = re.findall(r"\[([^\[\]\n]{4,120})\]", answer_text)
        combined_support = "\n".join(support_snippets) if support_snippets else answer_text

        for i, src in enumerate(official_urls[:5]):
            cit_label = bracket_cits[i] if i < len(bracket_cits) else src["title"]
            retrieved_chunks.append(
                RetrievedChunk(
                    chunk_id=f"live-{i}",
                    document_id=f"live-doc-{i}",
                    doc_type="live_web",
                    citation_label=cit_label,
                    section_ref=None,
                    heading=src["title"],
                    content=sanitize_untrusted_text(combined_support[:1200]),
                    language=output_language,
                    metadata={"url": src["url"], "live_fallback": True},
                    source_name=f"Live Official Web ({src['title']})",
                    last_fetched=today_iso,
                    rerank_score=0.75,
                )
            )

        usage = data.get("usageMetadata") or {}
        in_tok = int(usage.get("promptTokenCount") or 0)
        out_tok = int(usage.get("candidatesTokenCount") or 0)
        cost = estimate_cost_usd("gemini", in_tok, out_tok)

        return LiveFallbackResult(
            used_fallback=True,
            answer_text=answer_text,
            chunks=retrieved_chunks,
            official_urls=official_urls,
            latency_ms=latency_ms,
            estimated_cost_usd=cost,
            provider="gemini",
            model=self.model,
        )


def get_live_fallback(settings: Settings | None = None) -> BaseLiveFallback | None:
    """Return configured live official-domain fallback when enabled and key is available."""
    cfg = settings or get_settings()
    if not cfg.live_search_fallback_enabled:
        return None
    if cfg.llm_provider == "gemini" and cfg.gemini_api_key:
        return GeminiLiveOfficialFallback(api_key=cfg.gemini_api_key, model=cfg.llm_model)
    return None
