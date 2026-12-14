"""Practical legal utility MCP tools: citation verify, limitation calculator, drafting, legal aid."""

from __future__ import annotations

import calendar
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from config.settings import get_settings
from mcp_server.context import open_db_session
from rag.retrieval.hybrid import search_hybrid
from rag.retrieval.types import RetrievalFilters
from rag.verification.citation_verifier import CitationVerifier, extract_citations
from rag.verification.safety import MANDATORY_DISCLAIMER, sanitize_untrusted_text

_LIMITATION_CACHE: dict[str, Any] | None = None

_LEGAL_AID_DIRECTORY: dict[str, dict[str, str]] = {
    "central": {
        "authority": "National Legal Services Authority (NALSA)",
        "helpline": "15100 (Toll-Free National Legal Aid Helpline)",
        "portal": "https://nalsa.gov.in",
        "address": "12/11, Jam Nagar House, Shahjahan Road, New Delhi - 110011",
    },
    "maharashtra": {
        "authority": "Maharashtra State Legal Services Authority (MSLSA)",
        "helpline": "15100 / 022-22691358",
        "portal": "https://legalservices.maharashtra.gov.in",
        "address": "105, High Court PWD Building, Fort, Mumbai - 400032 (plus District LSA at every District Court)",
    },
    "delhi": {
        "authority": "Delhi State Legal Services Authority (DSLSA)",
        "helpline": "1516 / 15100",
        "portal": "https://dslsa.org",
        "address": "Central Office, Patiala House Courts Complex, New Delhi - 110001",
    },
    "karnataka": {
        "authority": "Karnataka State Legal Services Authority (KSLSA)",
        "helpline": "15100 / 080-22111714",
        "portal": "https://kslsa.kar.nic.in",
        "address": "Nyaya Degula, H. Siddaiah Road, Bengaluru - 560027",
    },
    "uttar pradesh": {
        "authority": "Uttar Pradesh State Legal Services Authority (UPSLSA)",
        "helpline": "15100 / 0522-2287972",
        "portal": "https://upslsa.up.nic.in",
        "address": "3rd Floor, Jawahar Bhawan Annexe, Lucknow - 226001",
    },
    "tamil nadu": {
        "authority": "Tamil Nadu State Legal Services Authority (TNSLSA)",
        "helpline": "15100 / 044-25342441",
        "portal": "https://tnlegalservices.tn.gov.in",
        "address": "North Fort Road, High Court Campus, Chennai - 600104",
    },
}


def _load_limitation_periods() -> dict[str, Any]:
    global _LIMITATION_CACHE
    if _LIMITATION_CACHE is None:
        path: Path = get_settings().data_dir / "mappings" / "limitation_periods.json"
        _LIMITATION_CACHE = dict(json.loads(path.read_text(encoding="utf-8")).get("case_types", {}))
    return _LIMITATION_CACHE


def _add_years_safe(start: date, years: int) -> date:
    target_year = start.year + years
    last_day = calendar.monthrange(target_year, start.month)[1]
    return date(target_year, start.month, min(start.day, last_day))


