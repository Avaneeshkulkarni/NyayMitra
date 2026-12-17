"""Provider implementations (Gemini, Claude, OpenAI, Ollama) + deterministic Mock client."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from typing import Any

import httpx

from config.settings import Settings, get_settings
from rag.llm.base import BaseLLMClient, LLMResponse, estimate_cost_usd

_SHARED_HTTP_CLIENT = httpx.Client(
    timeout=35.0,
    limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
)


class GeminiLLMClient:
    """Google Gemini REST client (default provider) with connection pooling & low-latency thinking config."""

    provider = "gemini"

    _FALLBACK_MODELS: tuple[str, ...] = (
        "gemini-3-flash-preview",
        "gemini-3.1-flash-lite-preview",
        "gemini-flash-latest",
    )

    def __init__(self, api_key: str, model: str = "gemini-3-flash-preview") -> None:
        self.api_key = api_key
        self.model = model

    def _build_payload(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float,
        max_tokens: int,
        include_thinking_budget: bool,
    ) -> dict[str, Any]:
        gen_cfg: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
        if include_thinking_budget:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
        return {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": gen_cfg,
        }

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured")

        t0 = time.perf_counter()
        models_to_try = list(dict.fromkeys([self.model, *self._FALLBACK_MODELS]))
        resp: httpx.Response | None = None
        used_model = self.model
        for candidate_model in models_to_try:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{candidate_model}:generateContent"
            )
            use_thinking_cfg = "2.5" in candidate_model or "3" in candidate_model or "flash" in candidate_model
            payload = self._build_payload(
                system_prompt,
                user_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                include_thinking_budget=use_thinking_cfg,
            )
            resp = _SHARED_HTTP_CLIENT.post(
                url,
                headers={"x-goog-api-key": self.api_key},
                json=payload,
                timeout=35.0,
            )
            if resp.status_code == 400 and use_thinking_cfg:
                payload = self._build_payload(
                    system_prompt,
                    user_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    include_thinking_budget=False,
                )
                resp = _SHARED_HTTP_CLIENT.post(
                    url,
                    headers={"x-goog-api-key": self.api_key},
                    json=payload,
                    timeout=35.0,
                )
            if resp.status_code == 200:
                used_model = candidate_model
                break
            if resp.status_code not in {404, 429, 503}:
                resp.raise_for_status()

        if resp is None or resp.status_code != 200:
            # Graceful extractive fallback if external Gemini quota is exhausted
            return MockGroundedLLMClient().generate(
                system_prompt, user_prompt, temperature=temperature, max_tokens=max_tokens
            )
        data = resp.json()
        latency_ms = (time.perf_counter() - t0) * 1000.0

        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        text = "".join(p.get("text", "") for p in parts).strip()
        usage = data.get("usageMetadata") or {}
        in_tok = int(usage.get("promptTokenCount") or 0)
        out_tok = int(usage.get("candidatesTokenCount") or 0)

        return LLMResponse(
            text=text,
            provider=self.provider,
            model=used_model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=estimate_cost_usd(self.provider, in_tok, out_tok),
            latency_ms=latency_ms,
        )

    def stream_generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> Iterator[str]:
        """Stream text chunks from Gemini SSE endpoint."""
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured")

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:streamGenerateContent?alt=sse"
        )
        payload = self._build_payload(
            system_prompt,
            user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            include_thinking_budget=True,
        )
        try:
            with _SHARED_HTTP_CLIENT.stream(
                "POST",
                url,
                headers={"x-goog-api-key": self.api_key},
                json=payload,
                timeout=35.0,
            ) as resp:
                if resp.status_code != 200:
                    fallback = self.generate(
                        system_prompt,
                        user_prompt,
                        temperature=temperature,
                        max_tokens=max_tokens,
                    )
                    if fallback.text:
                        yield fallback.text
                    return
                for line in resp.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        chunk_json = json.loads(raw)
                        cands = chunk_json.get("candidates") or []
                        if not cands:
                            continue
                        parts = cands[0].get("content", {}).get("parts", [])
                        txt = "".join(p.get("text", "") for p in parts)
                        if txt:
                            yield txt
                    except Exception:
                        continue
        except Exception:
            fallback = self.generate(
                system_prompt,
                user_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            if fallback.text:
                yield fallback.text


class ClaudeLLMClient:
    """Anthropic Claude Messages REST client."""

    provider = "claude"

    def __init__(self, api_key: str, model: str = "claude-3-5-sonnet-latest") -> None:
        self.api_key = api_key
        self.model = model

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY is not configured")

        t0 = time.perf_counter()
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": self.model,
                "system": system_prompt,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": [{"role": "user", "content": user_prompt}],
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        data = resp.json()
        latency_ms = (time.perf_counter() - t0) * 1000.0

        text = "".join(
            blk.get("text", "") for blk in data.get("content", []) if blk.get("type") == "text"
        ).strip()
        usage = data.get("usage") or {}
        in_tok = int(usage.get("input_tokens") or 0)
        out_tok = int(usage.get("output_tokens") or 0)

        return LLMResponse(
            text=text,
            provider=self.provider,
            model=self.model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=estimate_cost_usd(self.provider, in_tok, out_tok),
            latency_ms=latency_ms,
        )


class OpenAILLMClient:
    """OpenAI Chat Completions REST client."""

    provider = "openai"

    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        self.api_key = api_key
        self.model = model

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is not configured")

        t0 = time.perf_counter()
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        data = resp.json()
        latency_ms = (time.perf_counter() - t0) * 1000.0

        text = data["choices"][0]["message"]["content"].strip()
        usage = data.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens") or 0)
        out_tok = int(usage.get("completion_tokens") or 0)

        return LLMResponse(
            text=text,
            provider=self.provider,
            model=self.model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=estimate_cost_usd(self.provider, in_tok, out_tok),
            latency_ms=latency_ms,
        )


class OllamaLLMClient:
    """Local Ollama REST client."""

    provider = "ollama"

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama3.1") -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        resp = httpx.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "stream": False,
                "options": {"temperature": temperature, "num_predict": max_tokens},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        data = resp.json()
        latency_ms = (time.perf_counter() - t0) * 1000.0
        text = str(data.get("message", {}).get("content", "")).strip()
        in_tok = int(data.get("prompt_eval_count") or 0)
        out_tok = int(data.get("eval_count") or 0)
        return LLMResponse(
            text=text,
            provider=self.provider,
            model=self.model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=0.0,
            latency_ms=latency_ms,
        )


class MockGroundedLLMClient:
    """Deterministic extractive mock client used when no API key is set or in offline tests."""

    provider = "mock"
    model = "grounded-extractive-mock"

    _SOURCE_BLOCK_RE = re.compile(
        r'<source\s+citation="([^"]+)"[^>]*>(.*?)</source>',
        re.DOTALL,
    )

    def generate(
        self,
        system_prompt: str,  # noqa: ARG002
        user_prompt: str,
        *,
        temperature: float = 0.1,  # noqa: ARG002
        max_tokens: int = 2048,  # noqa: ARG002
    ) -> LLMResponse:
        t0 = time.perf_counter()
        matches = self._SOURCE_BLOCK_RE.findall(user_prompt)
        if not matches:
            return LLMResponse(
                text="Insufficient information in the indexed sources to answer this question.",
                provider=self.provider,
                model=self.model,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        lines = ["Based on the retrieved official sources:"]
        for citation, body in matches[:3]:
            snippet = " ".join(body.strip().split())
            excerpt = snippet[:280].rstrip()
            lines.append(f"- According to [{citation}], \"{excerpt}\"")

        text = "\n".join(lines)
        in_tok = len(user_prompt.split())
        out_tok = len(text.split())
        return LLMResponse(
            text=text,
            provider=self.provider,
            model=self.model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=0.0,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
        )


def get_llm_client(settings: Settings | None = None, *, allow_mock: bool = True) -> BaseLLMClient:
    """Instantiate the configured LLM provider (falling back to mock when key is unset)."""
    cfg = settings or get_settings()
    if cfg.llm_provider == "gemini":
        if cfg.gemini_api_key:
            return GeminiLLMClient(api_key=cfg.gemini_api_key, model=cfg.llm_model)
        if allow_mock:
            return MockGroundedLLMClient()
        raise ValueError("GEMINI_API_KEY is required when llm_provider=gemini")

    if cfg.llm_provider == "claude":
        if cfg.anthropic_api_key:
            return ClaudeLLMClient(api_key=cfg.anthropic_api_key, model=cfg.llm_model)
        if allow_mock:
            return MockGroundedLLMClient()
        raise ValueError("ANTHROPIC_API_KEY is required when llm_provider=claude")

    if cfg.llm_provider == "openai":
        if cfg.openai_api_key:
            return OpenAILLMClient(api_key=cfg.openai_api_key, model=cfg.llm_model)
        if allow_mock:
            return MockGroundedLLMClient()
        raise ValueError("OPENAI_API_KEY is required when llm_provider=openai")

    if cfg.llm_provider == "ollama":
        return OllamaLLMClient(base_url=cfg.ollama_base_url, model=cfg.llm_model)

    return MockGroundedLLMClient()
