"""Government scheme MCP tools: find_schemes, check_scheme_eligibility, get_application_steps."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from db.models import Scheme
from mcp_server.context import get_pipeline, open_db_session
from rag.retrieval.types import RetrievalFilters
from rag.verification.safety import MANDATORY_DISCLAIMER


def find_schemes(
    need: str,
    state: str = "Central",
    language: str = "en",
) -> dict[str, Any]:
    """Search central and state government welfare schemes matching a citizen's need.

    Args:
        need: Description of need (e.g., "farmer income support", "health insurance", "girl child savings").
        state: State name or "Central" (searches Central schemes plus state-specific schemes when state != "Central").
        language: Preferred language code ("en", "hi", "mr").
    """
    pipeline = get_pipeline()
    with open_db_session() as session:
        # First search state-specific if state != Central, plus Central schemes
        filters = RetrievalFilters(doc_type="scheme")
        chunks, low_conf = pipeline.retrieve(session, need, filters=filters, top_k=10)

        if state.lower() != "central":
            filtered = [
                c
                for c in chunks
                if str(c.metadata.get("state") or "Central").lower() in {state.lower(), "central"}
            ]
        else:
            filtered = chunks

        top_chunks = filtered[:5]
        resp = pipeline.answer(
            session,
            f"{need} (state: {state})",
            filters=filters,
            output_language=language,
            top_k=5,
        )

    return {
        "need": need,
        "state": state,
        "language": language,
        "answer": resp.answer,
        "refused": resp.refused and low_conf,
        "schemes": [
            {
                "scheme_id": c.metadata.get("scheme_id") or c.section_ref,
                "name": c.metadata.get("name") or c.heading,
                "state": c.metadata.get("state"),
                "ministry": c.metadata.get("ministry"),
                "category": c.metadata.get("category"),
                "official_url": c.metadata.get("official_url"),
                "score": round(c.rerank_score, 4),
                "source": c.source_name,
                "last_updated": c.last_fetched,
            }
            for c in top_chunks
        ],
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def check_scheme_eligibility(
    age: int,
    income: int,
    state: str = "Central",
    category: str = "General",
    occupation: str = "",
    gender: str = "",
    landholding: bool | None = None,
    income_tax_payer: bool | None = None,
) -> dict[str, Any]:
    """Evaluate user profile against indexed scheme eligibility rules without logging personal data.

    Args:
        age: Applicant age in years.
        income: Annual family income in INR.
        state: State of residence (e.g., "Maharashtra", "Central").
        category: Social/economic category (e.g., "General", "SC", "ST", "OBC", "EWS", "BPL").
        occupation: Primary occupation (e.g., "farmer", "student", "entrepreneur").
        gender: Gender ("female", "male", "other", or empty if unspecified).
        landholding: Whether family holds cultivable agricultural land.
        income_tax_payer: Whether applicant/family pays income tax.
    """
    with open_db_session() as session:
        schemes = list(session.execute(select(Scheme)).scalars().all())

    eligible_schemes: list[dict[str, Any]] = []
    ineligible_summary: list[dict[str, Any]] = []

    state_low = state.strip().lower()
    cat_low = category.strip().lower()
    occ_low = occupation.strip().lower()
    gen_low = gender.strip().lower()

    for scheme in schemes:
        rules = dict(scheme.eligibility_rules or {})
        reasons: list[str] = []
        failed_reasons: list[str] = []

        # State check
        allowed_states = [s.lower() for s in rules.get("states", [])]
        if scheme.state.lower() != "central" and scheme.state.lower() != state_low:
            failed_reasons.append(f"Restricted to state: {scheme.state}")
        elif allowed_states and state_low not in allowed_states and state_low != "central":
            failed_reasons.append(f"Restricted to states: {', '.join(rules['states'])}")
        else:
            reasons.append(f"Jurisdiction matches ({scheme.state})")

        # Age checks (handle universal senior citizen rule if present)
        senior_age = rules.get("senior_citizen_universal_age")
        is_universal_senior = bool(senior_age and age >= int(senior_age))
        if not is_universal_senior:
            if "min_age" in rules and age < int(rules["min_age"]):
                failed_reasons.append(f"Minimum age is {rules['min_age']}")
            if "max_age" in rules and age > int(rules["max_age"]):
                failed_reasons.append(f"Maximum age is {rules['max_age']}")

        # Income check
        if not is_universal_senior and "max_income" in rules and income > int(rules["max_income"]):
            failed_reasons.append(f"Annual income exceeds limit of Rs. {rules['max_income']:,}")

        # Gender check
        if "gender" in rules:
            req_gender = str(rules["gender"]).lower()
            if gen_low and gen_low != req_gender:
                failed_reasons.append(f"Restricted to {rules['gender']} applicants")
            elif not gen_low:
                failed_reasons.append(f"Requires gender={rules['gender']}")

        # Income-tax payer exclusion
        if rules.get("excludes_income_tax_payer") and income_tax_payer is True:
            failed_reasons.append("Excludes income-tax payers")

        # Landholding requirement
        if rules.get("landholding_required") and landholding is False:
            failed_reasons.append("Requires cultivable landholding")

        # Occupation check
        allowed_occs = [o.lower() for o in rules.get("occupations", [])]
        if allowed_occs:
            if occ_low and not any(o in occ_low or occ_low in o for o in allowed_occs):
                failed_reasons.append(f"Targets occupations: {', '.join(rules['occupations'])}")
            elif not occ_low:
                failed_reasons.append(f"Requires occupation in: {', '.join(rules['occupations'])}")

        # Category / Stand-Up India OR rule
        if rules.get("gender_or_category_rule") == "Woman OR SC/ST":
            if gen_low != "female" and cat_low not in {"sc", "st"}:
                failed_reasons.append("Requires woman entrepreneur or SC/ST category")
        elif "categories" in rules:
            allowed_cats = [c.lower() for c in rules["categories"]]
            if cat_low and cat_low not in allowed_cats and "general" not in allowed_cats:
                failed_reasons.append(f"Targets categories: {', '.join(rules['categories'])}")

        record = {
            "scheme_id": scheme.id,
            "name": scheme.name,
            "state": scheme.state,
            "ministry": scheme.ministry,
            "benefits": scheme.benefits,
            "documents_required": scheme.documents_required,
            "official_url": scheme.official_url,
            "last_updated": scheme.last_fetched.date().isoformat() if scheme.last_fetched else None,
        }
        if not failed_reasons:
            record["matched_criteria"] = reasons or ["Matches profile criteria"]
            eligible_schemes.append(record)
        else:
            ineligible_summary.append(
                {"scheme_id": scheme.id, "name": scheme.name, "reasons": failed_reasons}
            )

    return {
        "eligible_count": len(eligible_schemes),
        "eligible_schemes": eligible_schemes,
        "not_matched": ineligible_summary,
        "source": "myScheme National Platform / Official Scheme Rules",
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def get_application_steps(scheme_id: str) -> dict[str, Any]:
    """Retrieve required documents and step-by-step application instructions for a scheme.

    Args:
        scheme_id: Scheme ID (e.g., "pm-kisan", "ayushman-bharat-pmjay") or scheme name.
    """
    target = scheme_id.strip().lower()
    with open_db_session() as session:
        scheme = session.get(Scheme, target)
        if scheme is None:
            all_schemes = list(session.execute(select(Scheme)).scalars().all())
            for candidate in all_schemes:
                if target in candidate.id.lower() or target in candidate.name.lower():
                    scheme = candidate
                    break

    if scheme is None:
        return {
            "found": False,
            "scheme_id": scheme_id,
            "message": f"Scheme '{scheme_id}' was not found in the indexed catalog.",
            "disclaimer": MANDATORY_DISCLAIMER,
        }

    return {
        "found": True,
        "scheme_id": scheme.id,
        "name": scheme.name,
        "state": scheme.state,
        "ministry": scheme.ministry,
        "summary": scheme.summary,
        "documents_required": scheme.documents_required,
        "application_steps": scheme.application_steps,
        "benefits": scheme.benefits,
        "official_url": scheme.official_url,
        "source": "myScheme National Platform",
        "last_updated": scheme.last_fetched.date().isoformat() if scheme.last_fetched else None,
        "disclaimer": MANDATORY_DISCLAIMER,
    }
