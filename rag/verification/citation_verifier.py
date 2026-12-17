"""Post-generation citation and quote verifier against retrieved chunks and DB index."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import Chunk
from rag.retrieval.types import RetrievedChunk

# Inline bracket citations: [BNS 2023, Section 103], [Constitution of India, Article 21], etc.
_BRACKET_CITATION_RE = re.compile(r"\[([^\[\]\n]{4,120})\]")

# Free-text statutory/case citation patterns outside brackets
_STATUTE_MENTION_RE = re.compile(
    r"\b(?:BNS|BNSS|BSA|IPC|CrPC|DPDP Act|CPA|IT Act|RTI Act|Limitation Act|Constitution of India)"
    r"(?:\s+\d{4})?,?\s*(?:Section|Article|Sec\.?)\s*\d+[A-Z]?(?:\(\d+\))?",
    re.IGNORECASE,
)
_CASE_MENTION_RE = re.compile(
    r"(?:\(\d{4}\)\s*\d+\s*SCC\s*\d+|\d{4}\s+INSC\s+\d+|AIR\s+\d{4}\s+SC\s+\d+)",
    re.IGNORECASE,
)
_QUOTED_TEXT_RE = re.compile(r'"([^"\n]{15,300})"')


@dataclass(slots=True)
class VerificationResult:
    """Structured result of verifying generated citations and quotes."""

    passed: bool
    verified_citations: list[str] = field(default_factory=list)
    unverified_citations: list[str] = field(default_factory=list)
    verified_quotes: list[str] = field(default_factory=list)
    quote_mismatches: list[str] = field(default_factory=list)
    citation_accuracy: float = 1.0


def _normalize_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


_IGNORED_BRACKET_TAGS = frozenset({"FACTS", "ISSUES", "REASONING", "HOLDING", "RATIO", "ORDER"})


def extract_citations(answer_text: str) -> list[str]:
    """Extract inline bracket citations and unquoted statute/case mentions from answer text."""
    found: list[str] = []
    seen: set[str] = set()

    # Strip verbatim quoted passages before scanning for citations,
    # since quoted passages are verified verbatim against retrieved chunks separately.
    unquoted_text = _QUOTED_TEXT_RE.sub(" ", answer_text)

    for match in _BRACKET_CITATION_RE.findall(unquoted_text):
        cleaned = match.strip()
        if cleaned.startswith("FILTERED_") or cleaned.upper() in _IGNORED_BRACKET_TAGS:
            continue
        if cleaned not in seen:
            seen.add(cleaned)
            found.append(cleaned)

    for pattern in (_STATUTE_MENTION_RE, _CASE_MENTION_RE):
        for match in pattern.findall(unquoted_text):
            cleaned = re.sub(r"\s+", " ", match).strip()
            if cleaned not in seen and not any(
                cleaned.lower() in existing.lower() for existing in found
            ):
                seen.add(cleaned)
                found.append(cleaned)

    return found


_YEAR_RE = re.compile(r"^(?:19|20)\d{2}$")


def _citation_matches_label(cited: str, label: str) -> bool:
    c_norm = _normalize_for_match(cited).replace(",", "")
    l_norm = _normalize_for_match(label).replace(",", "")
    if c_norm == l_norm or c_norm in l_norm or l_norm in c_norm:
        return True
    # Match e.g. "BNS Section 103" against "BNS 2023, Section 103", while never conflating section numbers
    c_tokens = set(re.findall(r"\w+", c_norm))
    l_tokens = set(re.findall(r"\w+", l_norm))
    nums_c = {t for t in c_tokens if any(ch.isdigit() for ch in t) and not _YEAR_RE.match(t)}
    nums_l = {t for t in l_tokens if any(ch.isdigit() for ch in t) and not _YEAR_RE.match(t)}
    if nums_c and not (nums_c <= nums_l):
        return False
    return len(c_tokens & l_tokens) >= min(3, len(c_tokens))


class CitationVerifier:
    """Verifies that cited statutes/cases exist in the DB index and quotes match retrieved chunks."""

    def verify(
        self,
        session: Session,
        answer_text: str,
        retrieved_chunks: list[RetrievedChunk],
    ) -> VerificationResult:
        citations = extract_citations(answer_text)
        quotes = _QUOTED_TEXT_RE.findall(answer_text)

        # Load all indexed citation labels from DB to validate existence in index
        indexed_labels = list(
            session.execute(select(Chunk.citation_label).distinct()).scalars().all()
        )
        retrieved_labels = [c.citation_label for c in retrieved_chunks]
        candidate_labels = list(dict.fromkeys(retrieved_labels + indexed_labels))

        verified_citations: list[str] = []
        unverified_citations: list[str] = []

        for cit in citations:
            if any(_citation_matches_label(cit, lbl) for lbl in candidate_labels):
                verified_citations.append(cit)
            else:
                unverified_citations.append(cit)

        norm_retrieved_texts = [_normalize_for_match(c.content) for c in retrieved_chunks]
        verified_quotes: list[str] = []
        quote_mismatches: list[str] = []

        for quote in quotes:
            q_norm = _normalize_for_match(quote).strip(" ,.;:")
            if q_norm and any(q_norm in body for body in norm_retrieved_texts):
                verified_quotes.append(quote)
            else:
                quote_mismatches.append(quote)

        total_checks = len(citations) + len(quotes)
        passed_checks = len(verified_citations) + len(verified_quotes)
        accuracy = (passed_checks / total_checks) if total_checks > 0 else 1.0
        passed = len(unverified_citations) == 0 and len(quote_mismatches) == 0

        return VerificationResult(
            passed=passed,
            verified_citations=verified_citations,
            unverified_citations=unverified_citations,
            verified_quotes=verified_quotes,
            quote_mismatches=quote_mismatches,
            citation_accuracy=accuracy,
        )
