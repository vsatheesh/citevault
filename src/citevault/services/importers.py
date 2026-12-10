"""Importers for BibTeX, RIS, and PDF files, plus the shared PDF import and attach pipelines."""

from __future__ import annotations

import io
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import bibtexparser
import httpx
import rispy
from bibtexparser.bparser import BibTexParser
from bibtexparser.customization import convert_to_unicode
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from citevault.config import CiteVaultConfig
from citevault.models import (
    Author,
    FileEntry,
    ItemType,
    PaperRecord,
    generate_cite_key,
    normalize_arxiv_id,
    normalize_doi,
    normalize_pmid,
    today_iso,
)
from citevault.services.http_client import PoliteHttpClient
from citevault.services.pdf_validator import ValidationReport, validate_pdf_bytes
from citevault.services.resolvers import resolve_identifier
from citevault.storage.blob_store import BlobStore

logger = logging.getLogger(__name__)
PDF_PARSE_ERRORS = (PdfReadError, ValueError, KeyError, IndexError, TypeError, OSError)
RESOLVE_ERRORS = (httpx.HTTPError, ValueError, ET.ParseError, OSError)

BIBTEX_TO_CSL: dict[str, ItemType] = {
    "article": "article-journal",
    "inproceedings": "paper-conference",
    "conference": "paper-conference",
    "proceedings": "paper-conference",
    "book": "book",
    "inbook": "chapter",
    "incollection": "chapter",
    "phdthesis": "thesis",
    "mastersthesis": "thesis",
    "techreport": "report",
    "unpublished": "preprint",
    "online": "webpage",
    "misc": "misc",
}

RIS_TO_CSL: dict[str, ItemType] = {
    "JOUR": "article-journal",
    "EJOUR": "article-journal",
    "CONF": "paper-conference",
    "CPAPER": "paper-conference",
    "BOOK": "book",
    "EBOOK": "book",
    "CHAP": "chapter",
    "ECHAP": "chapter",
    "THES": "thesis",
    "RPRT": "report",
    "ELEC": "webpage",
    "UNPB": "preprint",
    "GEN": "misc",
}

DOI_IN_TEXT_RE = re.compile(
    r"(?:doi[:\s]*|https?://(?:dx\.)?doi\.org/)(10\.\d{4,9}/[^\s\"'<>\]\)]+)",
    re.IGNORECASE,
)
BARE_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
ARXIV_IN_TEXT_RE = re.compile(
    r"\barXiv:\s*(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)\b",
    re.IGNORECASE,
)


def _clean_braces(text: str | None) -> str | None:
    if not text:
        return None
    s = re.sub(r"[{}]", "", text)
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def _parse_author(name: str) -> Author:
    s = name.strip()
    if s.startswith("{") and s.endswith("}"):
        return Author(literal=s[1:-1].strip())
    s = re.sub(r"[{}]", "", s).strip()
    if "," in s:
        fam, giv = [p.strip() for p in s.split(",", 1)]
        return Author(family=fam, given=giv)
    bits = s.rsplit(" ", 1)
    if len(bits) == 2:
        return Author(given=bits[0], family=bits[1])
    return Author(literal=s)


def _extract_year(val: str | None) -> int | None:
    if not val:
        return None
    m = re.search(r"(\d{4})", str(val))
    return int(m.group(1)) if m else None


def parse_bibtex_records(text: str, existing_keys: set[str] | None = None) -> list[PaperRecord]:
    parser = BibTexParser(common_strings=True)
    parser.customization = convert_to_unicode
    parser.ignore_nonstandard_types = False
    db = bibtexparser.loads(text, parser=parser)

    used = set(existing_keys or set())
    out: list[PaperRecord] = []
    for entry in db.entries:
        etype = entry.get("ENTRYTYPE", "misc").lower()
        title = _clean_braces(entry.get("title")) or "Untitled"
        raw_auth = entry.get("author") or ""
        authors = [_parse_author(p) for p in re.split(r"\s+and\s+", raw_auth, flags=re.IGNORECASE) if p.strip()]
        year = _extract_year(entry.get("year") or entry.get("date"))
        pages = _clean_braces(entry.get("pages"))
        if pages:
            pages = pages.replace("--", "-")

        arxiv_id = None
        if entry.get("eprint") and (
            entry.get("archiveprefix", "").lower() == "arxiv"
            or re.match(r"^\d{4}\.\d{4,5}", entry["eprint"])
        ):
            arxiv_id = normalize_arxiv_id(entry["eprint"])

        kw_raw = _clean_braces(entry.get("keywords"))
        tags = [k.strip() for k in re.split(r"[,;]", kw_raw) if k.strip()] if kw_raw else []
        ckey = generate_cite_key(authors, year, title, existing_keys=used, preferred=entry.get("ID"))
        used.add(ckey)

        rec = PaperRecord(
            cite_key=ckey,
            item_type=BIBTEX_TO_CSL.get(etype, "misc"),
            title=title,
            authors=authors,
            year=year,
            date=_clean_braces(entry.get("date")) or (str(year) if year else None),
            journal=_clean_braces(entry.get("journal") or entry.get("booktitle")),
            volume=_clean_braces(entry.get("volume")),
            issue=_clean_braces(entry.get("number")),
            pages=pages,
            publisher=_clean_braces(entry.get("publisher")),
            doi=normalize_doi(entry.get("doi")),
            pmid=normalize_pmid(entry.get("pmid")),
            arxiv_id=arxiv_id,
            url=_clean_braces(entry.get("url")),
            abstract=_clean_braces(entry.get("abstract")),
            tags=tags,
        )
        rec.set_provenance(["title", "authors", "year", "journal", "doi"], "bibtex")
        out.append(rec)
    return out


