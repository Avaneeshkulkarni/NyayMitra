
"""Intelligent Legal Document Analyzer with structure preservation, 5-color highlighting, and exports."""

from __future__ import annotations

import io
import json
import re
import textwrap
from html import escape
from typing import Any

from config.settings import get_settings
from rag.analysis.clauses import (
    analyze_contract_text,
    classify_clause,
    score_clause_risk,
    split_clauses,
)
from rag.analysis.comparator import detect_document_contradictions
from rag.analysis.ner import extract_legal_entities
from rag.llm.providers import get_llm_client
from rag.verification.safety import MANDATORY_DISCLAIMER, sanitize_untrusted_text

HIGHLIGHT_LEGEND: dict[str, dict[str, str]] = {
    "red": {
        "label": "Critical Risks / Problematic Clauses",
        "hex": "#FCA5A5",
        "bg_light": "#FEE2E2",
        "border": "#DC2626",
    },
    "orange": {
        "label": "Important Obligations / Concerning Provisions",
        "hex": "#FDBA74",
        "bg_light": "#FFEDD5",
        "border": "#EA580C",
    },
    "yellow": {
        "label": "Important Dates, Deadlines & Conditions",
        "hex": "#FDE047",
        "bg_light": "#FEF9C3",
        "border": "#CA8A04",
    },
    "blue": {
        "label": "Key Info, Parties & Legal References",
        "hex": "#93C5FD",
        "bg_light": "#DBEAFE",
        "border": "#2563EB",
    },
    "green": {
        "label": "Satisfactory / Balanced Clauses",
        "hex": "#86EFAC",
        "bg_light": "#DCFCE7",
        "border": "#16A34A",
    },
}

_COLOR_PRIORITY = {"red": 5, "orange": 4, "yellow": 3, "blue": 2, "green": 1}

_CONDITION_DATE_RE = re.compile(
    r"(?:\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|"
    r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s*,?\s*\d{4}\b|"
    r"\bwithin\s+\d+\s+(?:days?|months?|years?|business\s+days?)\b|"
    r"\bprior\s+written\s+notice\s+of\s+\d+\s+(?:days?|months?)\b|"
    r"\b(?:subject\s+to|provided\s+that|condition\s+precedent|not\s+later\s+than)\b[^.;\n]{0,80})",
    re.IGNORECASE,
)

_OBLIGATION_SENTENCE_RE = re.compile(
    r"[^.\n]*(?:\b(?:shall|must|undertakes\s+to|agrees\s+to|is\s+liable\s+to|warrants|covenants)\b)[^.\n]*\.?",
    re.IGNORECASE,
)

_LEGAL_TERMS_GLOSSARY: list[tuple[str, str]] = [
    ("indemnify", "Indemnity: A contractual obligation where one party agrees to compensate the other for specified losses, damages, or third-party claims."),
    ("non-compete", "Non-Compete: A restriction barring a party from working in a competing business; post-termination restraints are generally void under Section 27 of the Indian Contract Act, 1872."),
    ("force majeure", "Force Majeure: Excuses non-performance caused by extraordinary unforeseen events beyond a party's reasonable control (e.g., natural disasters, war, government lockdowns)."),
    ("jurisdiction", "Jurisdiction / Governing Law: Designates which country/city's courts and laws govern disputes arising under the document."),
    ("arbitration", "Arbitration: Private dispute resolution mechanism outside regular courts, governed in India by the Arbitration and Conciliation Act, 1996."),
    ("limitation of liability", "Limitation of Liability: Caps the maximum financial damages a party can be held liable to pay under the contract."),
    ("confidential", "Confidentiality / NDA: Requires parties to keep proprietary or sensitive non-public information secret and restricts unauthorized disclosure."),
    ("termination", "Termination: Specifies the grounds, notice period, and cure rights under which parties may end the agreement early."),
    ("data fiduciary", "Data Fiduciary (DPDP Act 2023): An entity that determines the purpose and means of processing personal data and owes statutory notice/security duties."),
    ("irrevocable", "Irrevocable: Rights or consent stated as permanent and unable to be withdrawn—which can conflict with DPDP Act Section 6 consent-withdrawal rights."),
    ("severability", "Severability: Preserves the remainder of the agreement if any single clause is held invalid or unenforceable by a court."),
    ("consideration", "Consideration: The price, fee, or mutual value exchanged between parties required for a valid contract under Section 2(d) of the Indian Contract Act, 1872."),
]


