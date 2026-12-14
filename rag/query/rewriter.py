"""Legal query rewriting: old-to-new law alias expansion and multilingual normalization."""

from __future__ import annotations

import re

from rag.query.language import normalize_multilingual_query

_OLD_LAW_ALIASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bIPC\s*(?:Section\s*)?302\b", re.I), "BNS 2023 Section 103 murder"),
    (re.compile(r"\bIPC\s*(?:Section\s*)?300\b", re.I), "BNS 2023 Section 101 murder"),
    (re.compile(r"\bIPC\s*(?:Section\s*)?304A\b", re.I), "BNS 2023 Section 106 negligence"),
    (re.compile(r"\bIPC\s*(?:Section\s*)?378\b|\bIPC\s*(?:Section\s*)?379\b", re.I), "BNS 2023 Section 303 theft"),
    (re.compile(r"\bIPC\s*(?:Section\s*)?420\b", re.I), "BNS 2023 Section 318 cheating"),
    (re.compile(r"\bIPC\s*(?:Section\s*)?499\b|\bIPC\s*(?:Section\s*)?500\b", re.I), "BNS 2023 Section 356 defamation"),
    (re.compile(r"\bCrPC\s*(?:Section\s*)?154\b", re.I), "BNSS 2023 Section 173 FIR Zero FIR"),
    (re.compile(r"\bCrPC\s*(?:Section\s*)?438\b", re.I), "BNSS 2023 Section 482 anticipatory bail"),
    (re.compile(r"\bCrPC\s*(?:Section\s*)?482\b", re.I), "BNSS 2023 Section 528 inherent powers"),
    (re.compile(r"\b(?:IEA\s*)?(?:Section\s*)?65B\b", re.I), "BSA 2023 Section 63 electronic record"),
]


def rewrite_legal_query(query: str) -> tuple[str, str]:
    """Normalize multilingual query and expand IPC/CrPC/IEA references to BNS/BNSS/BSA aliases."""
    normalized, detected_lang = normalize_multilingual_query(query)
    additions: list[str] = []
    for pattern, expansion in _OLD_LAW_ALIASES:
        if pattern.search(normalized):
            additions.append(expansion)
    if additions:
        return f"{normalized} {' '.join(additions)}", detected_lang
    return normalized, detected_lang
