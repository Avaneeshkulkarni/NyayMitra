"""Query language detection (English/Hindi/Marathi) and cross-lingual normalization."""

from __future__ import annotations

import re

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_MARATHI_CUES = frozenset(
    {"आहे", "आहेत", "काय", "माहिती", "माझी", "माझे", "हक्क", "योजना", "किंवा", "नाही", "अर्ज", "कलम", "सांगा", "महाराष्ट्र"}
)
_HINDI_CUES = frozenset(
    {"है", "हैं", "क्या", "जानकारी", "मेरा", "मेरी", "अधिकार", "धारा", "या", "नहीं", "आवेदन", "बताएं", "कानून", "सजा"}
)

# Cross-lingual legal term glossary mapping Hindi/Marathi terms to English statutory equivalents
_LEGAL_GLOSSARY: dict[str, str] = {
    "हत्या": "murder BNS 103",
    "खून": "murder BNS 103",
    "चोरी": "theft BNS 303",
    "धोखाधड़ी": "cheating BNS 318",
    "फसवणूक": "cheating BNS 318",
    "मानहानि": "defamation BNS 356",
    "अग्रिम जमानत": "anticipatory bail BNSS 482",
    "अटकपूर्व जामीन": "anticipatory bail BNSS 482",
    "जमानत": "bail BNSS",
    "जामीन": "bail BNSS",
    "एफआईआर": "FIR BNSS 173",
    "आरटीआई": "RTI Act 2005 Right to Information",
    "माहितीचा अधिकार": "RTI Act 2005 Right to Information",
    "सूचना का अधिकार": "RTI Act 2005 Right to Information",
    "ग्राहक": "consumer protection CPA 2019",
    "उपभोक्ता": "consumer protection CPA 2019",
    "डेटा संरक्षण": "personal data protection DPDP Act 2023",
    "गोपनीयता": "privacy Article 21 Puttaswamy",
    "मौलिक अधिकार": "fundamental rights Constitution",
    "मूलभूत हक्क": "fundamental rights Constitution",
    "किसान": "farmer PM-KISAN",
    "शेतकरी": "farmer PM-KISAN",
    "स्वास्थ्य बीमा": "health insurance Ayushman Bharat PM-JAY",
    "आरोग्य विमा": "health insurance Ayushman Bharat PM-JAY",
    "आवास": "housing PMAY",
    "घरकुल": "housing PMAY",
    "पेंशन": "pension Atal Pension Yojana",
    "पेन्शन": "pension Atal Pension Yojana",
    "लाडकी बहीण": "Majhi Ladki Bahin Yojana Maharashtra",
    "गिरफ्तारी": "arrest Article 22 BNSS 35",
    "अटक": "arrest Article 22 BNSS 35",
    "धारा": "Section",
    "कलम": "Section",
    "अनुच्छेद": "Article",
}


def detect_language(text: str) -> str:
    """Detect whether text is English ('en'), Hindi ('hi'), or Marathi ('mr')."""
    dev_chars = len(_DEVANAGARI_RE.findall(text))
    if dev_chars < 2:
        return "en"

    tokens = set(re.findall(r"[\u0900-\u097F]+", text))
    mr_hits = len(tokens & _MARATHI_CUES)
    hi_hits = len(tokens & _HINDI_CUES)
    if mr_hits > hi_hits:
        return "mr"
    return "hi"


def normalize_multilingual_query(query: str) -> tuple[str, str]:
    """Detect language and append normalized English legal terms for Hindi/Marathi queries."""
    lang = detect_language(query)
    if lang == "en":
        return query.strip(), lang

    expansions: list[str] = []
    for src_term, eng_equiv in _LEGAL_GLOSSARY.items():
        if src_term in query and eng_equiv not in expansions:
            expansions.append(eng_equiv)

    # Also extract bare section/article numbers present in Devanagari/Latin text
    nums = re.findall(r"\b\d+[A-Z]?\b", query)
    for num in nums:
        if num not in " ".join(expansions):
            expansions.append(num)

    normalized = f"{query.strip()} ({' '.join(expansions)})" if expansions else query.strip()
    return normalized, lang