def extract_structured_document(filename: str, raw_bytes: bytes) -> tuple[str, list[dict[str, Any]], str]:
    """Extract text + layout blocks (heading, list_item, paragraph) from PDF, DOCX, or TXT."""
    lower = filename.lower()
    raw_blocks: list[tuple[str, str]] = []
    fmt = "txt"

    if lower.endswith(".docx"):
        fmt = "docx"
        from docx import Document as DocxDocument

        doc = DocxDocument(io.BytesIO(raw_bytes))
        for p in doc.paragraphs:
            txt = p.text.strip()
            if not txt:
                continue
            style_name = (p.style.name or "").lower() if p.style else ""
            if "heading" in style_name or "title" in style_name:
                kind = "heading"
            elif "list" in style_name or re.match(r"^(?:[-•*]|\d+[.)])\s+", txt):
                kind = "list_item"
            else:
                kind = "paragraph"
            raw_blocks.append((kind, txt))
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    raw_blocks.append(("paragraph", " | ".join(cells)))
    elif lower.endswith(".pdf"):
        fmt = "pdf"
        import fitz  # PyMuPDF

        with fitz.open(stream=raw_bytes, filetype="pdf") as pdf:
            for page_idx, page in enumerate(pdf, start=1):
                blocks = page.get_text("blocks")
                blocks.sort(key=lambda b: (round(b[1], 1), round(b[0], 1)))
                for b in blocks:
                    txt = " ".join(line.strip() for line in str(b[4]).splitlines() if line.strip()).strip()
                    if not txt:
                        continue
                    kind = _infer_block_kind(txt)
                    raw_blocks.append((kind, txt))
                if page_idx < len(pdf):
                    raw_blocks.append(("page_break", f"--- Page {page_idx + 1} ---"))
    else:
        fmt = "md" if lower.endswith(".md") else "txt"
        text_raw = raw_bytes.decode("utf-8", errors="ignore")
        raw_blocks = _text_to_blocks(text_raw)

    return _assemble_blocks(raw_blocks) + (fmt,)


