"""Multilingual dense embedder (BAAI/bge-m3) with deterministic offline fallback."""

from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Protocol


class BaseEmbedder(Protocol):
    """Protocol for dense text embedders."""

    dim: int

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Return L2-normalized dense embeddings for input texts."""
        ...


class BGEEmbedder:
    """Lazy-loading BAAI/bge-m3 multilingual embedder via sentence-transformers."""

    def __init__(self, model_name: str = "BAAI/bge-m3", dim: int = 1024) -> None:
        self.model_name = model_name
        self.dim = dim
        self._model: object | None = None

    def _load(self) -> object:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vectors = model.encode(  # type: ignore[attr-defined]
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [list(map(float, row)) for row in vectors]


class DeterministicHashEmbedder:
    """Lightweight deterministic 1024-dim feature-hash embedder for tests/offline mode."""

    def __init__(self, dim: int = 1024) -> None:
        self.dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"\w+", text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec

        # Word unigrams + character 3-grams give meaningful similarity in offline tests
        features: list[str] = list(tokens)
        for tok in tokens:
            if len(tok) >= 3:
                features.extend(tok[i : i + 3] for i in range(len(tok) - 2))

        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]


def get_embedder(
    model_name: str = "BAAI/bge-m3",
    dim: int = 1024,
    *,
    prefer_fallback: bool = False,
) -> BaseEmbedder:
    """Return BGEEmbedder when available unless fallback/test mode is requested."""
    if prefer_fallback or os.getenv("NYAYAMITRA_OFFLINE_EMBEDDER", "").lower() in {"1", "true", "yes"}:
        return DeterministicHashEmbedder(dim=dim)
    try:
        import sentence_transformers  # noqa: F401

        return BGEEmbedder(model_name=model_name, dim=dim)
    except ImportError:
        return DeterministicHashEmbedder(dim=dim)
