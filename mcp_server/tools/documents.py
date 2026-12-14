"""Document analysis MCP tools: contract review, compliance, NER, comparison, contradictions."""

from __future__ import annotations

from typing import Any

from mcp_server.context import get_pipeline, open_db_session
from rag.analysis.clauses import analyze_contract_text
from rag.analysis.comparator import compare_documents_semantic, detect_document_contradictions
from rag.analysis.compliance import check_document_compliance
from rag.analysis.ner import extract_legal_entities
from rag.verification.safety import MANDATORY_DISCLAIMER, detect_prompt_injection


def analyze_contract(document: str) -> dict[str, Any]:
    """Extract clauses, classify clause types, flag risky/unfair terms, and list missing clauses.

    Args:
        document: Raw text of the contract or agreement (treated as untrusted data, never logged).
    """
    injection_detected = detect_prompt_injection(document)
    analysis = analyze_contract_text(document)
    return {
        **analysis,
        "prompt_injection_sanitized": injection_detected,
        "source": "NyayaMitra Semantic Contract Analyzer (Indian Contract Act / DPDP / CPA rules)",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def check_compliance(document: str, framework: str = "DPDP Act") -> dict[str, Any]:
    """Check a document or policy against Indian statutory frameworks with clause-level citations.

    Args:
        document: Document or privacy/employment policy text (never logged).
        framework: Target legal framework ("DPDP Act", "IT Act", "Consumer Protection Act", "Labour Laws").
    """
    with open_db_session() as session:
        result = check_document_compliance(session, document, framework)

    return {
        **result,
        "source": "India Code Indexed Statutes & NyayaMitra Compliance Rules",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def extract_entities(document: str) -> dict[str, Any]:
    """Extract Indian legal entities: parties, courts, statutes, dates, monetary values, and obligations.

    Args:
        document: Legal document, notice, or judgment excerpt (never logged).
    """
    entities = extract_legal_entities(document)
    return {
        **entities,
        "source": "NyayaMitra Legal NER",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def compare_documents(doc_a: str, doc_b: str) -> dict[str, Any]:
    """Perform semantic clause-level comparison between two legal documents or contract versions.

    Args:
        doc_a: Baseline/original document text (never logged).
        doc_b: Revised/comparison document text (never logged).
    """
    pipeline = get_pipeline()
    diff_result = compare_documents_semantic(doc_a, doc_b, embedder=pipeline.embedder)
    return {
        **diff_result,
        "source": "NyayaMitra Semantic Comparator",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def detect_contradictions(document: str) -> dict[str, Any]:
    """Detect internal contradictions across clauses (conflicting notice periods, jurisdictions, caps).

    Args:
        document: Full contract or policy text (never logged).
    """
    result = detect_document_contradictions(document)
    return {
        **result,
        "source": "NyayaMitra Contradiction Detector",
        "disclaimer": MANDATORY_DISCLAIMER,
    }