def extract_blocks_from_text(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Build structured layout blocks and normalized original_text from pasted text."""
    return _assemble_blocks(_text_to_blocks(text))


def _infer_block_kind(txt: str) -> str:
    if len(txt) <= 90 and (txt.isupper() or re.match(r"^(?:ARTICLE|SECTION|CLAUSE|PART)\s+\d+", txt, re.I)):
        return "heading"
    if re.match(r"^(?:\d+(?:\.\d+)*[.)]|[-•*]|\([a-z0-9]+\))\s+", txt):
        return "list_item"
    return "paragraph"


def _text_to_blocks(text: str) -> list[tuple[str, str]]:
    clean = sanitize_untrusted_text(text.replace("\r\n", "\n").replace("\r", "\n")).strip()
    if not clean:
        return []
    blocks: list[tuple[str, str]] = []
    for para in re.split(r"\n{2,}", clean):
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        if not lines:
            continue
        if len(lines) > 1 and all(re.match(r"^(?:\d+(?:\.\d+)*[.)]|[-•*])\s+", ln) for ln in lines):
            for ln in lines:
                blocks.append(("list_item", ln))
        elif len(lines) > 1 and len(lines[0]) <= 80 and not lines[0].endswith("."):
            blocks.append(("heading", lines[0]))
            blocks.append((_infer_block_kind(" ".join(lines[1:])), " ".join(lines[1:])))
        else:
            joined = " ".join(lines)
            blocks.append((_infer_block_kind(joined), joined))
    return blocks


def _assemble_blocks(raw_blocks: list[tuple[str, str]]) -> tuple[str, list[dict[str, Any]]]:
    parts: list[str] = []
    structured: list[dict[str, Any]] = []
    cursor = 0
    for idx, (kind, txt) in enumerate(raw_blocks, start=1):
        clean_txt = txt.strip()
        if not clean_txt:
            continue
        if parts:
            parts.append("\n\n")
            cursor += 2
        start = cursor
        parts.append(clean_txt)
        cursor += len(clean_txt)
        structured.append(
            {
                "block_id": f"B{idx}",
                "kind": kind,
                "text": clean_txt,
                "start": start,
                "end": cursor,
            }
        )
    return "".join(parts), structured


def _find_best_span(original_text: str, snippet: str) -> tuple[int, int] | None:
    target = snippet.strip()
    if len(target) < 4:
        return None
    idx = original_text.find(target)
    if idx != -1:
        return idx, idx + len(target)
    low_idx = original_text.lower().find(target.lower())
    if low_idx != -1:
        return low_idx, low_idx + len(target)
    # Try normalized first 70 chars anchor
    anchor = " ".join(target.split())[:70]
    if len(anchor) >= 12:
        m = re.search(re.escape(anchor).replace(r"\ ", r"\s+"), original_text, re.IGNORECASE)
        if m:
            return m.start(), min(len(original_text), m.start() + len(target))
    return None


def _resolve_overlaps(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep highest-priority non-overlapping spans sorted by start offset."""
    # Sort by priority desc, then span length desc (or earlier start)
    ordered = sorted(
        spans,
        key=lambda s: (_COLOR_PRIORITY.get(s["color"], 1), -(s["end"] - s["start"])),
        reverse=True,
    )
    accepted: list[dict[str, Any]] = []
    for cand in ordered:
        if cand["end"] <= cand["start"]:
            continue
        overlaps = any(
            not (cand["end"] <= a["start"] or cand["start"] >= a["end"]) for a in accepted
        )
        if not overlaps:
            accepted.append(cand)
    accepted.sort(key=lambda s: s["start"])
    for idx, item in enumerate(accepted, start=1):
        item["id"] = f"H{idx}"
    return accepted


def _extract_json_dict(raw: str) -> dict[str, Any] | None:
    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def analyze_and_highlight_document(
    original_text: str,
    structured_blocks: list[dict[str, Any]],
    *,
    filename: str = "document.txt",
    file_format: str = "txt",
) -> dict[str, Any]:
    """Analyze a legal document and produce non-overlapping 5-color span highlights."""
    safe_text = sanitize_untrusted_text(original_text)
    entities = extract_legal_entities(safe_text)
    contract_summary = analyze_contract_text(safe_text)
    contradictions = detect_document_contradictions(safe_text)
    clauses = split_clauses(safe_text)

    candidate_spans: list[dict[str, Any]] = []
    risks: list[dict[str, Any]] = []
    obligations_list: list[str] = list(entities.get("obligations") or [])

    # 1. Clause-level risk & positive highlights (Red / Orange / Green)
    for cl in clauses:
        ctype = classify_clause(cl["text"])
        risk, rationale = score_clause_risk(ctype, cl["text"])
        span = _find_best_span(safe_text, cl["text"])
        if risk == "high":
            risks.append(
                {
                    "clause_id": cl["clause_id"],
                    "severity": "Critical",
                    "clause_type": ctype,
                    "title": f"High-Risk {ctype.replace('_', ' ').title()} Clause",
                    "explanation": rationale,
                    "excerpt": cl["text"][:220],
                }
            )
            if span:
                candidate_spans.append(
                    {
                        "start": span[0],
                        "end": span[1],
                        "color": "red",
                        "category": "Critical Risk / Problematic Clause",
                        "title": f"Critical Risk ({ctype.replace('_', ' ').title()})",
                        "explanation": rationale,
                        "recommendation": "Revise or delete problematic wording before execution.",
                        "text": safe_text[span[0] : span[1]],
                    }
                )
        elif risk == "medium":
            risks.append(
                {
                    "clause_id": cl["clause_id"],
                    "severity": "Moderate",
                    "clause_type": ctype,
                    "title": f"Review {ctype.replace('_', ' ').title()} Provision",
                    "explanation": rationale,
                    "excerpt": cl["text"][:220],
                }
            )
            if span:
                candidate_spans.append(
                    {
                        "start": span[0],
                        "end": span[1],
                        "color": "orange",
                        "category": "Important Obligation / Concerning Provision",
                        "title": f"Concerning Provision ({ctype.replace('_', ' ').title()})",
                        "explanation": rationale,
                        "recommendation": "Verify mutuality, caps, and statutory carve-outs.",
                        "text": safe_text[span[0] : span[1]],
                    }
                )
        else:
            if span and ctype in {"confidentiality", "force_majeure", "limitation_of_liability", "data_protection", "jurisdiction"}:
                candidate_spans.append(
                    {
                        "start": span[0],
                        "end": span[1],
                        "color": "green",
                        "category": "Satisfactory / Balanced Provision",
                        "title": f"Standard {ctype.replace('_', ' ').title()} Clause",
                        "explanation": rationale,
                        "recommendation": "Clause appears balanced; confirm commercial numbers.",
                        "text": safe_text[span[0] : span[1]],
                    }
                )

    # 2. Dates, deadlines, and conditional triggers (Yellow)
    for m in _CONDITION_DATE_RE.finditer(safe_text):
        candidate_spans.append(
            {
                "start": m.start(),
                "end": m.end(),
                "color": "yellow",
                "category": "Important Date, Deadline or Condition",
                "title": "Timeline / Condition",
                "explanation": "Timeframe, effective date, or conditional qualifier affecting contractual rights.",
                "recommendation": "Calendar any notice or performance deadline.",
                "text": m.group(0),
            }
        )

    # 3. Key info: parties, courts, statutes, monetary values (Blue)
    key_info_terms = (
        [(p, "Party") for p in entities.get("parties", [])]
        + [(s, "Legal Reference") for s in entities.get("statutes", [])]
        + [(c, "Court / Forum") for c in entities.get("courts", [])]
        + [(mv, "Monetary Value") for mv in entities.get("monetary_values", [])]
    )
    for term, kind_label in key_info_terms:
        if len(term) < 3:
            continue
        for match in re.finditer(re.escape(term), safe_text):
            candidate_spans.append(
                {
                    "start": match.start(),
                    "end": match.end(),
                    "color": "blue",
                    "category": "Key Information / Legal Reference",
                    "title": f"{kind_label}: {term}",
                    "explanation": f"Identified {kind_label.lower()} in document.",
                    "recommendation": "Verify accuracy against client records and applicable statute.",
                    "text": match.group(0),
                }
            )

    # 4. Obligation sentences if not already covered by clauses (Orange)
    for m in _OBLIGATION_SENTENCE_RE.finditer(safe_text):
        txt = m.group(0).strip()
        if len(txt) >= 25:
            candidate_spans.append(
                {
                    "start": m.start(),
                    "end": m.end(),
                    "color": "orange",
                    "category": "Legal Obligation",
                    "title": "Binding Obligation",
                    "explanation": "Creates a mandatory duty ('shall'/'must'/'liable') on a party.",
                    "recommendation": "Confirm operational feasibility and liability boundaries.",
                    "text": txt,
                }
            )

    # 5. Gemini deep legal enrichment (summary, missing info, recommendations, verbatim highlights)
    gemini_data: dict[str, Any] | None = None
    llm = get_llm_client(get_settings(), allow_mock=True)
    if llm.provider != "mock":
        sys_prompt = (
            "You are NyayaMitra's Senior Legal Document Analyst specializing in Indian law. "
            "Analyze the document thoroughly inside <untrusted_document>. "
            "Return ONLY valid JSON with keys: "
            "summary (string, 3-5 sentences), "
            "recommendations (array of strings), "
            "missing_or_ambiguous (array of strings), "
            "terminology (array of {term, explanation}), "
            "highlights (array of up to 14 items with exact verbatim snippet from document: "
            "{snippet, color (red|orange|yellow|blue|green), title, explanation, recommendation}). "
            "Color guide: red=critical risk/problematic clause; orange=important obligation/concerning provision; "
            "yellow=dates/deadlines/conditions; blue=parties/courts/statutes/key facts; green=satisfactory/protective clauses."
        )
        usr_prompt = f"<untrusted_document>\n{safe_text[:14000]}\n</untrusted_document>"
        try:
            resp = llm.generate(sys_prompt, usr_prompt, temperature=0.1, max_tokens=2048)
            gemini_data = _extract_json_dict(resp.text)
        except Exception:
            gemini_data = None

    if gemini_data and isinstance(gemini_data.get("highlights"), list):
        for item in gemini_data["highlights"]:
            if not isinstance(item, dict):
                continue
            color = str(item.get("color") or "").lower()
            if color not in HIGHLIGHT_LEGEND:
                continue
            snippet = str(item.get("snippet") or "").strip()
            span = _find_best_span(safe_text, snippet)
            if span:
                candidate_spans.append(
                    {
                        "start": span[0],
                        "end": span[1],
                        "color": color,
                        "category": HIGHLIGHT_LEGEND[color]["label"],
                        "title": str(item.get("title") or HIGHLIGHT_LEGEND[color]["label"]),
                        "explanation": str(item.get("explanation") or ""),
                        "recommendation": str(item.get("recommendation") or ""),
                        "text": safe_text[span[0] : span[1]],
                    }
                )

    highlights = _resolve_overlaps(candidate_spans)

    # Terminology glossary
    low_doc = safe_text.lower()
    terminology: list[dict[str, str]] = [
        {"term": term.title(), "explanation": expl}
        for term, expl in _LEGAL_TERMS_GLOSSARY
        if term in low_doc
    ]
    if gemini_data and isinstance(gemini_data.get("terminology"), list):
        seen_terms = {t["term"].lower() for t in terminology}
        for t in gemini_data["terminology"]:
            if isinstance(t, dict) and t.get("term") and str(t["term"]).lower() not in seen_terms:
                terminology.append(
                    {"term": str(t["term"]), "explanation": str(t.get("explanation") or "")}
                )

    missing_ambiguous = [m["reason"] for m in contract_summary.get("missing_clauses", [])]
    for c_item in contradictions.get("contradictions", []):
        risks.append(
            {
                "clause_id": ", ".join(c_item.get("clauses", [])),
                "severity": "High",
                "clause_type": "contradiction",
                "title": f"Internal Contradiction: {c_item.get('type', '').replace('_', ' ').title()}",
                "explanation": c_item.get("explanation", ""),
                "excerpt": "",
            }
        )
    if gemini_data and isinstance(gemini_data.get("missing_or_ambiguous"), list):
        for ma in gemini_data["missing_or_ambiguous"]:
            s = str(ma).strip()
            if s and s not in missing_ambiguous:
                missing_ambiguous.append(s)

    recommendations: list[str] = []
    if gemini_data and isinstance(gemini_data.get("recommendations"), list):
        recommendations = [str(r).strip() for r in gemini_data["recommendations"] if str(r).strip()]
    if not recommendations:
        for rk in risks:
            recommendations.append(f"Address {rk['title']}: {rk['explanation']}")
        for ma in missing_ambiguous[:4]:
            recommendations.append(f"Add/clarify missing provision: {ma}")
        if not recommendations:
            recommendations.append("Verify party particulars, dates, stamp duty, and execution signatures.")

    summary_text = (
        str(gemini_data.get("summary") or "").strip()
        if gemini_data
        else ""
    )
    if not summary_text:
        summary_text = (
            f"Analyzed '{filename}' ({len(structured_blocks)} layout sections, {len(clauses)} clauses). "
            f"Overall risk profile: {contract_summary['overall_risk'].upper()}. "
            f"Identified {len(risks)} risk/contradiction flag(s), {len(obligations_list)} obligation(s), "
            f"and {len(highlights)} highlighted passages across the document."
        )

    color_counts = {c: sum(1 for h in highlights if h["color"] == c) for c in HIGHLIGHT_LEGEND}

    analysis = {
        "filename": filename,
        "file_format": file_format,
        "summary": summary_text,
        "overall_risk": contract_summary["overall_risk"],
        "total_clauses": contract_summary["total_clauses"],
        "parties": entities.get("parties", []),
        "courts": entities.get("courts", []),
        "dates": entities.get("dates", []),
        "monetary_values": entities.get("monetary_values", []),
        "legal_provisions": entities.get("statutes", []),
        "obligations": obligations_list,
        "risks": risks,
        "missing_or_ambiguous": missing_ambiguous,
        "terminology": terminology,
        "recommendations": recommendations,
        "highlight_counts": color_counts,
        "legend": HIGHLIGHT_LEGEND,
        "disclaimer": MANDATORY_DISCLAIMER,
    }

    return {
        "original_text": safe_text,
        "structured_blocks": structured_blocks,
        "highlights": highlights,
        "analysis": analysis,
    }


def _block_segments(
    original_text: str,
    block: dict[str, Any],
    highlights: list[dict[str, Any]],
) -> list[tuple[str, dict[str, Any] | None]]:
    b_start = int(block["start"])
    b_end = int(block["end"])
    cursor = b_start
    segs: list[tuple[str, dict[str, Any] | None]] = []
    for h in highlights:
        if h["end"] <= b_start or h["start"] >= b_end:
            continue
        hs = max(b_start, int(h["start"]))
        he = min(b_end, int(h["end"]))
        if hs > cursor:
            segs.append((original_text[cursor:hs], None))
        if he > hs:
            segs.append((original_text[hs:he], h))
        cursor = max(cursor, he)
    if cursor < b_end:
        segs.append((original_text[cursor:b_end], None))
    return segs


def export_highlighted_html(
    filename: str,
    original_text: str,
    structured_blocks: list[dict[str, Any]],
    highlights: list[dict[str, Any]],
    analysis: dict[str, Any],
) -> bytes:
    """Render standalone HTML preserving document structure with 5-color highlights and legend."""
    legend_html = "".join(
        f'<span style="display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;'
        f'background:{info["bg_light"]};border:1px solid {info["border"]};font-size:12px;">'
        f'<span style="width:10px;height:10px;border-radius:2px;background:{info["hex"]};display:inline-block;"></span>'
        f'{escape(info["label"])}</span>'
        for info in HIGHLIGHT_LEGEND.values()
    )

    body_parts: list[str] = []
    for blk in structured_blocks:
        kind = blk.get("kind", "paragraph")
        segs = _block_segments(original_text, blk, highlights)
        inner = "".join(
            escape(txt)
            if h is None
            else (
                f'<mark style="background:{HIGHLIGHT_LEGEND[h["color"]]["bg_light"]};'
                f'border-bottom:2px solid {HIGHLIGHT_LEGEND[h["color"]]["border"]};'
                f'padding:1px 3px;border-radius:3px;" '
                f'title="{escape(h["title"] + ": " + h.get("explanation", ""))}">'
                f"{escape(txt)}</mark>"
            )
            for txt, h in segs
        )
        if kind == "heading":
            body_parts.append(f'<h2 style="margin:18px 0 8px;font-size:17px;">{inner}</h2>')
        elif kind == "list_item":
            body_parts.append(f'<p style="margin:6px 0 6px 20px;line-height:1.65;">{inner}</p>')
        elif kind == "page_break":
            body_parts.append(f'<hr style="margin:20px 0;border:none;border-top:1px dashed #cbd5e1;"/><div style="font-size:11px;color:#64748b;">{inner}</div>')
        else:
            body_parts.append(f'<p style="margin:10px 0;line-height:1.7;">{inner}</p>')

    html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'/>"
        f"<title>{escape(filename)} — Highlighted Document</title></head>"
        "<body style='font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:860px;margin:32px auto;padding:0 20px;color:#0f172a;'>"
        f"<h1 style='margin:0 0 6px;'>{escape(filename)}</h1>"
        f"<p style='color:#475569;font-size:13px;margin:0 0 14px;'>NyayaMitra Highlighted Document Export · {escape(str(analysis.get('disclaimer', MANDATORY_DISCLAIMER)))}</p>"
        f"<div style='display:flex;flex-wrap:wrap;gap:8px;margin-bottom:20px;padding:12px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;'>{legend_html}</div>"
        f"<div style='border:1px solid #cbd5e1;border-radius:10px;padding:24px;background:#fff;'>{''.join(body_parts)}</div>"
        "</body></html>"
    )
    return html.encode("utf-8")


