"""Legal Named Entity Recognition (parties, courts, statutes, dates, monetary values, obligations)."""

from __future__ import annotations

import re
from typing import Any

from rag.verification.safety import sanitize_untrusted_text

_PARTY_BETWEEN_RE = re.compile(
    r"\b(?:between|by\s+and\s+between)\s+([A-Z][A-Za-z0-9.,&\s]{2,60}?)\s+(?:\(|and\b)",
    re.MULTILINE,
)
_ORG_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9&.\s]{2,50}?\s+(?:Pvt\.?\s*Ltd\.?|Private\s+Limited|Limited|LLP|Inc\.?|Corporation|Authority|Board))\b"
)
_ROLE_PARTY_RE = re.compile(
    r"\b(Employer|Employee|Landlord|Tenant|Lessor|Lessee|Licensor|Licensee|Vendor|Client|Customer|Service\s+Provider|Data\s+Fiduciary|Data\s+Principal|First\s+Party|Second\s+Party)\b"
)
_COURT_RE = re.compile(
    r"\b(?:Supreme\s+Court\s+of\s+India|High\s+Court\s+of\s+[A-Z][A-Za-z]+(?:\s+(?:and|at|of)\s+[A-Z][A-Za-z]+|\s+[A-Z][A-Za-z]+)*|[A-Z][A-Za-z]{2,}\s+High\s+Court|District\s+(?:Court|Commission)|State\s+Commission|National\s+Commission|NCLT|NCLAT|SAT|Courts?\s+at\s+[A-Z][A-Za-z]+)\b"
)
_STATUTE_RE = re.compile(
    r"\b(?:(?:Constitution\s+of\s+India|Bharatiya\s+Nyaya\s+Sanhita|BNS|Bharatiya\s+Nagarik\s+Suraksha\s+Sanhita|BNSS|Bharatiya\s+Sakshya\s+Adhiniyam|BSA|Digital\s+Personal\s+Data\s+Protection\s+Act|DPDP\s+Act|Information\s+Technology\s+Act|IT\s+Act|Consumer\s+Protection\s+Act|CPA|Indian\s+Contract\s+Act|Arbitration\s+and\s+Conciliation\s+Act|POSH\s+Act|Right\s+to\s+Information\s+Act|RTI\s+Act|Limitation\s+Act|IPC|CrPC)(?:\s*,?\s*\d{4})?(?:\s*,?\s*(?:Section|Sec\.?|Article)\s*\d+[A-Z]?(?:\(\d+\))?)?|(?:Section|Article)\s+\d+[A-Z]?(?:\(\d+\))?\s+of\s+(?:the\s+)?[A-Z][A-Za-z\s,]{3,50}Act(?:\s*,?\s*\d{4})?)\b"
)
_DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s*,?\s*\d{4})\b",
    re.IGNORECASE,
)
_MONEY_RE = re.compile(
    r"(?:(?:Rs\.?|INR|₹)\s*[\d,]+(?:\.\d{1,2})?(?:\s*(?:lakh|lakhs|crore|crores|thousand))?|\b\d+(?:,\d+)*(?:\.\d+)?\s+(?:rupees|lakhs?|crores?)\b)",
    re.IGNORECASE,
)
_OBLIGATION_CUE_RE = re.compile(
    r"\b(?:shall|must|undertakes\s+to|agrees\s+to|is\s+liable\s+to|obligated\s+to|required\s+to)\b",
    re.IGNORECASE,
)


def _spacy_entities(text: str) -> tuple[list[str], list[str]]:
    """Use spaCy ORG/DATE enrichment when model is available locally; silently skip otherwise."""
    try:
        import spacy

        nlp = spacy.load("en_core_web_sm")
        doc = nlp(text[:100_000])
        orgs = [ent.text.strip() for ent in doc.ents if ent.label_ in {"ORG", "PERSON"}]
        dates = [ent.text.strip() for ent in doc.ents if ent.label_ == "DATE"]
        return orgs, dates
    except Exception:
        return [], []


def extract_legal_entities(document: str) -> dict[str, Any]:
    """Extract parties, courts, statutes, dates, monetary values, and obligations from legal text."""
    safe_doc = sanitize_untrusted_text(document)

    spacy_orgs, spacy_dates = _spacy_entities(safe_doc)

    parties_raw = (
        [m.strip(" ,.") for m in _PARTY_BETWEEN_RE.findall(safe_doc)]
        + [m.strip(" ,.") for m in _ORG_RE.findall(safe_doc)]
        + [m.strip() for m in _ROLE_PARTY_RE.findall(safe_doc)]
        + spacy_orgs
    )
    parties = list(dict.fromkeys(p for p in parties_raw if len(p) >= 2))

    courts = list(dict.fromkeys(m.strip() for m in _COURT_RE.findall(safe_doc)))
    statutes = list(
        dict.fromkeys(re.sub(r"\s+", " ", m).strip() for m in _STATUTE_RE.findall(safe_doc))
    )
    dates = list(
        dict.fromkeys(
            [m.strip() for m in _DATE_RE.findall(safe_doc)] + spacy_dates
        )
    )
    monetary_values = list(
        dict.fromkeys(re.sub(r"\s+", " ", m).strip() for m in _MONEY_RE.findall(safe_doc))
    )

    obligations: list[str] = []
    for sent in re.split(r"(?<=[.;])\s+|\n+", safe_doc):
        clean_sent = " ".join(sent.split()).strip()
        if len(clean_sent) >= 20 and _OBLIGATION_CUE_RE.search(clean_sent):
            obligations.append(clean_sent[:280])

    return {
        "parties": parties[:25],
        "courts": courts[:15],
        "statutes": statutes[:25],
        "dates": dates[:25],
        "monetary_values": monetary_values[:25],
        "obligations": obligations[:25],
    }