def verify_citation(text: str) -> dict[str, Any]:
    """Validate that statutory sections and case citations mentioned in text exist in the indexed corpus.

    Args:
        text: Legal claim, answer, or excerpt containing section or case citations.
    """
    extracted = extract_citations(text)
    if not extracted:
        return {
            "citations_found": 0,
            "all_valid": True,
            "verified": [],
            "unverified": [],
            "message": "No explicit statutory or case citations detected in input text.",
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    verifier = CitationVerifier()
    with open_db_session() as session:
        result = verifier.verify(session, text, retrieved_chunks=[])

    return {
        "citations_found": len(extracted),
        "all_valid": len(result.unverified_citations) == 0,
        "verified": result.verified_citations,
        "unverified": result.unverified_citations,
        "citation_accuracy": round(
            len(result.verified_citations) / max(len(extracted), 1), 4
        ),
        "source": "NyayaMitra Indexed Corpus (India Code + AWS Open Data SC/HC)",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def calculate_limitation_period(case_type: str, event_date: str) -> dict[str, Any]:
    """Calculate the filing deadline under the Limitation Act, 1963 (or special statutes like CPA/RTI).

    Args:
        case_type: Case category key or description (e.g., "money_recovery_suit", "breach_of_contract", "consumer_complaint", "civil_appeal_high_court", "rti_first_appeal").
        event_date: Cause-of-action or order date in YYYY-MM-DD format.
    """
    periods = _load_limitation_periods()
    norm = case_type.strip().lower().replace(" ", "_")

    matched_key: str | None = norm if norm in periods else None
    if matched_key is None:
        for key, entry in periods.items():
            if norm in key or any(tok in key or tok in entry["label"].lower() for tok in norm.split("_") if len(tok) > 2):
                matched_key = key
                break

    if matched_key is None:
        return {
            "found": False,
            "case_type": case_type,
            "available_case_types": list(periods.keys()),
            "message": "Unrecognized case_type. Choose from available_case_types.",
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    start_dt = date.fromisoformat(event_date.strip())
    rule = periods[matched_key]
    years = int(rule.get("years") or 0)
    days = int(rule.get("days") or 0)

    # Under Limitation Act Section 12(1), the day from which period is reckoned is excluded
    deadline = _add_years_safe(start_dt, years) + timedelta(days=days)
    today = date.today()
    days_remaining = (deadline - today).days

    return {
        "found": True,
        "case_type": matched_key,
        "label": rule["label"],
        "event_date": start_dt.isoformat(),
        "limitation_period": f"{years} year(s), {days} day(s)",
        "deadline_date": deadline.isoformat(),
        "is_expired": days_remaining < 0,
        "days_remaining": days_remaining,
        "citation": rule["citation"],
        "notes": f"{rule['notes']} Under Section 5 of the Limitation Act, 1963, appeals/applications may seek condonation on sufficient cause.",
        "source": "Limitation Act, 1963 / Special Statutory Schedules",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def draft_legal_notice(
    sender_name: str,
    recipient_name: str,
    issue_summary: str,
    demand_or_relief: str,
    notice_days: int = 15,
    state: str = "Central",
) -> dict[str, Any]:
    """Generate a structured informational Legal Notice template grounded in retrieved Indian statutes.

    Args:
        sender_name: Name of the aggrieved party/sender (placeholder or name).
        recipient_name: Name of the opposite party/recipient.
        issue_summary: Factual summary of the grievance or breach.
        demand_or_relief: Specific action, refund, or compensation requested.
        notice_days: Days given to comply (default 15 days).
        state: Jurisdiction/state context.
    """
    safe_issue = sanitize_untrusted_text(issue_summary)
    safe_demand = sanitize_untrusted_text(demand_or_relief)

    with open_db_session() as session:
        chunks = search_hybrid(
            session,
            f"{safe_issue} {safe_demand}",
            filters=RetrievalFilters(doc_type="statute"),
            candidate_k=6,
            top_k=3,
        )

    citations = [c.citation_label for c in chunks]
    cit_text = ", ".join(citations) if citations else "Applicable Indian statutory provisions"
    today_str = date.today().isoformat()

    draft = (
        f"DRAFT LEGAL NOTICE (TEMPLATE — FOR REVIEW BY AN ADVOCATE)\n"
        f"Date: {today_str}\n"
        f"Jurisdiction: {state}\n\n"
        f"To,\n{recipient_name}\n[Recipient Address]\n\n"
        f"Subject: Legal Notice regarding {safe_issue[:100]}\n\n"
        f"Sir/Madam,\n\n"
        f"Under instructions from and on behalf of {sender_name} ('My Client' / 'Sender'), "
        f"this notice is served upon you as follows:\n\n"
        f"1. Facts: {safe_issue}\n"
        f"2. Statutory Basis Referenced: {cit_text}.\n"
        f"3. Demand / Relief Sought: You are hereby called upon to {safe_demand} within "
        f"{notice_days} days from the receipt of this notice, failing which the Sender reserves "
        f"the right to initiate appropriate civil/criminal/consumer proceedings as advised by counsel.\n\n"
        f"Sincerely,\n{sender_name}\n[Address & Contact]\n\n"
        f"---\n{MANDATORY_DISCLAIMER}"
    )

    return {
        "draft": draft,
        "retrieved_citations": citations,
        "source": "NyayaMitra Legal Drafting Templates + India Code",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def draft_rti_application(
    applicant_name: str,
    public_authority: str,
    information_sought: str,
    bpl_exempt: bool = False,
    life_or_liberty: bool = False,
) -> dict[str, Any]:
    """Generate an RTI application template under Section 6 of the Right to Information Act, 2005.

    Args:
        applicant_name: Citizen applicant name.
        public_authority: Name of the public authority / department.
        information_sought: Specific questions or records requested.
        bpl_exempt: True if applicant holds a BPL card (fee exempt under Section 7(5) proviso).
        life_or_liberty: True if information concerns life or liberty (48-hour response under Section 7(1) proviso).
    """
    safe_info = sanitize_untrusted_text(information_sought)
    with open_db_session() as session:
        chunks = search_hybrid(
            session,
            "RTI Act Section 6 Section 7 request disposal 30 days 48 hours",
            filters=RetrievalFilters(doc_type="statute", act="RTI"),
            candidate_k=5,
            top_k=3,
        )

    citations = [c.citation_label for c in chunks] or ["RTI Act 2005, Section 6", "RTI Act 2005, Section 7"]
    fee_line = (
        "Fee Exemption Claimed: Applicant belongs to Below Poverty Line (BPL) category under Section 7(5) RTI Act, 2005 (attach BPL certificate)."
        if bpl_exempt
        else "Application Fee: Rs. 10/- enclosed via IPO / Demand Draft / Court Fee Stamp / Online RTI Portal."
    )
    urgency_line = (
        "URGENT — LIFE OR LIBERTY PROVISO (Section 7(1)): Response requested within 48 hours."
        if life_or_liberty
        else "Statutory Disposal Timeline (Section 7(1)): 30 days from receipt of application."
    )

    draft = (
        f"APPLICATION UNDER SECTION 6(1) OF THE RIGHT TO INFORMATION ACT, 2005\n"
        f"Date: {date.today().isoformat()}\n\n"
        f"To,\nThe Central / State Public Information Officer (CPIO/SPIO),\n"
        f"{public_authority}\n[Office Address]\n\n"
        f"1. Name of Applicant: {applicant_name}\n"
        f"2. Correspondence Address: [Applicant Address & Email/Phone]\n"
        f"3. Particulars of Information Sought:\n{safe_info}\n\n"
        f"4. {fee_line}\n"
        f"5. {urgency_line}\n"
        f"6. Declaration: I am a citizen of India and the information sought does not fall under "
        f"exemptions of Section 8/9 of the RTI Act, 2005.\n\n"
        f"Signature of Applicant: {applicant_name}\n\n"
        f"---\nGrounded in: {', '.join(citations)}\n{MANDATORY_DISCLAIMER}"
    )

    return {
        "draft": draft,
        "retrieved_citations": citations,
        "source": "India Code (Right to Information Act, 2005)",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def draft_consumer_complaint(
    complainant_name: str,
    opposite_party: str,
    goods_or_service: str,
    defect_or_deficiency: str,
    claim_amount_inr: int,
    purchase_date: str,
) -> dict[str, Any]:
    """Generate a Consumer Complaint draft under the Consumer Protection Act, 2019 (Section 35).

    Args:
        complainant_name: Name of consumer complainant.
        opposite_party: Seller, manufacturer, or service provider name.
        goods_or_service: Description of product or service purchased.
        defect_or_deficiency: Nature of defect, unfair trade practice, or deficiency in service.
        claim_amount_inr: Value of consideration / compensation claimed in INR.
        purchase_date: Date of purchase or cause of action (YYYY-MM-DD).
    """
    if claim_amount_inr <= 5_000_000:
        forum = "District Consumer Disputes Redressal Commission (up to Rs. 50 lakh)"
    elif claim_amount_inr <= 20_000_000:
        forum = "State Consumer Disputes Redressal Commission (Rs. 50 lakh to Rs. 2 crore)"
    else:
        forum = "National Consumer Disputes Redressal Commission (above Rs. 2 crore)"

    limitation_info = calculate_limitation_period("consumer_complaint", purchase_date)
    safe_goods = sanitize_untrusted_text(goods_or_service)
    safe_def = sanitize_untrusted_text(defect_or_deficiency)

    draft = (
        f"BEFORE THE HON'BLE {forum.upper()}\n"
        f"COMPLAINT UNDER SECTION 35 OF THE CONSUMER PROTECTION ACT, 2019\n\n"
        f"Complainant: {complainant_name}\n"
        f"Versus\n"
        f"Opposite Party: {opposite_party}\n\n"
        f"1. Goods/Service Purchased: {safe_goods} on {purchase_date}.\n"
        f"2. Deficiency / Defect / Unfair Trade Practice: {safe_def}\n"
        f"3. Jurisdiction (Section 34 CPA 2019): Filed before {forum} where the Complainant resides/works or cause of action arose.\n"
        f"4. Limitation (Section 69 CPA 2019): Statutory 2-year limitation expires on {limitation_info.get('deadline_date')}.\n"
        f"5. Relief Claimed: Refund/replacement/compensation amounting to Rs. {claim_amount_inr:,} plus litigation costs.\n\n"
        f"Complainant Signature: {complainant_name}\n\n"
        f"---\nGrounded in: CPA 2019, Section 2(9), Section 34, Section 69\n{MANDATORY_DISCLAIMER}"
    )

    return {
        "draft": draft,
        "recommended_forum": forum,
        "limitation_deadline": limitation_info.get("deadline_date"),
        "retrieved_citations": ["CPA 2019, Section 2(9)", "CPA 2019, Section 34", "CPA 2019, Section 69"],
        "source": "India Code (Consumer Protection Act, 2019)",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def find_legal_aid(state: str = "Central", issue: str = "") -> dict[str, Any]:
    """Provide NALSA/SLSA/DLSA free legal aid contact details and eligibility under Article 39A & LSA Act 1987.

    Args:
        state: State name (e.g., "Maharashtra", "Delhi", "Karnataka", or "Central").
        issue: Optional brief description of legal issue.
    """
    key = state.strip().lower()
    state_entry = _LEGAL_AID_DIRECTORY.get(key)
    national_entry = _LEGAL_AID_DIRECTORY["central"]

    return {
        "state": state,
        "issue_noted": sanitize_untrusted_text(issue)[:160] if issue else None,
        "national_authority": national_entry,
        "state_authority": state_entry
        or {
            "authority": f"{state} State Legal Services Authority (SLSA) & District LSA (DLSA)",
            "helpline": "15100 (National Legal Aid Helpline)",
            "portal": "https://nalsa.gov.in",
            "address": f"Contact the District Legal Services Authority (DLSA) desk at the local District Court complex in {state}.",
        },
        "free_legal_aid_eligibility": [
            "Women and children",
            "Members of Scheduled Castes (SC) or Scheduled Tribes (ST)",
            "Industrial workmen, persons with disabilities, victims of trafficking or disaster",
            "Persons in custody / undertrials",
            "Persons whose annual income is below the prescribed State/NALSA ceiling (typically Rs. 1 lakh to Rs. 5 lakh depending on State rules)",
        ],
        "constitutional_and_statutory_basis": [
            "Constitution of India, Article 39A (Equal justice and free legal aid)",
            "Legal Services Authorities Act, 1987, Section 12",
        ],
        "source": "NALSA / Constitution of India Article 39A",
        "disclaimer": MANDATORY_DISCLAIMER,
    }