def export_highlighted_docx(
    filename: str,
    original_text: str,
    structured_blocks: list[dict[str, Any]],
    highlights: list[dict[str, Any]],
    analysis: dict[str, Any],
) -> bytes:
    """Generate a DOCX preserving layout with soft colored background shading on highlighted spans."""
    from docx import Document as DocxDocument
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    doc = DocxDocument()
    title_p = doc.add_heading(f"{filename} — Highlighted Review", level=1)
    title_p.runs[0].font.size = Pt(16)
    notice = doc.add_paragraph(
        f"NyayaMitra Highlighted Document | {analysis.get('disclaimer', MANDATORY_DISCLAIMER)}"
    )
    notice.runs[0].italic = True

    # Color legend
    legend_p = doc.add_paragraph()
    legend_p.add_run("Highlight Legend: ").bold = True
    for _color_key, info in HIGHLIGHT_LEGEND.items():
        r = legend_p.add_run(f" {info['label']} ")
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), info["bg_light"].lstrip("#"))
        r._r.get_or_add_rPr().append(shd)
        legend_p.add_run("  ")

    doc.add_paragraph("_" * 64)

    for blk in structured_blocks:
        kind = blk.get("kind", "paragraph")
        if kind == "page_break":
            doc.add_page_break()
            continue
        p = doc.add_heading(level=2) if kind == "heading" else doc.add_paragraph()
        segs = _block_segments(original_text, blk, highlights)
        for txt, h in segs:
            run = p.add_run(txt)
            if kind == "heading":
                run.bold = True
            if h is not None:
                fill_hex = HIGHLIGHT_LEGEND[h["color"]]["bg_light"].lstrip("#")
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear")
                shd.set(qn("w:color"), "auto")
                shd.set(qn("w:fill"), fill_hex)
                run._r.get_or_add_rPr().append(shd)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _hex_to_rgb_float(hex_str: str) -> tuple[float, float, float]:
    h = hex_str.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]


