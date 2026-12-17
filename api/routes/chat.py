"""Grounded legal Q&A chat endpoint with 5-tier answering, Gemini + RAG + MCP, and history."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Iterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from api.auth import get_optional_current_user, require_verified_practitioner
from db.models import ChatConversation, ChatMessage, User
from mcp_server.context import open_db_session
from rag.llm.prompts import (
    GENERAL_LEGAL_SYSTEM_PROMPT,
    GROUNDED_SYSTEM_PROMPT,
    build_general_legal_prompt,
    build_rag_user_prompt,
)
from rag.pipeline import (
    GENERAL_KNOWLEDGE_DISCLAIMER,
    _is_ambiguous_query,
    _strip_unverified_citations,
)
from rag.query.rewriter import rewrite_legal_query
from rag.query.router import route_intent
from rag.retrieval.types import RetrievalFilters
from rag.verification.citation_verifier import extract_citations
from rag.verification.safety import MANDATORY_DISCLAIMER, format_grounded_answer

router = APIRouter(tags=["chat"])

_SUGGESTED_QUESTIONS = [
    "What is the punishment for cheating under BNS 2023 compared to IPC Section 420?",
    "Explain the limitation period and procedure for filing a cheque bounce case under NI Act Section 138.",
    "What are the core notice, consent, and erasure obligations under the DPDP Act, 2023?",
    "Summarize the Supreme Court right to privacy principles in Justice K.S. Puttaswamy v. Union of India.",
    "What is the timeline and life-or-liberty exception under the RTI Act, 2005?",
    "Under Consumer Protection Act, 2019, what are the pecuniary jurisdictions of District, State, and National Commissions?",
]


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    conversation_id: str | None = None
    doc_type: Literal["statute", "judgment", "scheme"] | None = None
    act: str | None = None
    state: str | None = None
    language: Literal["auto", "en", "hi", "mr"] = "auto"
    history: list[dict[str, str]] = Field(default_factory=list)


class ChatResponse(BaseModel):
    answer: str
    conversation_id: str | None = None
    detected_language: str
    intent: str
    retrieval_source: str = "local_index"
    verification_mode: str = "verified_sources"
    official_urls: list[dict[str, str]] = Field(default_factory=list)
    refused: bool
    citation_verified: bool
    citations: list[dict[str, Any]]
    latency_ms: float
    disclaimer: str = MANDATORY_DISCLAIMER


class CreateConversationRequest(BaseModel):
    title: str = "New Legal Consultation"
    doc_type_filter: str | None = None
    language: Literal["auto", "en", "hi", "mr"] = "auto"


@router.get("/chat/suggestions")
def chat_suggestions() -> dict[str, list[str]]:
    """Return curated Indian legal research starter prompts."""
    return {"suggestions": _SUGGESTED_QUESTIONS}


@router.get("/chat/conversations")
def list_conversations(user: User = Depends(require_verified_practitioner)) -> dict[str, Any]:
    """List persisted chat conversations for the authenticated lawyer."""
    with open_db_session() as session:
        stmt = (
            select(ChatConversation)
            .where(ChatConversation.owner_user_id == user.id)
            .order_by(ChatConversation.updated_at.desc())
        )
        convs = list(session.execute(stmt).scalars().all())
        return {
            "conversations": [
                {
                    "id": str(c.id),
                    "title": c.title,
                    "doc_type_filter": c.doc_type_filter,
                    "language": c.language,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                }
                for c in convs
            ]
        }


@router.post("/chat/conversations")
def create_conversation(
    req: CreateConversationRequest,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Create a new AI Legal Assistant conversation thread."""
    with open_db_session() as session:
        conv = ChatConversation(
            owner_user_id=user.id,
            title=req.title.strip() or "New Legal Consultation",
            doc_type_filter=req.doc_type_filter,
            language=req.language,
        )
        session.add(conv)
        session.flush()
        return {
            "conversation": {
                "id": str(conv.id),
                "title": conv.title,
                "doc_type_filter": conv.doc_type_filter,
                "language": conv.language,
                "created_at": conv.created_at.isoformat() if conv.created_at else None,
                "updated_at": conv.updated_at.isoformat() if conv.updated_at else None,
            }
        }


