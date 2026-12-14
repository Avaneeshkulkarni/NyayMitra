"""PDF parser with PyMuPDF primary extraction, pdfplumber fallback, and OCR fallback."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ingestion.parsers.cleaner import clean_legal_text


@dataclass(slots=True)
class ParsedPDF:
    """Result of parsing a PDF document."""

    text: str
    page_count: int
    used_ocr: bool
    extractor: str


def _extract_with_pymupdf(pdf_path: Path) -> tuple[list[str], int]:
    import fitz  # PyMuPDF

    pages: list[str] = []
    with fitz.open(pdf_path) as doc:
        for page in doc:
            pages.append(page.get_text("text") or "")
        return pages, len(doc)


def _extract_with_pdfplumber(pdf_path: Path) -> list[str]:
    import pdfplumber

    pages: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    return pages


def _ocr_page_with_tesseract(pdf_path: Path, page_index: int, lang: str = "eng+hin+mar") -> str:
    import fitz
    import pytesseract
    from PIL import Image

    with fitz.open(pdf_path) as doc:
        page = doc[page_index]
        pix = page.get_pixmap(dpi=250)
        mode = "RGBA" if pix.alpha else "RGB"
        img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
    return str(pytesseract.image_to_string(img, lang=lang))


def parse_pdf(
    pdf_path: Path,
    min_chars_per_page: int = 40,
    ocr_lang: str = "eng+hin+mar",
    ocr_fn: Callable[[Path, int, str], str] | None = None,
) -> ParsedPDF:
    """Parse PDF text using PyMuPDF -> pdfplumber -> OCR fallback for scanned pages."""
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    extractor = "pymupdf"
    try:
        pages_text, page_count = _extract_with_pymupdf(pdf_path)
    except ImportError:
        pages_text = _extract_with_pdfplumber(pdf_path)
        page_count = len(pages_text)
        extractor = "pdfplumber"

    used_ocr = False
    ocr_runner = ocr_fn or _ocr_page_with_tesseract

    # Check sparse/scanned pages: try pdfplumber first, then OCR
    sparse_indices = [
        idx for idx, txt in enumerate(pages_text) if len(txt.strip()) < min_chars_per_page
    ]
    if sparse_indices:
        try:
            plumber_pages = _extract_with_pdfplumber(pdf_path)
            for idx in sparse_indices:
                if idx < len(plumber_pages) and len(plumber_pages[idx].strip()) >= min_chars_per_page:
                    pages_text[idx] = plumber_pages[idx]
                    extractor = "pymupdf+pdfplumber"
        except ImportError:
            pass

    still_sparse = [
        idx for idx, txt in enumerate(pages_text) if len(txt.strip()) < min_chars_per_page
    ]
    for idx in still_sparse:
        try:
            ocr_text = ocr_runner(pdf_path, idx, ocr_lang)
            if ocr_text.strip():
                pages_text[idx] = ocr_text
                used_ocr = True
        except Exception:
            # Keep whatever text was extracted if OCR binary/model is unavailable
            continue

    combined = clean_legal_text("\n\n".join(pages_text))
    return ParsedPDF(
        text=combined,
        page_count=page_count,
        used_ocr=used_ocr,
        extractor=extractor + ("+ocr" if used_ocr else ""),
    )