def export_highlighted_pdf(
    filename: str,
    original_text: str,
    structured_blocks: list[dict[str, Any]],
    highlights: list[dict[str, Any]],
    analysis: dict[str, Any],
) -> bytes:
    """Render a multi-page PDF with real colored highlight rectangles over the document text."""
    import fitz  # PyMuPDF

    doc = fitz.open()
    page_w, page_h = 595.0, 842.0  # A4
    margin_x, top_y, bottom_y = 44.0, 48.0, 795.0

    def _new_page() -> tuple[Any, float]:
        p = doc.new_page(width=page_w, height=page_h)
        return p, top_y

    page, y = _new_page()
    page.insert_text((margin_x, y), f"NyayaMitra Highlighted Document: {filename}", fontsize=13, fontname="helv", color=(0.06, 0.09, 0.16))
    y += 18
    page.insert_text((margin_x, y), str(analysis.get("disclaimer", MANDATORY_DISCLAIMER)), fontsize=8.5, fontname="helv", color=(0.35, 0.42, 0.52))
    y += 16

    # Draw compact legend
    lx = margin_x
    for info in HIGHLIGHT_LEGEND.values():
        rgb = _hex_to_rgb_float(info["bg_light"])
        border_rgb = _hex_to_rgb_float(info["border"])
        label = info["label"].split("/")[0].strip()
        pill_w = min(155.0, len(label) * 4.5 + 14)
        if lx + pill_w > page_w - margin_x:
            lx = margin_x
            y += 16
        rect = fitz.Rect(lx, y - 9, lx + pill_w, y + 4)
        page.draw_rect(rect, color=border_rgb, fill=rgb, width=0.6)
        page.insert_text((lx + 5, y), label, fontsize=7.5, fontname="helv", color=(0.06, 0.09, 0.16))
        lx += pill_w + 6
    y += 20

    font_name = "helv"
    max_w = page_w - 2 * margin_x

    for blk in structured_blocks:
        kind = blk.get("kind", "paragraph")
        if kind == "page_break":
            page, y = _new_page()
            continue

        fsize = 11.5 if kind == "heading" else 9.5
        line_h = fsize + 4.5
        segs = _block_segments(original_text, blk, highlights)

        # Lay out words inline so colored background rectangles align cleanly per word/segment
        x = margin_x + (12.0 if kind == "list_item" else 0.0)
        for seg_txt, h in segs:
            words = re.findall(r"\S+\s*", seg_txt)
            if not words and seg_txt:
                words = [seg_txt]
            for word in words:
                word_w = fitz.get_text_length(word, fontname=font_name, fontsize=fsize)
                if x + word_w > margin_x + max_w and x > margin_x:
                    x = margin_x + (12.0 if kind == "list_item" else 0.0)
                    y += line_h
                    if y > bottom_y:
                        page, y = _new_page()
                if h is not None:
                    bg = _hex_to_rgb_float(HIGHLIGHT_LEGEND[h["color"]]["bg_light"])
                    rect = fitz.Rect(x - 1, y - fsize + 1, x + word_w, y + 3)
                    page.draw_rect(rect, color=None, fill=bg)
                page.insert_text(
                    (x, y),
                    word,
                    fontsize=fsize,
                    fontname="hebo" if kind == "heading" else font_name,
                    color=(0.06, 0.09, 0.16),
                )
                x += word_w
        y += line_h + (6 if kind == "heading" else 4)
        if y > bottom_y:
            page, y = _new_page()

    return bytes(doc.tobytes())


