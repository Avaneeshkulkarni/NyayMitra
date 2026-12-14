"""Provider-agnostic LLM interface, response schema, and cost estimation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

# Approximate USD per 1M tokens (input, output) for cost tracking in evals
_COST_PER_1M_TOKENS: dict[str, tuple[float, float]] = {
    "gemini": (0.15, 0.60),
    "claude": (3.00, 15.00),
    "openai": (0.15, 0.60),
    "ollama": (0.0, 0.0),
    "mock": (0.0, 0.0),
}


def estimate_cost_usd(provider: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate query LLM cost in USD from token counts."""
    in_rate, out_rate = _COST_PER_1M_TOKENS.get(provider, (0.0, 0.0))
    return (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000.0


@dataclass(slots=True)
class LLMResponse:
    """Standardized response returned by all LLM providers."""

    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_ms: float = 0.0


class BaseLLMClient(Protocol):
    """Protocol implemented by Gemini, Claude, OpenAI, Ollama, and Mock clients."""

    provider: str
    model: str

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        """Generate a completion given system and user prompts."""
        ...
