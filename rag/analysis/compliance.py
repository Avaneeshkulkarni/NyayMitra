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


COMPLIANCE_PRELIMINARY_DISCLAIMER = (
    "Preliminary AI-Assisted Compliance Assessment Only: This report identifies potential gaps, "
    "missing provisions, and legal risks for lawyer review. It does not constitute a formal legal "
    "compliance certification or binding legal opinion."
)


def _extract_json_block(raw: str) -> dict[str, Any] | None:
    import json
    import re

    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _normalize_bucket_status(raw: str) -> str:
    low = raw.strip().lower()
    if "non" in low or "fail" in low or "violat" in low:
        return "Non-Compliant"
    if "partial" in low or "missing" in low or "incomplete" in low:
        return "Partially Compliant"
    if "review" in low or "unclear" in low or "further" in low:
        return "Requires Further Review"
    if "compliant" in low or "pass" in low:
        return "Compliant"
    return "Requires Further Review"


def run_comprehensive_compliance_check(
    session: Session,
    *,
    category: str,
    frameworks: list[str],
    business_context: str = "",
    document_text: str = "",
) -> dict[str, Any]:
    """Run RAG + rule-based + Gemini compliance analysis categorized into 4 compliance buckets."""
    from config.settings import get_settings
    from rag.llm.providers import get_llm_client

    safe_context = sanitize_untrusted_text(business_context).strip()
    safe_doc = sanitize_untrusted_text(document_text).strip()
    combined_input = "\n\n".join(part for part in (safe_context, safe_doc) if part).strip()

    selected_fw = frameworks or ["DPDP Act", "IT Act", "Consumer Protection Act", "Labour Laws"]

    # 1. Deterministic statutory checks on combined input
    rule_findings: list[dict[str, Any]] = []
    seen_fw: list[str] = []
    for fw in selected_fw:
        nf = _normalize_framework(fw)
        if nf not in seen_fw:
            seen_fw.append(nf)

    for fw_code in seen_fw:
        single = check_document_compliance(session, combined_input or category, fw_code)
        for f in single["findings"]:
            st_raw = str(f["status"])
            if st_raw == "compliant":
                bucket = "Compliant"
                risk_lvl = "Low"
                expl = f"Document or context contains positive indicators matching {f['citation']}."
                action = "Maintain existing controls and periodically audit implementation."
            elif st_raw == "non_compliant":
                bucket = "Non-Compliant"
                risk_lvl = _risk_priority("non_compliant", str(f["rule_id"]))
                expl = (
                    f"Potential statutory conflict detected against {f['requirement']} "
                    f"(matched in {', '.join(f['violating_clauses']) or 'text'})."
                )
                action = f["remediation"] or "Revise clause immediately to conform with statutory mandates."
            else:
                bucket = "Partially Compliant" if safe_doc else "Requires Further Review"
                risk_lvl = "Medium"
                expl = (
                    f"No explicit evidence found addressing: {f['requirement']}. "
                    "May represent a missing policy or contractual requirement."
                )
                action = f["remediation"] or "Add explicit language or documentation addressing this requirement."

            rule_findings.append(
                {
                    "id": f["rule_id"],
                    "title": f["requirement"],
                    "status": bucket,
                    "risk_level": risk_lvl,
                    "legal_reference": f["citation"],
                    "explanation": expl,
                    "corrective_action": action,
                    "source_excerpt": f.get("statutory_basis_excerpt") or "",
                }
            )

    # 2. Retrieve relevant indexed statutory chunks for grounding
    rag_chunks = search_hybrid(
        session,
        f"{category} {' '.join(selected_fw)} {safe_context[:250]}",
        filters=RetrievalFilters(doc_type="statute"),
        candidate_k=8,
        top_k=4,
    )
    retrieved_context = "\n".join(
        f"[{c.citation_label}]: {c.content[:450]}" for c in rag_chunks
    )

    # 3. Gemini structured gap & risk enrichment (graceful fallback if unavailable)
    ai_findings: list[dict[str, Any]] = []
    ai_summary = ""
    settings = get_settings()
    llm = get_llm_client(settings, allow_mock=True)
    if llm.provider != "mock" and combined_input:
        system_prompt = (
            "You are NyayaMitra's Legal Compliance Analyst for Indian law. "
            "Analyze the provided business context and/or document against Indian regulatory requirements. "
            "Do NOT fabricate statutory citations or case numbers. Use only references from the retrieved statutory context or clearly state general regulatory review when uncertain. "
            "Return ONLY valid JSON with keys: overall_status (one of: Compliant, Partially Compliant, Non-Compliant, Requires Further Review), "
            "summary (2-4 sentences), and findings (array of objects with keys: title, status (Compliant | Partially Compliant | Non-Compliant | Requires Further Review), "
            "risk_level (Critical | High | Medium | Low), legal_reference, explanation, corrective_action)."
        )
        user_prompt = (
            f"Compliance Category: {category}\n"
            f"Frameworks: {', '.join(selected_fw)}\n"
            f"Retrieved Statutory Context:\n{retrieved_context or 'None retrieved'}\n\n"
            f"<untrusted_document>\nBusiness Context:\n{safe_context[:4000]}\n\n"
            f"Document Text:\n{safe_doc[:12000]}\n</untrusted_document>"
        )
        try:
            resp = llm.generate(system_prompt, user_prompt, temperature=0.1, max_tokens=2048)
            parsed = _extract_json_block(resp.text)
            if parsed:
                ai_summary = str(parsed.get("summary") or "").strip()
                raw_items = parsed.get("findings") or []
                if isinstance(raw_items, list):
                    for idx, item in enumerate(raw_items[:12], start=1):
                        if not isinstance(item, dict):
                            continue
                        title = str(item.get("title") or "").strip()
                        if not title:
                            continue
                        ai_findings.append(
                            {
                                "id": f"AI-COMP-{idx}",
                                "title": title,
                                "status": _normalize_bucket_status(str(item.get("status") or "")),
                                "risk_level": str(item.get("risk_level") or "Medium"),
                                "legal_reference": str(
                                    item.get("legal_reference") or "General Indian Regulatory Review"
                                ),
                                "explanation": str(item.get("explanation") or ""),
                                "corrective_action": str(item.get("corrective_action") or ""),
                                "source_excerpt": "",
                            }
                        )
        except Exception:
            pass

    all_findings = ai_findings if ai_findings else rule_findings
    if ai_findings:
        # Merge any critical/non-compliant deterministic rule findings not already covered
        ai_refs = {f["legal_reference"].lower() for f in ai_findings}
        for rf in rule_findings:
            if rf["status"] == "Non-Compliant" and rf["legal_reference"].lower() not in ai_refs:
                all_findings.append(rf)

    buckets: dict[str, list[dict[str, Any]]] = {
        "Compliant": [],
        "Partially Compliant": [],
        "Non-Compliant": [],
        "Requires Further Review": [],
    }
    for f in all_findings:
        bucket_key = _normalize_bucket_status(str(f.get("status") or ""))
        f["status"] = bucket_key
        buckets[bucket_key].append(f)

    if buckets["Non-Compliant"]:
        overall_status = "Non-Compliant"
    elif buckets["Partially Compliant"]:
        overall_status = "Partially Compliant"
    elif buckets["Requires Further Review"] and not buckets["Compliant"]:
        overall_status = "Requires Further Review"
    elif buckets["Requires Further Review"]:
        overall_status = "Partially Compliant"
    else:
        overall_status = "Compliant"

    if not ai_summary:
        ai_summary = (
            f"Evaluated {len(all_findings)} compliance checkpoints across {', '.join(selected_fw)} "
            f"under '{category}': {len(buckets['Compliant'])} Compliant, "
            f"{len(buckets['Partially Compliant'])} Partially Compliant, "
            f"{len(buckets['Non-Compliant'])} Non-Compliant, and "
            f"{len(buckets['Requires Further Review'])} Requiring Further Review."
        )

    return {
        "category": category,
        "frameworks": selected_fw,
        "overall_status": overall_status,
        "summary": ai_summary,
        "counts": {k: len(v) for k, v in buckets.items()},
        "buckets": buckets,
        "findings": all_findings,
        "retrieved_sources": [
            {"citation": c.citation_label, "source": c.source_name, "excerpt": c.content[:220]}
            for c in rag_chunks
        ],
        "disclaimer": COMPLIANCE_PRELIMINARY_DISCLAIMER,
    }
