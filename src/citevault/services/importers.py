from __future__ import annotations

import io
import re
from pathlib import Path

import bibtexparser
import rispy
from bibtexparser.bparser import BibTexParser
from bibtexparser.customization import convert_to_unicode
from pypdf import PdfReader

from citevault.models import (
    Author,
    ItemType,
    PaperRecord,
    generate_cite_key,
    normalize_arxiv_id,
    normalize_doi,
    normalize_pmid,
)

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


def extract_pdf_stub_metadata(
    pdf_bytes: bytes,
    filename: str,
    existing_keys: set[str] | None = None,
) -> tuple[PaperRecord, str | None, str | None]:
    """Extract fallback metadata + (doi, arxiv_id) from a PDF."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    meta = reader.metadata or {}
    raw_title = str(meta.get("/Title") or "").strip()
    raw_author = str(meta.get("/Author") or "").strip()
    raw_date = str(meta.get("/CreationDate") or meta.get("/ModDate") or "").strip()

    year = _extract_year(raw_date)
    head_pages = []
    for p in reader.pages[:3]:
        try:
            head_pages.append(p.extract_text() or "")
        except Exception:
            pass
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
    return rec, doi, arxiv_id