@router.get("/chat/conversations/{conv_id}")
def get_conversation_detail(
    conv_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, Any]:
    """Get conversation metadata and ordered message history."""
    try:
        cid = uuid.UUID(conv_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid conversation ID") from exc

    with open_db_session() as session:
        conv = session.get(ChatConversation, cid)
        if conv is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        if user.role != "admin" and conv.owner_user_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied to conversation")

        msgs = list(
            session.execute(
                select(ChatMessage)
                .where(ChatMessage.conversation_id == conv.id)
                .order_by(ChatMessage.created_at.asc())
            )
            .scalars()
            .all()
        )
        return {
            "conversation": {
                "id": str(conv.id),
                "title": conv.title,
                "doc_type_filter": conv.doc_type_filter,
                "language": conv.language,
            },
            "messages": [
                {
                    "id": str(m.id),
                    "role": m.role,
                    "content": m.content,
                    "metadata": m.metadata_json,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in msgs
            ],
        }


@router.delete("/chat/conversations/{conv_id}")
def delete_conversation(
    conv_id: str,
    user: User = Depends(require_verified_practitioner),
) -> dict[str, str]:
    """Delete a conversation owned by the current user."""
    try:
        cid = uuid.UUID(conv_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid conversation ID") from exc

    with open_db_session() as session:
        conv = session.get(ChatConversation, cid)
        if conv is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        if user.role != "admin" and conv.owner_user_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied")
        session.delete(conv)
        session.flush()
        return {"status": "deleted", "id": conv_id}


@router.post("/chat", response_model=ChatResponse)
def chat_endpoint(
    req: ChatRequest,
    user: User | None = Depends(get_optional_current_user),
) -> ChatResponse:
    """Answer an Indian legal or scheme question with 5-tier RAG + Gemini grounding and optional persistence."""
    rewritten, detected_lang = rewrite_legal_query(req.query)
    routed = route_intent(rewritten)
    filters = RetrievalFilters(
        doc_type=req.doc_type or routed.suggested_filters.doc_type,
        act=req.act,
        state=req.state,
    )

    from mcp_server.context import get_pipeline

    pipeline = get_pipeline()
    with open_db_session() as session:
        conv: ChatConversation | None = None
        history_msgs: list[dict[str, str]] = list(req.history)

        if user is not None:
            if req.conversation_id:
                try:
                    cid = uuid.UUID(req.conversation_id)
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail="Invalid conversation_id") from exc
                conv = session.get(ChatConversation, cid)
                if conv is None:
                    raise HTTPException(status_code=404, detail="Conversation not found")
                if user.role != "admin" and conv.owner_user_id != user.id:
                    raise HTTPException(status_code=403, detail="Access denied to conversation")
                prior = list(
                    session.execute(
                        select(ChatMessage)
                        .where(ChatMessage.conversation_id == conv.id)
                        .order_by(ChatMessage.created_at.asc())
                    )
                    .scalars()
                    .all()
                )
                if prior:
                    history_msgs = [{"role": pm.role, "content": pm.content} for pm in prior]
            else:
                conv_title = req.query.strip()[:64] or "New Legal Consultation"
                conv = ChatConversation(
                    owner_user_id=user.id,
                    title=conv_title,
                    doc_type_filter=req.doc_type,
                    language=req.language,
                )
                session.add(conv)
                session.flush()

        resp = pipeline.answer(
            session,
            req.query,
            filters=filters,
            output_language=req.language,
            allow_general_fallback=True,
            history=history_msgs,
        )

        citations_payload = [
            {
                "citation": c.citation_label,
                "doc_type": c.doc_type,
                "heading": c.heading,
                "score": round(c.rerank_score, 4),
                "source": c.source_name,
                "last_updated": c.last_fetched,
                "excerpt": c.content[:320],
                "url": c.metadata.get("url") or c.metadata.get("source_url") or "",
            }
            for c in resp.retrieved_chunks
        ]

        if conv is not None:
            session.add(
                ChatMessage(
                    conversation_id=conv.id,
                    role="user",
                    content=req.query.strip(),
                    metadata_json={"language": detected_lang},
                )
            )
            session.add(
                ChatMessage(
                    conversation_id=conv.id,
                    role="assistant",
                    content=resp.answer,
                    metadata_json={
                        "detected_language": detected_lang,
                        "intent": routed.intent,
                        "retrieval_source": resp.retrieval_source,
                        "verification_mode": resp.verification_mode,
                        "official_urls": resp.official_urls,
                        "citation_verified": resp.verification.passed if resp.verification else True,
                        "citations": citations_payload,
                        "latency_ms": round(resp.latency_ms, 2),
                    },
                )
            )
            session.flush()

        return ChatResponse(
            answer=resp.answer,
            conversation_id=str(conv.id) if conv is not None else None,
            detected_language=detected_lang,
            intent=routed.intent,
            retrieval_source=resp.retrieval_source,
            verification_mode=resp.verification_mode,
            official_urls=resp.official_urls,
            refused=resp.refused,
            citation_verified=resp.verification.passed if resp.verification else True,
            citations=citations_payload,
            latency_ms=round(resp.latency_ms, 2),
            disclaimer=MANDATORY_DISCLAIMER,
        )


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/chat/stream")
def chat_stream_endpoint(
    req: ChatRequest,
    user: User | None = Depends(get_optional_current_user),
) -> StreamingResponse:
    """Stream grounded legal Q&A response over Server-Sent Events for low perceived latency."""
    from mcp_server.context import get_pipeline

    rewritten, detected_lang = rewrite_legal_query(req.query)
    target_lang = detected_lang if req.language == "auto" else req.language
    routed = route_intent(rewritten)
    filters = RetrievalFilters(
        doc_type=req.doc_type or routed.suggested_filters.doc_type,
        act=req.act,
        state=req.state,
    )
    pipeline = get_pipeline()

    def _event_stream() -> Iterator[str]:
        t0 = time.perf_counter()
        with open_db_session() as session:
            conv: ChatConversation | None = None
            history_msgs: list[dict[str, str]] = list(req.history)

            if user is not None:
                if req.conversation_id:
                    try:
                        cid = uuid.UUID(req.conversation_id)
                        conv = session.get(ChatConversation, cid)
                        if conv is not None and (user.role == "admin" or conv.owner_user_id == user.id):
                            prior = list(
                                session.execute(
                                    select(ChatMessage)
                                    .where(ChatMessage.conversation_id == conv.id)
                                    .order_by(ChatMessage.created_at.asc())
                                )
                                .scalars()
                                .all()
                            )
                            if prior:
                                history_msgs = [{"role": pm.role, "content": pm.content} for pm in prior]
                        else:
                            conv = None
                    except ValueError:
                        conv = None
                if conv is None:
                    conv = ChatConversation(
                        owner_user_id=user.id,
                        title=req.query.strip()[:64] or "New Legal Consultation",
                        doc_type_filter=req.doc_type,
                        language=req.language,
                    )
                    session.add(conv)
                    session.flush()

            conv_id_str = str(conv.id) if conv is not None else None

            if _is_ambiguous_query(req.query):
                resp = pipeline.answer(
                    session,
                    req.query,
                    filters=filters,
                    output_language=req.language,
                    allow_general_fallback=True,
                    history=history_msgs,
                )
                yield _sse_event(
                    "meta",
                    {
                        "conversation_id": conv_id_str,
                        "detected_language": detected_lang,
                        "intent": routed.intent,
                        "retrieval_source": resp.retrieval_source,
                        "verification_mode": resp.verification_mode,
                        "citations": [],
                        "official_urls": [],
                    },
                )
                yield _sse_event("delta", {"text": resp.answer})
                if conv is not None:
                    session.add(ChatMessage(conversation_id=conv.id, role="user", content=req.query.strip(), metadata_json={"language": detected_lang}))
                    session.add(ChatMessage(conversation_id=conv.id, role="assistant", content=resp.answer, metadata_json={"verification_mode": resp.verification_mode, "retrieval_source": resp.retrieval_source, "latency_ms": round(resp.latency_ms, 2)}))
                    session.flush()
                yield _sse_event("done", {"answer": resp.answer, "latency_ms": round(resp.latency_ms, 2)})
                return

            retrieval_query = rewritten
            if history_msgs and len(req.query.split()) <= 8:
                prev_users = [m.get("content", "") for m in history_msgs if m.get("role") == "user"]
                if prev_users:
                    retrieval_query = f"{prev_users[-1][:180]} {rewritten}"

            chunks, low_confidence = pipeline.retrieve(session, retrieval_query, filters=filters, top_k=5)
            if (low_confidence or not chunks) and filters.doc_type is not None:
                broad_filters = RetrievalFilters(doc_type=None, act=filters.act, state=filters.state, language=filters.language)
                broad_chunks, broad_low = pipeline.retrieve(session, retrieval_query, filters=broad_filters, top_k=5)
                if broad_chunks and not broad_low:
                    chunks, low_confidence = broad_chunks, broad_low

            # If local index matched confidently and LLM supports streaming, stream tokens live
            stream_fn = getattr(pipeline.llm, "stream_generate", None)
            if chunks and not low_confidence and callable(stream_fn):
                citations_payload = [
                    {
                        "citation": c.citation_label,
                        "doc_type": c.doc_type,
                        "heading": c.heading,
                        "score": round(c.rerank_score, 4),
                        "source": c.source_name,
                        "last_updated": c.last_fetched,
                        "excerpt": c.content[:320],
                        "url": c.metadata.get("url") or c.metadata.get("source_url") or "",
                    }
                    for c in chunks
                ]
                yield _sse_event(
                    "meta",
                    {
                        "conversation_id": conv_id_str,
                        "detected_language": detected_lang,
                        "intent": routed.intent,
                        "retrieval_source": "local_index",
                        "verification_mode": "verified_sources",
                        "citations": citations_payload,
                        "official_urls": [],
                    },
                )
                user_prompt = build_rag_user_prompt(req.query, chunks, output_language=target_lang, history=history_msgs)
                accumulated: list[str] = []
                for delta in stream_fn(GROUNDED_SYSTEM_PROMPT, user_prompt):
                    accumulated.append(delta)
                    yield _sse_event("delta", {"text": delta})
                raw_body = "".join(accumulated).strip()
                final_answer = format_grounded_answer(raw_body, chunks)
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                if conv is not None:
                    session.add(ChatMessage(conversation_id=conv.id, role="user", content=req.query.strip(), metadata_json={"language": detected_lang}))
                    session.add(
                        ChatMessage(
                            conversation_id=conv.id,
                            role="assistant",
                            content=final_answer,
                            metadata_json={
                                "detected_language": detected_lang,
                                "intent": routed.intent,
                                "retrieval_source": "local_index",
                                "verification_mode": "verified_sources",
                                "official_urls": [],
                                "citation_verified": True,
                                "citations": citations_payload,
                                "latency_ms": elapsed,
                            },
                        )
                    )
                    session.flush()
                yield _sse_event("done", {"answer": final_answer, "latency_ms": elapsed})
                return

            # Fallback path (live official or general knowledge) -> stream or yield fast result
            if callable(stream_fn) and (not pipeline.default_live_fallback or pipeline.live_fallback is None):
                yield _sse_event(
                    "meta",
                    {
                        "conversation_id": conv_id_str,
                        "detected_language": detected_lang,
                        "intent": routed.intent,
                        "retrieval_source": "general_knowledge",
                        "verification_mode": "general_knowledge",
                        "citations": [],
                        "official_urls": [],
                    },
                )
                gen_prompt = build_general_legal_prompt(req.query, output_language=target_lang, history=history_msgs)
                accumulated = []
                for delta in stream_fn(GENERAL_LEGAL_SYSTEM_PROMPT, gen_prompt):
                    accumulated.append(delta)
                    yield _sse_event("delta", {"text": delta})
                body = "".join(accumulated).strip()
                if extract_citations(body):
                    body = _strip_unverified_citations(body)
                final_answer = f"{body}\n\n---\n{GENERAL_KNOWLEDGE_DISCLAIMER}\n{MANDATORY_DISCLAIMER}"
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                if conv is not None:
                    session.add(ChatMessage(conversation_id=conv.id, role="user", content=req.query.strip(), metadata_json={"language": detected_lang}))
                    session.add(ChatMessage(conversation_id=conv.id, role="assistant", content=final_answer, metadata_json={"verification_mode": "general_knowledge", "retrieval_source": "general_knowledge", "latency_ms": elapsed}))
                    session.flush()
                yield _sse_event("done", {"answer": final_answer, "latency_ms": elapsed})
                return

            resp = pipeline.answer(
                session,
                req.query,
                filters=filters,
                output_language=req.language,
                allow_general_fallback=True,
                history=history_msgs,
            )
            citations_payload = [
                {
                    "citation": c.citation_label,
                    "doc_type": c.doc_type,
                    "heading": c.heading,
                    "score": round(c.rerank_score, 4),
                    "source": c.source_name,
                    "last_updated": c.last_fetched,
                    "excerpt": c.content[:320],
                    "url": c.metadata.get("url") or c.metadata.get("source_url") or "",
                }
                for c in resp.retrieved_chunks
            ]
            yield _sse_event(
                "meta",
                {
                    "conversation_id": conv_id_str,
                    "detected_language": detected_lang,
                    "intent": routed.intent,
                    "retrieval_source": resp.retrieval_source,
                    "verification_mode": resp.verification_mode,
                    "citations": citations_payload,
                    "official_urls": resp.official_urls,
                },
            )
            yield _sse_event("delta", {"text": resp.answer})
            elapsed = round(resp.latency_ms, 2)
            if conv is not None:
                session.add(ChatMessage(conversation_id=conv.id, role="user", content=req.query.strip(), metadata_json={"language": detected_lang}))
                session.add(ChatMessage(conversation_id=conv.id, role="assistant", content=resp.answer, metadata_json={"detected_language": detected_lang, "intent": routed.intent, "retrieval_source": resp.retrieval_source, "verification_mode": resp.verification_mode, "official_urls": resp.official_urls, "citations": citations_payload, "latency_ms": elapsed}))
                session.flush()
            yield _sse_event("done", {"answer": resp.answer, "latency_ms": elapsed})

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
