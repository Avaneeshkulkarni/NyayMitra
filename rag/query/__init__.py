"""Query processing package: language detection, routing, and legal query rewriting."""

from rag.query.language import detect_language, normalize_multilingual_query
from rag.query.rewriter import rewrite_legal_query
from rag.query.router import RoutedQuery, route_intent

__all__ = [
    "RoutedQuery",
    "detect_language",
    "normalize_multilingual_query",
    "route_intent",
    "rewrite_legal_query",
]
