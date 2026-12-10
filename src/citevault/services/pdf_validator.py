"""PDF quality gate checking header validity, page count, minimum word count, and first-page title match."""

from __future__ import annotations

import io
import logging
import re
import unicodedata
from dataclasses import dataclass, field

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from citevault.config import PdfValidationConfig
from citevault.models import STOPWORDS

logger = logging.getLogger(__name__)
PDF_READ_ERRORS = (PdfReadError, ValueError, KeyError, IndexError, TypeError, OSError)


@dataclass
class ValidationReport:
    valid: bool
    pages: int = 0
    word_count: int = 0
    title_match_score: float = 0.0
    reasons: list[str] = field(default_factory=list)
    extracted_text: str = ""


def _tokenize_significant(text: str) -> set[str]:
    norm = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    tokens = re.findall(r"[a-z0-9]{3,}", norm.lower())
    return {t for t in tokens if t not in STOPWORDS}


def compute_title_match(title: str, first_pages_text: str) -> float:
    title_tokens = _tokenize_significant(title)
    if not title_tokens:
        return 1.0
    page_tokens = _tokenize_significant(first_pages_text)
    if not page_tokens:
        return 0.0
    overlap = title_tokens & page_tokens
    return round(len(overlap) / len(title_tokens), 3)


def validate_pdf_bytes(
    data: bytes,
    expected_title: str,
    cfg: PdfValidationConfig | None = None,
    *,
    allow_single_page: bool = False,
) -> ValidationReport:
    rules = cfg or PdfValidationConfig()
    if not data or not data.lstrip().startswith(b"%PDF"):
        return ValidationReport(valid=False, reasons=["Not a valid PDF (missing %PDF header)"])

    try:
        reader = PdfReader(io.BytesIO(data))
    except PDF_READ_ERRORS as exc:
        logger.warning("Failed to open PDF for validation: %s", exc)
        return ValidationReport(valid=False, reasons=[f"Unreadable PDF: {exc}"])

    num_pages = len(reader.pages)
    page_texts: list[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            page_texts.append(page.extract_text() or "")
        except PDF_READ_ERRORS as exc:
            logger.warning("PDF page %d text extraction failed: %s", idx, exc)
            page_texts.append("")

    full_text = "\n".join(page_texts)
    words = re.findall(r"\b\w+\b", full_text)
    word_count = len(words)
    first_two = "\n".join(page_texts[:2])
    title_score = compute_title_match(expected_title, first_two)

    reasons: list[str] = []
    min_pages = 1 if allow_single_page else rules.min_pages
    if num_pages < min_pages:
        reasons.append(f"page_count={num_pages} < {min_pages} (possible cover/figure-only PDF)")
    if word_count < rules.min_words:
        reasons.append(f"word_count={word_count} < {rules.min_words} (possible abstract-only stub)")
    if expected_title and title_score < rules.min_title_match:
        reasons.append(
            f"title_match_score={title_score:.2f} < {rules.min_title_match:.2f} (title not found on first 2 pages)"
        )

    return ValidationReport(
        valid=len(reasons) == 0,
        pages=num_pages,
        word_count=word_count,
        title_match_score=title_score,
        reasons=reasons,
        extracted_text=full_text[:200_000],
    )