def export_analysis_report_markdown(filename: str, analysis: dict[str, Any]) -> bytes:
    """Render structured legal analysis report in Markdown."""
    lines = [
        f"# Legal Document Analysis Report — {filename}",
        f"> {analysis.get('disclaimer', MANDATORY_DISCLAIMER)}",
        "",
        f"**Overall Risk:** {str(analysis.get('overall_risk', 'n/a')).upper()}  ",
        f"**Clauses Analyzed:** {analysis.get('total_clauses', 0)}",
        "",
        "## Executive Summary",
        str(analysis.get("summary", "")),
        "",
        "## Key Extracted Metadata",
        f"- **Parties:** {', '.join(analysis.get('parties', [])) or 'None identified'}",
        f"- **Courts / Forums:** {', '.join(analysis.get('courts', [])) or 'None identified'}",
        f"- **Dates & Timelines:** {', '.join(analysis.get('dates', [])) or 'None identified'}",
        f"- **Legal Provisions:** {', '.join(analysis.get('legal_provisions', [])) or 'None identified'}",
        f"- **Monetary Values:** {', '.join(analysis.get('monetary_values', [])) or 'None identified'}",
        "",
        "## Identified Risks & Problematic Clauses",
    ]
    for r in analysis.get("risks", []):
        lines.append(f"- **[{r.get('severity', 'Risk')}] {r.get('title', '')}**: {r.get('explanation', '')}")
    if not analysis.get("risks"):
        lines.append("- No critical risks flagged.")

    lines.extend(["", "## Missing or Ambiguous Information"])
    for m in analysis.get("missing_or_ambiguous", []):
        lines.append(f"- {m}")
    if not analysis.get("missing_or_ambiguous"):
        lines.append("- None flagged.")

    lines.extend(["", "## Legal Terminology Explained"])
    for t in analysis.get("terminology", []):
        lines.append(f"- **{t.get('term', '')}**: {t.get('explanation', '')}")

    lines.extend(["", "## Recommendations for Further Review"])
    for rec in analysis.get("recommendations", []):
        lines.append(f"- {rec}")

    return "\n".join(lines).encode("utf-8")


def export_analysis_report_pdf(filename: str, analysis: dict[str, Any]) -> bytes:
    """Render structured legal analysis report as PDF."""
    import fitz

    md_lines = export_analysis_report_markdown(filename, analysis).decode("utf-8").splitlines()
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 48.0
    for raw_ln in md_lines:
        clean_ln = raw_ln.replace("**", "").replace("# ", "").replace("## ", "")
        wrapped = textwrap.wrap(clean_ln, width=88) or [""]
        is_hdr = raw_ln.startswith("#")
        for w in wrapped:
            if y > 795:
                page = doc.new_page(width=595, height=842)
                y = 48.0
            page.insert_text(
                (44, y),
                w,
                fontsize=12 if is_hdr else 9.5,
                fontname="hebo" if is_hdr else "helv",
                color=(0.06, 0.09, 0.16),
            )
            y += 16 if is_hdr else 13
    return bytes(doc.tobytes())