def parse_ris_records(text: str, existing_keys: set[str] | None = None) -> list[PaperRecord]:
    entries = rispy.loads(text)
    used = set(existing_keys or set())
    out: list[PaperRecord] = []
    for e in entries:
        rtype = str(e.get("type_of_reference", "GEN")).upper()
        title = str(e.get("title") or e.get("primary_title") or "Untitled").strip()
        raw_authors = e.get("authors") or e.get("first_authors") or []
        authors = [_parse_author(a) for a in raw_authors if a and a.strip()]
        year = _extract_year(e.get("year") or e.get("publication_year") or e.get("date"))
        sp, ep = e.get("start_page"), e.get("end_page")
        pages = f"{sp}-{ep}" if sp and ep else (str(sp) if sp else None)
        urls = e.get("urls") or []
        url = e.get("url") or (urls[0] if urls else None)
        tags = [k.strip() for k in (e.get("keywords") or []) if k and k.strip()]

        ckey = generate_cite_key(authors, year, title, existing_keys=used, preferred=e.get("id"))
        used.add(ckey)

        rec = PaperRecord(
            cite_key=ckey,
            item_type=RIS_TO_CSL.get(rtype, "misc"),
            title=title,
            authors=authors,
            year=year,
            date=str(e.get("date") or year) if (e.get("date") or year) else None,
            journal=str(e.get("journal_name") or e.get("secondary_title") or "").strip() or None,
            volume=str(e["volume"]) if e.get("volume") else None,
            issue=str(e["number"]) if e.get("number") else None,
            pages=pages,
            publisher=str(e["publisher"]).strip() if e.get("publisher") else None,
            doi=normalize_doi(e.get("doi")),
            url=str(url).strip() if url else None,
            abstract=str(e["abstract"]).strip() if e.get("abstract") else None,
            tags=tags,
        )
        rec.set_provenance(["title", "authors", "year", "journal", "doi"], "ris")
        out.append(rec)
    return out


@dataclass
class PdfImportResult:
    record: PaperRecord
    validation: ValidationReport
    warnings: list[str] = field(default_factory=list)
    used_stub_fallback: bool = False


