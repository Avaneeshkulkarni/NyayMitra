"""Query intent routing (statute / case_law / scheme / document_analysis)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rag.retrieval.types import RetrievalFilters

_DOC_ANALYSIS_CUES = re.compile(
    r"\b(?:contract|agreement|clause|indemnity|non-compete|privacy\s+policy|compliance|contradiction|compare\s+documents)\b",
    re.IGNORECASE,
)
_SCHEME_CUES = re.compile(
    r"\b(?:scheme|yojana|subsidy|scholarship|pension|eligible|eligibility|pm-kisan|pmjay|ayushman|pmay|mudra|ujjwala|ladki\s+bahin|योजना|सब्सिडी|शिष्यवृत्ती|पेंशन|पेन्शन)\b",
    re.IGNORECASE,
)
_CASE_LAW_CUES = re.compile(
    r"\b(?:judgment|judgement|case\s+law|precedent|supreme\s+court|high\s+court|v\.|versus|scc|insc|air\s+\d{4}|overruled|ratio\s+decidendi|kesavananda|puttaswamy|maneka|arnesh|lalita|vishaka|shreya\s+singhal)\b",
    re.IGNORECASE,
)
_STATUTE_CUES = re.compile(
    r"\b(?:section|article|act|bns|bnss|bsa|ipc|crpc|constitution|dpdp|rti|cpa|limitation|statute|punishment|धारा|कलम|अनुच्छेद|अधिकार|कानून)\b",
    re.IGNORECASE,
)


@dataclass(slots=True)
class RoutedQuery:
    """Result of intent routing with suggested retrieval filters."""

    intent: str  # "statute" | "case_law" | "scheme" | "document_analysis" | "general"
    suggested_filters: RetrievalFilters


def route_intent(query: str) -> RoutedQuery:
    """Classify user intent and build metadata filters for targeted retrieval."""
    if _DOC_ANALYSIS_CUES.search(query):
        return RoutedQuery(intent="document_analysis", suggested_filters=RetrievalFilters())

    if _SCHEME_CUES.search(query):
        return RoutedQuery(
            intent="scheme",
            suggested_filters=RetrievalFilters(doc_type="scheme"),
        )

    if _CASE_LAW_CUES.search(query):
        return RoutedQuery(
            intent="case_law",
            suggested_filters=RetrievalFilters(doc_type="judgment"),
        )

    if _STATUTE_CUES.search(query):
        return RoutedQuery(
            intent="statute",
            suggested_filters=RetrievalFilters(doc_type="statute"),
        )

    return RoutedQuery(intent="general", suggested_filters=RetrievalFilters())
