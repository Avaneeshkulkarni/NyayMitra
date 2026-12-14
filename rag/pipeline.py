"""End-to-end grounded RAG orchestrator with confidence gating, 5-tier answering, and citation verification."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session

from config.observability import trace_span
from config.settings import get_settings
from ingestion.embedder import BaseEmbedder, get_embedder
from rag.llm.base import BaseLLMClient
from rag.llm.prompts import (
    GENERAL_LEGAL_SYSTEM_PROMPT,
    GROUNDED_SYSTEM_PROMPT,
    build_general_legal_prompt,
    build_rag_user_prompt,
)
from rag.llm.providers import get_llm_client
from rag.query.rewriter import rewrite_legal_query
from rag.query.router import route_intent
from rag.retrieval.dense import search_dense
from rag.retrieval.hybrid import search_hybrid
from rag.retrieval.live_fallback import BaseLiveFallback, get_live_fallback
from rag.retrieval.reranker import BaseReranker, get_reranker, rerank_chunks
from rag.retrieval.types import RetrievalFilters, RetrievedChunk
from rag.verification.citation_verifier import (
    CitationVerifier,
    VerificationResult,
    extract_citations,
)
from rag.verification.safety import MANDATORY_DISCLAIMER, format_grounded_answer

RetrievalMode = Literal["dense", "hybrid", "hybrid_rerank"]

INSUFFICIENT_INFO_MESSAGE = (
    "Insufficient information in the indexed sources to answer this question."
)
GENERAL_KNOWLEDGE_DISCLAIMER = (
    "This answer is based on general legal knowledge and could not be independently "
    "verified against the available legal sources."
)

_FOREIGN_LAW_RE = re.compile(
    r"\b(?:us\s+internal\s+revenue|irs\s+401\s*\(?k\)?|401\s*\(?k\)?|uk\s+law|english\s+law|us\s+constitution|delaware\s+law|canada|australian\s+law)\b",
    re.IGNORECASE,
)
_NON_LEGAL_RE = re.compile(
    r"\b(?:weather|recipe|cricket\s+score|stock\s+price\s+prediction|lottery|horoscope|movie\s+review)\b",
    re.IGNORECASE,
)


def _is_ambiguous_query(query: str) -> bool:
    tokens = re.findall(r"\w+", query.strip())
    return bool(len(tokens) <= 2 and not re.search(r"\d", query))


def _strip_unverified_citations(text: str) -> str:
    """Remove bracketed citations if generating in unverified general-knowledge mode."""
    cleaned = re.sub(r"\s*\[[^\[\]\n]{2,120}\]", "", text)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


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
    retrieval_source: str = "local_index"  # "local_index" | "live_official_fallback" | "general_knowledge" | "clarification" | "refused"
    verification_mode: str = "verified_sources"  # "verified_sources" | "general_knowledge" | "clarification_needed" | "out_of_scope"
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

    def _general_fallback_response(
        self,
        query: str,
        *,
        output_language: str,
        history: list[dict[str, str]] | None,
        t0: float,
    ) -> RAGResponse:
        if _FOREIGN_LAW_RE.search(query) or _NON_LEGAL_RE.search(query):
            elapsed = (time.perf_counter() - t0) * 1000.0
            msg = (
                "I specialize in Indian statutes, regulations, case law, and legal workflows. "
                "This question appears to be outside Indian legal scope, so I cannot provide an authoritative answer.\n\n"
                f"---\n{MANDATORY_DISCLAIMER}"
            )
            return RAGResponse(
                answer=msg,
                refused=True,
                retrieved_chunks=[],
                verification=VerificationResult(passed=True, citation_accuracy=1.0),
                latency_ms=elapsed,
                provider=self.llm.provider,
                model=self.llm.model,
                retrieval_source="refused",
                verification_mode="out_of_scope",
            )

        if _is_ambiguous_query(query):
            elapsed = (time.perf_counter() - t0) * 1000.0
            clarify = (
                f"Your query (\"{query.strip()}\") is quite broad. Could you clarify a bit more so I can assist accurately?\n\n"
                "1. Which Indian legal area or scenario does this relate to (e.g., criminal/BNS, civil/contract, consumer, family, labour, or data privacy)?\n"
                "2. Are you looking for statutory provisions, procedure/limitation timelines, or drafting/compliance guidance?\n"
                "3. Is there a specific state jurisdiction or court involved?\n\n"
                f"---\n{MANDATORY_DISCLAIMER}"
            )
            return RAGResponse(
                answer=clarify,
                refused=False,
                retrieved_chunks=[],
                verification=VerificationResult(passed=True, citation_accuracy=1.0),
                latency_ms=elapsed,
                provider=self.llm.provider,
                model=self.llm.model,
                retrieval_source="clarification",
                verification_mode="clarification_needed",
            )

        gen_prompt = build_general_legal_prompt(
            query, output_language=output_language, history=history
        )
        try:
            if self.llm.provider == "mock":
                raise RuntimeError("mock provider has no general-knowledge synthesis")
            llm_resp = self.llm.generate(GENERAL_LEGAL_SYSTEM_PROMPT, gen_prompt)
            body = llm_resp.text.strip()
            # Ensure no fabricated citations slip through in unverified general mode
            if extract_citations(body):
                body = _strip_unverified_citations(body)
            provider = llm_resp.provider
            model = llm_resp.model
            cost = llm_resp.estimated_cost_usd
        except Exception:
            body = (
                f"Regarding \"{query.strip()}\": While no matching statutory or judgment chunk was retrieved "
                "from the local legal index for this specific query, under Indian legal practice you should "
                "verify the applicable central/state enactment, limitation period, and forum jurisdiction "
                "using India Code (indiacode.nic.in) or Supreme Court/High Court records. "
                "If you share the specific Act, section, or factual scenario, I can run a targeted search."
            )
            provider = self.llm.provider
            model = self.llm.model
            cost = 0.0

        final_text = f"{body}\n\n---\n{GENERAL_KNOWLEDGE_DISCLAIMER}\n{MANDATORY_DISCLAIMER}"
        elapsed = (time.perf_counter() - t0) * 1000.0
        return RAGResponse(
            answer=final_text,
            refused=False,
            retrieved_chunks=[],
            verification=VerificationResult(passed=False, citation_accuracy=0.0),
            latency_ms=elapsed,
            estimated_cost_usd=cost,
            provider=provider,
            model=model,
            retrieval_source="general_knowledge",
            verification_mode="general_knowledge",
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
        allow_general_fallback: bool = False,
        history: list[dict[str, str]] | None = None,
    ) -> RAGResponse:
        """Execute full RAG pipeline with query rewriting, routing, live official fallback, and verification."""
        t0 = time.perf_counter()
        use_fallback = self.default_live_fallback if allow_live_fallback is None else allow_live_fallback
        with trace_span(
            "rag.answer",
            {"mode": mode, "output_language": output_language, "query": query[:200]},
        ) as span_meta:
            if allow_general_fallback and _is_ambiguous_query(query):
                return self._general_fallback_response(
                    query, output_language=output_language, history=history, t0=t0
                )

            rewritten_query, detected_lang = rewrite_legal_query(query)
            target_lang = detected_lang if output_language == "auto" else output_language

            # Incorporate recent user turn for follow-up retrieval if query looks like a short follow-up
            retrieval_query = rewritten_query
            if history and len(query.split()) <= 8:
                prev_users = [m.get("content", "") for m in history if m.get("role") == "user"]
                if prev_users:
                    retrieval_query = f"{prev_users[-1][:180]} {rewritten_query}"

            active_filters = filters
            if active_filters is None:
                routed = route_intent(rewritten_query)
                active_filters = routed.suggested_filters

            chunks, low_confidence = self.retrieve(
                session,
                retrieval_query,
                filters=active_filters,
                mode=mode,
                top_k=top_k,
            )
            # If a strict doc_type filter missed, retry once across all doc_types before falling back
            if (low_confidence or not chunks) and active_filters.doc_type is not None:
                broad_filters = RetrievalFilters(
                    doc_type=None,
                    act=active_filters.act,
                    state=active_filters.state,
                    language=active_filters.language,
                )
                broad_chunks, broad_low = self.retrieve(
                    session,
                    retrieval_query,
                    filters=broad_filters,
                    mode=mode,
                    top_k=top_k,
                )
                if broad_chunks and not broad_low:
                    chunks, low_confidence = broad_chunks, broad_low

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
                            verification_mode="verified_sources",
                            official_urls=fb.official_urls,
                        )

                if allow_general_fallback:
                    return self._general_fallback_response(
                        query, output_language=target_lang, history=history, t0=t0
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
                    verification_mode="out_of_scope",
                )

            user_prompt = build_rag_user_prompt(
                query, chunks, output_language=target_lang, history=history
            )
            llm_resp = self.llm.generate(GROUNDED_SYSTEM_PROMPT, user_prompt)
            if allow_general_fallback and "insufficient information" in llm_resp.text.lower():
                return self._general_fallback_response(
                    query, output_language=target_lang, history=history, t0=t0
                )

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
                retrieval_source="local_index",
                verification_mode="verified_sources" if not refused else "out_of_scope",
            )
