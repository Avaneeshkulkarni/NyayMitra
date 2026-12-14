"""Smart legal document redlining and PDF/DOCX export generator."""

from __future__ import annotations

import io
import textwrap
import zipfile
from html import escape
from typing import Any

from rag.analysis.clauses import classify_clause, score_clause_risk, split_clauses
from rag.verification.safety import MANDATORY_DISCLAIMER, sanitize_untrusted_text

_SUGGESTED_REWRITES: dict[str, str] = {
    "non_compete": (
        "During the active term of engagement, Party shall not engage in competing business; "
        "post-termination obligations shall be strictly limited to confidentiality and non-solicitation "
        "consistent with Section 27 of the Indian Contract Act, 1872."
    ),
    "indemnity": (
        "Indemnifying Party shall indemnify against direct third-party claims arising from proven breach "
        "or gross negligence, subject to prompt written notice and an aggregate cap equal to fees paid "
        "in the preceding twelve (12) months."
    ),
    "termination": (
        "Either Party may terminate this Agreement for convenience upon thirty (30) days prior "
        "written notice, or for material breach not cured within fifteen (15) days of written notice."
    ),
    "jurisdiction": (
        "This Agreement shall be governed by the laws of India, with courts at [City, India] "
        "having jurisdiction, without prejudice to non-waivable statutory consumer/labour forums."
    ),
    "limitation_of_liability": (
        "Except for proven fraud or wilful misconduct, neither Party's aggregate liability shall exceed "
        "the total consideration paid under this Agreement in the preceding twelve (12) months."
    ),
    "data_protection": (
        "Personal data shall be processed strictly upon free, specific, informed consent after prior "
        "notice under Sections 5–6 of the DPDP Act, 2023, with right to withdraw consent and request erasure."
    ),
}


def build_redline_report(document: str) -> dict[str, Any]:
    """Analyze clauses and generate inline risk flags with recommended revised text."""
    clauses = split_clauses(sanitize_untrusted_text(document))
    redlined_clauses: list[dict[str, Any]] = []

    for cl in clauses:
        ctype = classify_clause(cl["text"])
        risk, rationale = score_clause_risk(ctype, cl["text"])
        suggested = _SUGGESTED_REWRITES.get(ctype) if risk in {"high", "medium"} else None
        redlined_clauses.append(
            {
                "clause_id": cl["clause_id"],
                "heading": cl["heading"],
                "clause_type": ctype,
                "risk": risk,
                "rationale": rationale,
                "original_text": cl["text"],
                "recommended_text": suggested or cl["text"],
                "has_revision": suggested is not None,
            }
        )

    flagged_count = sum(1 for c in redlined_clauses if c["risk"] in {"high", "medium"})
    return {
        "total_clauses": len(redlined_clauses),
        "flagged_count": flagged_count,
        "clauses": redlined_clauses,
        "disclaimer": MANDATORY_DISCLAIMER,
    }


def _pdf_escape(s: str) -> str:
    ascii_safe = s.encode("latin-1", "replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def export_redlined_pdf(
    title: str,
    clauses: list[dict[str, Any]],
    manual_revisions: dict[str, str] | None = None,
) -> bytes:
    """Render a valid multi-page PDF 1.4 containing revised text and flagged AI notes below."""
    revs = manual_revisions or {}
    lines: list[tuple[str, bool]] = [
        (f"NYAYAMITRA REDLINED DOCUMENT: {title}", True),
        (f"Notice: {MANDATORY_DISCLAIMER}", False),
        ("=" * 72, False),
    ]

    for cl in clauses:
        cid = str(cl.get("clause_id", ""))
        risk = str(cl.get("risk", "low")).upper()
        final_text = revs.get(cid) or str(cl.get("recommended_text") or cl.get("original_text") or "")
        lines.append((f"[{cid} | {cl.get('clause_type', 'general')} | RISK: {risk}]", risk in {"HIGH", "MEDIUM"}))
        for wrapped in textwrap.wrap(final_text, width=82) or [""]:
            lines.append((wrapped, False))
        if risk in {"HIGH", "MEDIUM"} or cid in revs:
            note = f"AI Fix / Note: {cl.get('rationale', '')}"
            for wrapped_note in textwrap.wrap(note, width=78):
                lines.append((f"  -> {wrapped_note}", True))
        lines.append(("", False))

    # Paginate at 46 lines per US Letter page
    pages_lines = [lines[i : i + 46] for i in range(0, max(len(lines), 1), 46)]

    objects: list[bytes] = []
    # Object 1: Catalog, Object 2: Pages (placeholder), Object 3: Font Helvetica
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"")  # filled after page count known
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_obj_nums: list[int] = []
    for page_chunk in pages_lines:
        stream_cmds = ["BT", "/F1 10 Tf", "50 750 Td", "14 TL"]
        for txt, highlight in page_chunk:
            if highlight:
                stream_cmds.append("0.72 0.11 0.11 rg")
            else:
                stream_cmds.append("0.06 0.09 0.16 rg")
            stream_cmds.append(f"({_pdf_escape(txt)}) Tj T*")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", "replace")

        content_obj_num = len(objects) + 1
        objects.append(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_obj_num = len(objects) + 1
        page_obj_nums.append(page_obj_num)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_obj_num} 0 R >>".encode(
                "ascii"
            )
        )

    kids = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_nums)} >>".encode("ascii")

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{idx} 0 obj\n".encode("ascii"))
        out.write(body)
        out.write(b"\nendobj\n")

    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.write(f"{off:010d} 00000 n \n".encode("ascii"))
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return out.getvalue()


def export_redlined_docx(
    title: str,
    clauses: list[dict[str, Any]],
    manual_revisions: dict[str, str] | None = None,
) -> bytes:
    """Render a valid .docx archive with highlighted clause headers and AI fix notes."""
    revs = manual_revisions or {}
    paragraphs: list[str] = [
        f"<w:p><w:r><w:rPr><w:b/><w:sz w:val=\"28\"/></w:rPr><w:t>{escape(title)}</w:t></w:r></w:p>",
        f"<w:p><w:r><w:rPr><w:i/></w:rPr><w:t>{escape(MANDATORY_DISCLAIMER)}</w:t></w:r></w:p>",
    ]

    for cl in clauses:
        cid = str(cl.get("clause_id", ""))
        ctype = str(cl.get("clause_type", "general"))
        risk = str(cl.get("risk", "low")).upper()
        final_text = revs.get(cid) or str(cl.get("recommended_text") or cl.get("original_text") or "")
        hdr_color = "B91C1C" if risk in {"HIGH", "MEDIUM"} else "0F172A"
        header_label = escape(f"[{cid} | {ctype} | RISK: {risk}]")
        paragraphs.append(
            f'<w:p><w:r><w:rPr><w:b/><w:color w:val="{hdr_color}"/></w:rPr>'
            f"<w:t>{header_label}</w:t></w:r></w:p>"
        )
        paragraphs.append(f"<w:p><w:r><w:t>{escape(final_text)}</w:t></w:r></w:p>")
        if risk in {"HIGH", "MEDIUM"} or cid in revs:
            note = f"AI Fix / Rationale: {cl.get('rationale', '')}"
            paragraphs.append(
                '<w:p><w:r><w:rPr><w:i/><w:color w:val="1D4ED8"/></w:rPr>'
                f"<w:t>{escape(note)}</w:t></w:r></w:p>"
            )

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        + "".join(paragraphs)
        + "<w:sectPr/></w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()
