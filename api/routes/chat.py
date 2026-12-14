"""Grounded legal Q&A chat endpoint."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from mcp_server.context import get_pipeline, open_db_session
from rag.query.rewriter import rewrite_legal_query
from rag.query.router import route_intent
from rag.retrieval.types import RetrievalFilters
from rag.verification.safety import MANDATORY_DISCLAIMER

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000)
    doc_type: Literal["statute", "judgment", "scheme"] | None = None
    act: str | None = None
    state: str | None = None
    language: Literal["auto", "en", "hi", "mr"] = "auto"


class ChatResponse(BaseModel):
    answer: str
    detected_language: str
    intent: str
    retrieval_source: str = "local_index"
    official_urls: list[dict[str, str]] = Field(default_factory=list)
    refused: bool
    citation_verified: bool
    citations: list[dict[str, Any]]
    latency_ms: float
    disclaimer: str = MANDATORY_DISCLAIMER


@router.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest) -> ChatResponse:
    """Answer an Indian legal or scheme question with grounded citations."""
    rewritten, detected_lang = rewrite_legal_query(req.query)
    routed = route_intent(rewritten)
    filters = RetrievalFilters(
        doc_type=req.doc_type or routed.suggested_filters.doc_type,
        act=req.act,
        state=req.state,
    )

    pipeline = get_pipeline()
    with open_db_session() as session:
        resp = pipeline.answer(
            session,
            req.query,
            filters=filters,
            output_language=req.language,
        )

    return ChatResponse(
        answer=resp.answer,
        detected_language=detected_lang,
        intent=routed.intent,
        retrieval_source=resp.retrieval_source,
        official_urls=resp.official_urls,
        refused=resp.refused,
        citation_verified=resp.verification.passed if resp.verification else True,
        citations=[
            {
                "citation": c.citation_label,
                "doc_type": c.doc_type,
                "heading": c.heading,
                "score": round(c.rerank_score, 4),
                "source": c.source_name,
                "last_updated": c.last_fetched,
                "excerpt": c.content[:280],
            }
            for c in resp.retrieved_chunks
        ],
        latency_ms=round(resp.latency_ms, 2),
        disclaimer=MANDATORY_DISCLAIMER,
    )
