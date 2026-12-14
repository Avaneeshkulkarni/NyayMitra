"""Case-law citation extraction, graph storage, and traversal (cites/follows/distinguishes/overruled)."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from db.models import CaseCitation, Document

_CASE_CIT_RE = re.compile(
    r"(?:\(\d{4}\)\s*\d+\s*SCC\s*\d+|\d{4}\s+INSC\s+\d+|AIR\s+\d{4}\s+SC\s+\d+|\d{4}\s+Supp\s+\(\d+\)\s+SCC\s+\d+)",
    re.IGNORECASE,
)

_RELATION_CUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("overruled", re.compile(r"\b(?:overrul(?:e|es|ed|ing)|no longer good law)\b", re.IGNORECASE)),
    ("distinguishes", re.compile(r"\b(?:distinguish(?:es|ed|ing)?|inapplicable)\b", re.IGNORECASE)),
    ("follows", re.compile(r"\b(?:follow(?:s|ed|ing)?|relied\s+upon|reaffirmed)\b", re.IGNORECASE)),
    ("affirms", re.compile(r"\b(?:affirm(?:s|ed|ing)?|upheld|approved)\b", re.IGNORECASE)),
)


def extract_citation_edges_from_text(
    source_case_id: str,
    text: str,
    *,
    self_citation: str | None = None,
) -> list[dict[str, str]]:
    """Extract citation edges and inferred relationship from the citation's local sentence."""
    edges: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for match in _CASE_CIT_RE.finditer(text):
        cit = re.sub(r"\s+", " ", match.group(0)).strip()
        if self_citation and cit.lower() == self_citation.lower():
            continue

        # Restrict relation classification to the sentence containing the citation
        sent_start = max(text.rfind(".", 0, match.start()), text.rfind("\n", 0, match.start())) + 1
        next_dot = text.find(".", match.end())
        next_nl = text.find("\n", match.end())
        candidates = [pos for pos in (next_dot, next_nl) if pos != -1]
        sent_end = min(candidates) if candidates else len(text)
        sentence = text[sent_start:sent_end]

        relation = "cites"
        for rel_name, cue_re in _RELATION_CUES:
            if cue_re.search(sentence):
                relation = rel_name
                break

        key = (cit, relation)
        if key in seen:
            continue
        seen.add(key)
        edges.append(
            {
                "source_case_id": source_case_id,
                "target_citation": cit,
                "relation": relation,
                "context_snippet": " ".join(sentence.split())[:240],
            }
        )
    return edges


def sync_case_citations(
    session: Session,
    *,
    source_case_id: str,
    self_citation: str,
    explicit_edges: list[dict[str, Any]] | None = None,
    text: str = "",
) -> int:
    """Replace and insert citation graph edges for a judgment and resolve known target_case_ids."""
    session.execute(delete(CaseCitation).where(CaseCitation.source_case_id == source_case_id))

    # Build lookup from known citations to case_ids
    docs = list(session.execute(select(Document).where(Document.doc_type == "judgment")).scalars().all())
    citation_to_case_id: dict[str, str] = {}
    for d in docs:
        cit_val = str(d.metadata_.get("citation") or "").strip().lower()
        cid_val = str(d.metadata_.get("case_id") or d.external_id)
        if cit_val:
            citation_to_case_id[cit_val] = cid_val

    combined: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for edge in explicit_edges or []:
        t_cit = str(edge["target_citation"]).strip()
        rel = str(edge.get("relation") or "cites")
        key = (t_cit, rel)
        if key not in seen:
            seen.add(key)
            combined.append(
                {
                    "source_case_id": source_case_id,
                    "target_citation": t_cit,
                    "target_case_id": str(edge.get("target_case_id") or "") or citation_to_case_id.get(t_cit.lower(), ""),
                    "relation": rel,
                    "context_snippet": str(edge.get("context_snippet") or ""),
                }
            )

    for auto_edge in extract_citation_edges_from_text(
        source_case_id, text, self_citation=self_citation
    ):
        key = (auto_edge["target_citation"], auto_edge["relation"])
        if key not in seen:
            seen.add(key)
            auto_edge["target_case_id"] = citation_to_case_id.get(
                auto_edge["target_citation"].lower(), ""
            )
            combined.append(auto_edge)

    for row in combined:
        session.add(
            CaseCitation(
                source_case_id=source_case_id,
                target_citation=row["target_citation"],
                target_case_id=row.get("target_case_id") or None,
                relation=row["relation"],
                context_snippet=row.get("context_snippet") or None,
            )
        )
    session.flush()
    return len(combined)


def query_citation_graph(session: Session, case_id_or_citation: str) -> dict[str, Any]:
    """Return incoming (cited_by/followed_by/overruled_by) and outgoing edges for a case."""
    target = case_id_or_citation.strip()
    docs = list(session.execute(select(Document).where(Document.doc_type == "judgment")).scalars().all())

    resolved_case_id = target
    resolved_citation = target
    resolved_title = target

    for d in docs:
        cid = str(d.metadata_.get("case_id") or d.external_id)
        cit = str(d.metadata_.get("citation") or "")
        if target.lower() in {cid.lower(), cit.lower()} or target.lower() in d.title.lower():
            resolved_case_id = cid
            resolved_citation = cit or cid
            resolved_title = d.title
            break

    outgoing_rows = list(
        session.execute(
            select(CaseCitation).where(CaseCitation.source_case_id == resolved_case_id)
        )
        .scalars()
        .all()
    )
    incoming_rows = list(
        session.execute(
            select(CaseCitation).where(
                or_(
                    CaseCitation.target_case_id == resolved_case_id,
                    CaseCitation.target_citation == resolved_citation,
                )
            )
        )
        .scalars()
        .all()
    )

    outgoing: dict[str, list[dict[str, Any]]] = {
        "cites": [],
        "follows": [],
        "distinguishes": [],
        "overruled": [],
        "affirms": [],
    }
    for row in outgoing_rows:
        outgoing.setdefault(row.relation, []).append(
            {
                "target_citation": row.target_citation,
                "target_case_id": row.target_case_id,
                "context": row.context_snippet,
            }
        )

    incoming: dict[str, list[dict[str, Any]]] = {
        "cited_by": [],
        "followed_by": [],
        "distinguished_by": [],
        "overruled_by": [],
        "affirmed_by": [],
    }
    rel_map = {
        "cites": "cited_by",
        "follows": "followed_by",
        "distinguishes": "distinguished_by",
        "overruled": "overruled_by",
        "affirms": "affirmed_by",
    }
    for row in incoming_rows:
        bucket = rel_map.get(row.relation, "cited_by")
        incoming[bucket].append(
            {
                "source_case_id": row.source_case_id,
                "context": row.context_snippet,
            }
        )

    return {
        "case_id": resolved_case_id,
        "case_title": resolved_title,
        "citation": resolved_citation,
        "is_overruled": len(incoming["overruled_by"]) > 0,
        "outgoing": outgoing,
        "incoming": incoming,
        "total_edges": len(outgoing_rows) + len(incoming_rows),
    }
