"""Framework compliance checker (DPDP Act 2023, IT Act 2000, CPA 2019, Labour Laws)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from rag.analysis.clauses import split_clauses
from rag.retrieval.hybrid import search_hybrid
from rag.retrieval.types import RetrievalFilters
from rag.verification.safety import sanitize_untrusted_text


@dataclass(frozen=True, slots=True)
class ComplianceRule:
    rule_id: str
    requirement: str
    citation: str
    positive_cues: tuple[str, ...]
    violation_cues: tuple[str, ...]
    remediation: str


_FRAMEWORK_RULES: dict[str, list[ComplianceRule]] = {
    "dpdp": [
        ComplianceRule(
            rule_id="DPDP-NOTICE-5",
            requirement="Provide clear notice of personal data categories, processing purpose, and Data Protection Board grievance rights.",
            citation="DPDP Act 2023, Section 5",
            positive_cues=("notice", "purpose", "data protection board", "grievance"),
            violation_cues=("without notice", "undisclosed purpose"),
            remediation="Add a pre-consent notice specifying data fields, exact purpose, and grievance officer/Data Protection Board contact.",
        ),
        ComplianceRule(
            rule_id="DPDP-CONSENT-6",
            requirement="Obtain free, specific, informed, unconditional consent with an easy mechanism to withdraw consent.",
            citation="DPDP Act 2023, Section 6",
            positive_cues=("withdraw consent", "withdrawal", "affirmative consent", "opt-in"),
            violation_cues=("irrevocable consent", "cannot withdraw", "deemed consent for marketing"),
            remediation="Ensure consent is opt-in and allow withdrawal with ease comparable to giving consent.",
        ),
        ComplianceRule(
            rule_id="DPDP-SECURITY-8",
            requirement="Maintain reasonable security safeguards and notify the Board and affected individuals on personal data breach.",
            citation="DPDP Act 2023, Section 8",
            positive_cues=("security safeguard", "encryption", "breach notification", "notify", "intimation"),
            violation_cues=("no liability for data breach", "not responsible for breach"),
            remediation="Add technical security safeguards and mandatory personal data breach intimation obligations.",
        ),
        ComplianceRule(
            rule_id="DPDP-CHILDREN-9",
            requirement="Obtain verifiable parental consent before processing children's data and prohibit tracking/targeted ads for minors.",
            citation="DPDP Act 2023, Section 9",
            positive_cues=("parental consent", "verifiable consent", "minor", "child"),
            violation_cues=("track children", "targeted advertising to minors"),
            remediation="Require verifiable parental consent for users under 18 and bar behavioural tracking/targeted ads for children.",
        ),
        ComplianceRule(
            rule_id="DPDP-ERASURE-12",
            requirement="Honour Data Principal rights of correction, updating, and erasure of personal data.",
            citation="DPDP Act 2023, Section 12",
            positive_cues=("erasure", "delete", "correction", "update personal data"),
            violation_cues=("retain indefinitely", "never delete"),
            remediation="Include user rights to access, correct, and request erasure of personal data upon consent withdrawal.",
        ),
    ],
    "it_act": [
        ComplianceRule(
            rule_id="IT-43A-SECURITY",
            requirement="Implement reasonable security practices and procedures for sensitive personal data.",
            citation="IT Act 2000, Section 43",
            positive_cues=("security", "unauthorized access", "iso 27001", "safeguard"),
            violation_cues=("disclaim all data security", "no security guarantee"),
            remediation="Specify reasonable security controls and liability/remedies for unauthorized computer access or data damage.",
        ),
        ComplianceRule(
            rule_id="IT-79-INTERMEDIARY",
            requirement="Intermediary due diligence, grievance redressal, and takedown upon court/government order.",
            citation="IT Act 2000, Section 79",
            positive_cues=("due diligence", "grievance officer", "intermediary", "takedown"),
            violation_cues=("no takedown", "ignore court orders"),
            remediation="Publish intermediary due-diligence rules, Grievance Officer details, and lawful takedown workflow.",
        ),
    ],
    "consumer": [
        ComplianceRule(
            rule_id="CPA-RIGHTS-2(9)",
            requirement="Protect consumer rights to safety, transparent pricing/quality disclosures, and grievance redressal.",
            citation="CPA 2019, Section 2(9)",
            positive_cues=("refund", "replacement", "grievance", "quality", "transparent"),
            violation_cues=("no refund under any circumstances", "waives all consumer rights"),
            remediation="Remove blanket waivers of statutory consumer rights and clarify defect/refund redressal.",
        ),
        ComplianceRule(
            rule_id="CPA-JURISDICTION-34",
            requirement="Do not bar consumer access to District Consumer Disputes Redressal Commission where consumer resides.",
            citation="CPA 2019, Section 34",
            positive_cues=("consumer commission", "district commission", "statutory remedies"),
            violation_cues=("waive consumer forum", "barred from consumer court"),
            remediation="Acknowledge non-waivable statutory jurisdiction of Consumer Commissions under Section 34 CPA 2019.",
        ),
    ],
    "labour": [
        ComplianceRule(
            rule_id="LABOUR-SEC27-RESTRAINT",
            requirement="Avoid post-employment non-compete clauses void under Section 27, Indian Contract Act, 1872.",
            citation="Indian Contract Act, 1872 Section 27",
            positive_cues=("confidentiality", "non-solicitation", "during employment"),
            violation_cues=("non-compete after termination", "barred from working for any competitor for"),
            remediation="Limit non-compete restrictions strictly to the active term of employment; rely on confidentiality post-exit.",
        ),
        ComplianceRule(
            rule_id="LABOUR-POSH-TERMINATION",
            requirement="Provide fair notice/hearing on termination and workplace safety/POSH compliance.",
            citation="POSH Act, 2013 & Industrial/Labour Principles",
            positive_cues=("notice period", "posh", "internal complaints committee", "provident fund", "gratuity"),
            violation_cues=("terminate without notice or pay", "forfeit earned wages"),
            remediation="Specify mutual notice period or pay-in-lieu, protect earned wages, and reference Internal Committee/POSH policy.",
        ),
    ],
}


def _normalize_framework(framework: str) -> str:
    low = framework.strip().lower()
    if "dpdp" in low or "data" in low or "privacy" in low:
        return "dpdp"
    if "it" in low or "information tech" in low or "cyber" in low:
        return "it_act"
    if "consumer" in low or "cpa" in low:
        return "consumer"
    if "labour" in low or "labor" in low or "employ" in low:
        return "labour"
    return "dpdp"


def check_document_compliance(
    session: Session,
    document: str,
    framework: str,
) -> dict[str, Any]:
    """Check document clauses against an Indian statutory framework with clause-level citations."""
    safe_doc = sanitize_untrusted_text(document)
    norm_fw = _normalize_framework(framework)
    rules = _FRAMEWORK_RULES[norm_fw]
    clauses = split_clauses(safe_doc)

    findings: list[dict[str, Any]] = []
    passed_count = 0

    for rule in rules:
        matched_clauses: list[str] = []
        violating_clauses: list[str] = []

        for cl in clauses:
            cl_low = cl["text"].lower()
            if any(v in cl_low for v in rule.violation_cues):
                violating_clauses.append(cl["clause_id"])
            if any(p in cl_low for p in rule.positive_cues):
                matched_clauses.append(cl["clause_id"])

        # Retrieve grounding excerpt from indexed statutes when available
        retrieved = search_hybrid(
            session,
            f"{rule.citation} {rule.requirement}",
            filters=RetrievalFilters(doc_type="statute"),
            candidate_k=5,
            top_k=1,
        )
        statute_excerpt = retrieved[0].content[:220] if retrieved else None

        if violating_clauses:
            status = "non_compliant"
        elif matched_clauses:
            status = "compliant"
            passed_count += 1
        else:
            status = "missing"

        findings.append(
            {
                "rule_id": rule.rule_id,
                "status": status,
                "citation": rule.citation,
                "requirement": rule.requirement,
                "matched_clauses": matched_clauses,
                "violating_clauses": violating_clauses,
                "remediation": rule.remediation if status != "compliant" else None,
                "statutory_basis_excerpt": statute_excerpt,
            }
        )

    score = round(passed_count / max(len(rules), 1), 3)
    return {
        "framework": norm_fw,
        "compliance_score": score,
        "rules_checked": len(rules),
        "compliant_count": passed_count,
        "findings": findings,
    }


def _risk_priority(status: str, rule_id: str) -> str:
    if status == "non_compliant":
        if any(tag in rule_id for tag in ("CONSENT", "SECURITY", "SEC27", "RIGHTS")):
            return "Critical"
        return "High"
    if status == "missing":
        return "Medium"
    return "Low"


def check_multi_sector_compliance(
    session: Session,
    document: str,
    frameworks: list[str],
) -> dict[str, Any]:
    """Audit a document across multiple regulatory frameworks with risk priority tags and AI fixes."""
    selected = frameworks or ["DPDP Act", "IT Act", "Consumer Protection Act", "Labour Laws"]
    seen_fw: list[str] = []
    for fw in selected:
        nf = _normalize_framework(fw)
        if nf not in seen_fw:
            seen_fw.append(nf)

    clauses = {c["clause_id"]: c for c in split_clauses(sanitize_untrusted_text(document))}
    all_issues: list[dict[str, Any]] = []
    focus_areas: list[str] = []
    framework_summaries: list[dict[str, Any]] = []

    for fw_code in seen_fw:
        single = check_document_compliance(session, document, fw_code)
        fw_non_comp = 0
        for f in single["findings"]:
            status = str(f["status"])
            priority = _risk_priority(status, str(f["rule_id"]))
            if status != "compliant":
                fw_non_comp += 1
                loc_ids = f["violating_clauses"] or []
                loc_excerpts = [
                    clauses[cid]["text"][:160] for cid in loc_ids if cid in clauses
                ]
                all_issues.append(
                    {
                        "framework": fw_code,
                        "rule_id": f["rule_id"],
                        "status": status,
                        "risk_priority": priority,
                        "reference_code": f["citation"],
                        "issue_description": f["requirement"],
                        "clause_locations": loc_ids or ["Document-wide omission"],
                        "text_snippets": loc_excerpts,
                        "recommended_fix": f["remediation"],
                        "statutory_basis_excerpt": f["statutory_basis_excerpt"],
                    }
                )
        if fw_non_comp > 0:
            focus_areas.append(fw_code)
        framework_summaries.append(
            {
                "framework": fw_code,
                "compliance_score": single["compliance_score"],
                "issues_count": fw_non_comp,
            }
        )

    priority_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    all_issues.sort(key=lambda item: priority_order.get(item["risk_priority"], 3))

    return {
        "frameworks_checked": seen_fw,
        "non_compliance_issue_count": len(all_issues),
        "focus_areas": focus_areas,
        "framework_summaries": framework_summaries,
        "issues": all_issues,
    }