def extract_pdf_stub_metadata(
    pdf_bytes: bytes,
    filename: str,
    existing_keys: set[str] | None = None,
) -> tuple[PaperRecord, str | None, str | None, list[str]]:
    """Extract fallback metadata + (doi, arxiv_id, warnings) from a PDF."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    meta = reader.metadata or {}
    raw_title = str(meta.get("/Title") or "").strip()
    raw_author = str(meta.get("/Author") or "").strip()
    raw_date = str(meta.get("/CreationDate") or meta.get("/ModDate") or "").strip()

    year = _extract_year(raw_date)
    head_pages: list[str] = []
    warnings: list[str] = []
    for idx, p in enumerate(reader.pages[:3], start=1):
        try:
            head_pages.append(p.extract_text() or "")
        except PDF_PARSE_ERRORS as exc:
            msg = f"Page {idx} text extraction failed for {filename}: {exc}"
            logger.warning(msg)
            warnings.append(msg)
    head_text = "\n".join(head_pages)

    doi: str | None = None
    m_doi = DOI_IN_TEXT_RE.search(head_text) or BARE_DOI_RE.search(head_text)
    if m_doi:
        doi = normalize_doi(m_doi.group(1))

    arxiv_id: str | None = None
    m_ax = ARXIV_IN_TEXT_RE.search(head_text)
    if m_ax:
        arxiv_id = normalize_arxiv_id(m_ax.group(1))

    fallback_title = Path(filename).stem.replace("_", " ").replace("-", " ").strip() or "Untitled PDF"
    title = raw_title if len(raw_title) >= 3 else fallback_title
    authors = [_parse_author(a) for a in re.split(r"\s*;\s*|\s+and\s+", raw_author) if a.strip()]
    ckey = generate_cite_key(authors, year, title, existing_keys=existing_keys)

    rec = PaperRecord(
        cite_key=ckey,
        item_type="preprint" if arxiv_id and not doi else "article-journal",
        title=title,
        authors=authors,
        year=year,
        date=str(year) if year else None,
        doi=doi,
        arxiv_id=arxiv_id,
    )
    rec.set_provenance(["title", "authors", "year"], "pdf")
    return rec, doi, arxiv_id, warnings


async def import_pdf_bytes(
    pdf_bytes: bytes,
    filename: str,
    cfg: CiteVaultConfig,
    blobs: BlobStore,
    existing_keys: set[str],
    *,
    allow_single_page: bool = False,
    skip_validation: bool = False,
) -> PdfImportResult:
    """Shared PDF import pipeline for both CLI and Web UI.

    Extracts identifiers, enriches via Crossref/arXiv (recording explicit warnings on fallback),
    validates the PDF, and stores it by SHA-256 content hash.
    """
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF"):
        raise ValueError("Uploaded file is not a valid PDF (missing %PDF header)")

    stub, doi, arxiv_id, warnings = extract_pdf_stub_metadata(
        pdf_bytes, filename, existing_keys=existing_keys
    )
    rec = stub
    used_stub_fallback = True

    async with PoliteHttpClient(cfg) as client:
        if doi:
            try:
                rec = await resolve_identifier(doi, client, existing_keys=existing_keys)
                used_stub_fallback = False
            except RESOLVE_ERRORS as exc:
                msg = (
                    f"DOI lookup failed for '{doi}' ({exc}); "
                    "fell back to embedded PDF metadata — please verify citation fields."
                )
                logger.warning(msg)
                warnings.append(msg)
        if used_stub_fallback and arxiv_id:
            try:
                rec = await resolve_identifier(
                    f"arXiv:{arxiv_id}", client, existing_keys=existing_keys
                )
                used_stub_fallback = False
            except RESOLVE_ERRORS as exc:
                msg = (
                    f"arXiv lookup failed for '{arxiv_id}' ({exc}); "
                    "fell back to embedded PDF metadata — please verify citation fields."
                )
                logger.warning(msg)
                warnings.append(msg)

    if used_stub_fallback and not doi and not arxiv_id:
        warnings.append(
            "No DOI or arXiv ID found in PDF; used embedded PDF metadata — please verify citation fields."
        )

    validation = validate_pdf_bytes(
        pdf_bytes,
        rec.title,
        cfg.pdf_validation,
        allow_single_page=allow_single_page,
    )
    if not validation.valid and not skip_validation:
        raise ValueError(f"PDF validation failed: {'; '.join(validation.reasons)}")

    digest, _path, _new = blobs.put_bytes(pdf_bytes, ext=".pdf")
    rec.files.append(
        FileEntry(
            sha256=digest,
            original_name=filename,
            size_bytes=len(pdf_bytes),
            pages=validation.pages or None,
            word_count=validation.word_count or None,
            title_match_score=validation.title_match_score,
            validated=validation.valid,
            added_at=today_iso(),
        )
    )
    rec.access.status = "retrieved-pdf"
    rec.access.checked_at = today_iso()
    rec.access.source = "user"
    if warnings:
        rec.access.notes = "; ".join(warnings)

    return PdfImportResult(
        record=rec,
        validation=validation,
        warnings=warnings,
        used_stub_fallback=used_stub_fallback,
    )


def attach_pdf_bytes(
    record: PaperRecord,
    pdf_bytes: bytes,
    filename: str,
    cfg: CiteVaultConfig,
    blobs: BlobStore,
    *,
    allow_single_page: bool = False,
    skip_validation: bool = False,
) -> tuple[FileEntry, ValidationReport, bool]:
    """Shared PDF attach pipeline: validate, store by SHA-256, link to record, and update access."""
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF"):
        raise ValueError("Uploaded file is not a valid PDF (missing %PDF header)")

    report = validate_pdf_bytes(
        pdf_bytes,
        record.title,
        cfg.pdf_validation,
        allow_single_page=allow_single_page,
    )
    if not report.valid and not skip_validation:
        raise ValueError(f"PDF validation failed: {'; '.join(report.reasons)}")

    ext = Path(filename).suffix or ".pdf"
    digest, _path, created_new = blobs.put_bytes(pdf_bytes, ext=ext)
    entry = FileEntry(
        sha256=digest,
        original_name=filename,
        size_bytes=len(pdf_bytes),
        pages=report.pages or None,
        word_count=report.word_count or None,
        title_match_score=report.title_match_score,
        validated=report.valid,
        added_at=today_iso(),
    )
    if not any(f.sha256 == digest for f in record.files):
        record.files.append(entry)
    record.access.status = "retrieved-pdf"
    record.access.checked_at = today_iso()
    record.access.source = "user"
    return entry, report, created_new
