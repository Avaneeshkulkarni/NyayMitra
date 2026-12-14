"""End-to-end grounded RAG orchestrator with confidence gating and citation verification."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session

from config.observability import trace_span
from config.settings import get_settings
from ingestion.embedder import BaseEmbedder, get_embedder
from rag.llm.base import BaseLLMClient
from rag.llm.prompts import GROUNDED_SYSTEM_PROMPT, build_rag_user_prompt
from rag.llm.providers import get_llm_client
from rag.query.rewriter import rewrite_legal_query
from rag.query.router import route_intent
from rag.retrieval.dense import search_dense
from rag.retrieval.hybrid import search_hybrid
from rag.retrieval.live_fallback import BaseLiveFallback, get_live_fallback
from rag.retrieval.reranker import BaseReranker, get_reranker, rerank_chunks
from rag.retrieval.types import RetrievalFilters, RetrievedChunk
from rag.verification.citation_verifier import CitationVerifier, VerificationResult
from rag.verification.safety import format_grounded_answer

RetrievalMode = Literal["dense", "hybrid", "hybrid_rerank"]

INSUFFICIENT_INFO_MESSAGE = (
    "Insufficient information in the indexed sources to answer this question."
)


@dataclass(slots=True)
class RAGResponse:
    """Complete output of a NyayaMitra RAG query."""

    answer: str
    refused: bool
    retrieved_chunks: list[RetrievedChunk] = field(default_factory=list)
    verification: VerificationResult | None = None
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    provider: str = ""
    model: str = ""
    retrieval_source: str = "local_index"  # "local_index" | "live_official_fallback" | "refused"
    official_urls: list[dict[str, str]] = field(default_factory=list)


class NyayaMitraPipeline:
    """Orchestrates retrieval, reranking, confidence gating, generation, and verification."""

    def __init__(
        self,
        *,
        embedder: BaseEmbedder | None = None,
        reranker: BaseReranker | None = None,
        llm: BaseLLMClient | None = None,
        live_fallback: BaseLiveFallback | None = None,
        confidence_threshold: float | None = None,
    ) -> None:
        settings = get_settings()
        self.embedder = embedder or get_embedder(settings.embedding_model, settings.embedding_dim)
        self.reranker = reranker or get_reranker(settings.reranker_model)
        self.llm = llm or get_llm_client(settings, allow_mock=True)
        self.live_fallback = live_fallback if live_fallback is not None else get_live_fallback(settings)
        self.default_live_fallback = settings.live_search_fallback_enabled
        self.confidence_threshold = (
            settings.retrieval_confidence_threshold
            if confidence_threshold is None
            else confidence_threshold
        )
        self.verifier = CitationVerifier()

    def retrieve(
        self,
        session: Session,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        mode: RetrievalMode = "hybrid_rerank",
        top_k: int = 5,
        candidate_k: int = 15,
    ) -> tuple[list[RetrievedChunk], bool]:
        """Run the requested retrieval mode and return (top_k_chunks, low_confidence)."""
        if mode == "dense":
            hits = search_dense(
                session,
                query,
                embedder=self.embedder,
                filters=filters,
                top_k=top_k,
            )
            low_conf = not hits or hits[0].dense_score < self.confidence_threshold
            return hits, low_conf

        if mode == "hybrid":
            hits = search_hybrid(
                session,
                query,
                embedder=self.embedder,
                filters=filters,
                candidate_k=candidate_k,
                top_k=top_k,
            )
            low_conf = not hits
            return hits, low_conf

        candidates = search_hybrid(
            session,
            query,
            embedder=self.embedder,
            filters=filters,
            candidate_k=candidate_k,
            top_k=candidate_k,
        )
        return rerank_chunks(
            query,
            candidates,
            reranker=self.reranker,
            top_k=top_k,
            confidence_threshold=self.confidence_threshold,
        )

    def answer(
        self,
        session: Session,
        query: str,
        *,
        filters: RetrievalFilters | None = None,
        mode: RetrievalMode = "hybrid_rerank",
        output_language: str = "auto",
        top_k: int = 5,
        allow_live_fallback: bool | None = None,
    ) -> RAGResponse:
        """Execute full RAG pipeline with query rewriting, routing, live official fallback, and verification."""
        t0 = time.perf_counter()
        use_fallback = self.default_live_fallback if allow_live_fallback is None else allow_live_fallback
        with trace_span(
            "rag.answer",
            {"mode": mode, "output_language": output_language, "query": query[:200]},
        ) as span_meta:
            rewritten_query, detected_lang = rewrite_legal_query(query)
            target_lang = detected_lang if output_language == "auto" else output_language

            active_filters = filters
            if active_filters is None:
                routed = route_intent(rewritten_query)
                active_filters = routed.suggested_filters

            chunks, low_confidence = self.retrieve(
                session,
                rewritten_query,
                filters=active_filters,
                mode=mode,
                top_k=top_k,
            )
            span_meta["retrieved_count"] = len(chunks)
            span_meta["low_confidence"] = low_confidence

            if low_confidence or not chunks:
                if use_fallback and self.live_fallback is not None:
                    try:
                        fb = self.live_fallback.search_and_answer(query, output_language=target_lang)
                    except Exception:
                        fb = None
                    if fb is not None and fb.used_fallback and fb.chunks:
                        fb_ver = self.verifier.verify(session, fb.answer_text, fb.chunks)
                        elapsed = (time.perf_counter() - t0) * 1000.0
                        span_meta["retrieval_source"] = "live_official_fallback"
                        return RAGResponse(
                            answer=format_grounded_answer(fb.answer_text, fb.chunks),
                            refused=False,
                            retrieved_chunks=fb.chunks,
                            verification=fb_ver,
                            latency_ms=elapsed,
                            estimated_cost_usd=fb.estimated_cost_usd,
                            provider=fb.provider,
                            model=fb.model,
                            retrieval_source="live_official_fallback",
                            official_urls=fb.official_urls,
                        )

                elapsed = (time.perf_counter() - t0) * 1000.0
                span_meta["retrieval_source"] = "refused"
                return RAGResponse(
                    answer=format_grounded_answer(INSUFFICIENT_INFO_MESSAGE, chunks),
                    refused=True,
                    retrieved_chunks=chunks,
                    verification=VerificationResult(passed=True, citation_accuracy=1.0),
                    latency_ms=elapsed,
                    estimated_cost_usd=0.0,
                    provider=self.llm.provider,
                    model=self.llm.model,
                    retrieval_source="refused",
                )

            user_prompt = build_rag_user_prompt(query, chunks, output_language=target_lang)
            llm_resp = self.llm.generate(GROUNDED_SYSTEM_PROMPT, user_prompt)
            verification = self.verifier.verify(session, llm_resp.text, chunks)
            span_meta["citation_accuracy"] = verification.citation_accuracy

            body = llm_resp.text
            if not verification.passed:
                notes: list[str] = []
                if verification.unverified_citations:
                    notes.append(
                        "Unverified citations removed/flagged: "
                        + ", ".join(verification.unverified_citations)
                    )
                if verification.quote_mismatches:
                    notes.append(
                        f"{len(verification.quote_mismatches)} direct quote(s) could not be verified verbatim against retrieved chunks."
                    )
                body = f"{body}\n\n[Citation Verification Notice: {' '.join(notes)}]"

            refused = "insufficient information" in llm_resp.text.lower()
            final_answer = format_grounded_answer(body, chunks)
            elapsed = (time.perf_counter() - t0) * 1000.0

            return RAGResponse(
                answer=final_answer,
                refused=refused,
                retrieved_chunks=chunks,
                verification=verification,
                latency_ms=elapsed,
                estimated_cost_usd=llm_resp.estimated_cost_usd,
                provider=llm_resp.provider,
                model=llm_resp.model,
            )
