from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from app.config import get_pdfs_dir
from app.models import Author, ReferenceCreate

MAX_EXTRACTED_CHARS = 200_000

DOI_IN_TEXT_RE = re.compile(
    r"(?:doi[:\s]*|https?://(?:dx\.)?doi\.org/)(10\.\d{4,9}/[^\s\"'<>\]\)]+)",
    re.IGNORECASE,
)
BARE_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
ARXIV_IN_TEXT_RE = re.compile(
    r"\barXiv:\s*(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)\b",
    re.IGNORECASE,
)


@dataclass
class PdfExtraction:
    title: str
    authors: list[Author]
    year: int | None
    doi: str | None
    arxiv_id: str | None
    extracted_text: str


def _clean_doi_candidate(raw: str) -> str | None:
    cleaned = raw.rstrip(".,;:)\\]}>\"'").strip()
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^doi:\s*", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip().lower() or None


def _clean_arxiv_candidate(raw: str) -> str | None:
    cleaned = re.sub(r"^arxiv:\s*", "", raw.strip(), flags=re.IGNORECASE)
    return cleaned.strip() or None


def _parse_pdf_authors(raw: str | None) -> list[Author]:
    if not raw or not raw.strip():
        return []
    parts = re.split(r"\s*;\s*|\s+and\s+", raw.strip())
    authors: list[Author] = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if "," in p:
            fam, giv = [x.strip() for x in p.split(",", 1)]
            authors.append(Author(family=fam, given=giv))
        else:
            bits = p.rsplit(" ", 1)
            if len(bits) == 2:
                authors.append(Author(given=bits[0], family=bits[1]))
            else:
                authors.append(Author(literal=p))
    return authors


def extract_pdf_info(pdf_bytes: bytes, filename: str) -> PdfExtraction:
    """Extract embedded metadata, DOI/arXiv identifiers, and full text from PDF bytes."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    meta = reader.metadata or {}

    raw_title = str(meta.get("/Title") or "").strip()
    raw_author = str(meta.get("/Author") or "").strip()
    raw_date = str(meta.get("/CreationDate") or meta.get("/ModDate") or "").strip()

    year: int | None = None
    ym = re.search(r"(\d{4})", raw_date)
    if ym:
        y = int(ym.group(1))
        if 1900 <= y <= 2100:
            year = y

    pages_text: list[str] = []
    total_chars = 0
    for idx, page in enumerate(reader.pages):
        if total_chars >= MAX_EXTRACTED_CHARS and idx >= 3:
            break
        try:
            txt = page.extract_text() or ""
        except Exception:
            txt = ""
        if txt:
            pages_text.append(txt)
            total_chars += len(txt)

    head_text = "\n".join(pages_text[:3])
    full_text = "\n".join(pages_text)[:MAX_EXTRACTED_CHARS]

    doi: str | None = None
    m_doi = DOI_IN_TEXT_RE.search(head_text) or BARE_DOI_RE.search(head_text)
    if m_doi:
        doi = _clean_doi_candidate(m_doi.group(1))

    arxiv_id: str | None = None
    m_arxiv = ARXIV_IN_TEXT_RE.search(head_text)
    if m_arxiv:
        arxiv_id = _clean_arxiv_candidate(m_arxiv.group(1))

    fallback_title = Path(filename).stem.replace("_", " ").replace("-", " ").strip() or "Untitled PDF"
    title = raw_title if raw_title and len(raw_title) >= 3 else fallback_title
    authors = _parse_pdf_authors(raw_author)

    return PdfExtraction(
        title=title,
        authors=authors,
        year=year,
        doi=doi,
        arxiv_id=arxiv_id,
        extracted_text=full_text,
    )


def extraction_to_reference_create(ext: PdfExtraction) -> ReferenceCreate:
    return ReferenceCreate(
        item_type="preprint" if ext.arxiv_id and not ext.doi else "article-journal",
        title=ext.title,
        authors=ext.authors,
        year=ext.year,
        date_str=str(ext.year) if ext.year else None,
        doi=ext.doi,
        arxiv_id=ext.arxiv_id,
    )


def save_pdf_file(pdf_bytes: bytes, attachment_id: str) -> tuple[str, str, int]:
    pdfs_dir = get_pdfs_dir()
    stored_name = f"{attachment_id}.pdf"
    target = pdfs_dir / stored_name
    target.write_bytes(pdf_bytes)
    digest = hashlib.sha256(pdf_bytes).hexdigest()
    return stored_name, digest, len(pdf_bytes)


def get_pdf_file_path(stored_name: str) -> Path:
    safe_name = Path(stored_name).name
    return get_pdfs_dir() / safe_name


def delete_pdf_file(stored_name: str) -> None:
    path = get_pdf_file_path(stored_name)
    if path.is_file():
        path.unlink()
