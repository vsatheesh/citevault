from __future__ import annotations

import re

import bibtexparser
from bibtexparser.bparser import BibTexParser
from bibtexparser.customization import convert_to_unicode
import rispy

from app.models import Author, ItemType, ReferenceCreate
from app.repositories.references import normalize_arxiv_id, normalize_doi, normalize_pmid

BIBTEX_TO_CSL_TYPE: dict[str, ItemType] = {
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

RIS_TO_CSL_TYPE: dict[str, ItemType] = {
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


def _clean_braces(text: str | None) -> str | None:
    if not text:
        return None
    s = re.sub(r"[{}]", "", text)
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def _parse_author_name(name: str) -> Author:
    s = name.strip()
    if s.startswith("{") and s.endswith("}"):
        return Author(literal=s[1:-1].strip())
    s = re.sub(r"[{}]", "", s).strip()
    if "," in s:
        parts = [p.strip() for p in s.split(",", 1)]
        return Author(family=parts[0], given=parts[1] if len(parts) > 1 else "")
    parts = s.rsplit(" ", 1)
    if len(parts) == 2:
        return Author(given=parts[0], family=parts[1])
    return Author(literal=s)


def _parse_bibtex_authors(raw: str | None) -> list[Author]:
    if not raw:
        return []
    # Split on ' and ' outside braces
    parts = re.split(r"\s+and\s+", raw.strip(), flags=re.IGNORECASE)
    return [_parse_author_name(p) for p in parts if p.strip()]


def _extract_year(val: str | None) -> int | None:
    if not val:
        return None
    m = re.search(r"(\d{4})", str(val))
    return int(m.group(1)) if m else None


def parse_bibtex(text: str) -> list[ReferenceCreate]:
    parser = BibTexParser(common_strings=True)
    parser.customization = convert_to_unicode
    parser.ignore_nonstandard_types = False
    db = bibtexparser.loads(text, parser=parser)

    refs: list[ReferenceCreate] = []
    for entry in db.entries:
        etype = entry.get("ENTRYTYPE", "misc").lower()
        item_type: ItemType = BIBTEX_TO_CSL_TYPE.get(etype, "misc")
        title = _clean_braces(entry.get("title")) or "Untitled"
        authors = _parse_bibtex_authors(entry.get("author"))
        year = _extract_year(entry.get("year") or entry.get("date"))
        journal = _clean_braces(entry.get("journal") or entry.get("booktitle"))
        pages = _clean_braces(entry.get("pages"))
        if pages:
            pages = pages.replace("--", "-")

        arxiv_id = None
        if entry.get("eprint") and (entry.get("archiveprefix", "").lower() == "arxiv" or re.match(r"^\d{4}\.\d{4,5}", entry["eprint"])):
            arxiv_id = normalize_arxiv_id(entry["eprint"])

        keywords_raw = _clean_braces(entry.get("keywords"))
        tag_names = [k.strip() for k in re.split(r"[,;]", keywords_raw) if k.strip()] if keywords_raw else []

        refs.append(
            ReferenceCreate(
                cite_key=entry.get("ID") or None,
                item_type=item_type,
                title=title,
                authors=authors,
                year=year,
                date_str=_clean_braces(entry.get("date")) or (str(year) if year else None),
                journal=journal,
                volume=_clean_braces(entry.get("volume")),
                issue=_clean_braces(entry.get("number")),
                pages=pages,
                publisher=_clean_braces(entry.get("publisher")),
                doi=normalize_doi(entry.get("doi")),
                pmid=normalize_pmid(entry.get("pmid")),
                arxiv_id=arxiv_id,
                url=_clean_braces(entry.get("url")),
                abstract=_clean_braces(entry.get("abstract")),
                tag_names=tag_names,
            )
        )
    return refs


def parse_ris(text: str) -> list[ReferenceCreate]:
    entries = rispy.loads(text)
    refs: list[ReferenceCreate] = []
    for e in entries:
        rtype = str(e.get("type_of_reference", "GEN")).upper()
        item_type: ItemType = RIS_TO_CSL_TYPE.get(rtype, "misc")
        title = (
            e.get("title")
            or e.get("primary_title")
            or e.get("secondary_title")
            or "Untitled"
        )
        raw_authors = e.get("authors") or e.get("first_authors") or []
        authors = [_parse_author_name(a) for a in raw_authors if a and a.strip()]

        year = _extract_year(e.get("year") or e.get("publication_year") or e.get("date"))
        journal = e.get("journal_name") or e.get("secondary_title") or e.get("alternate_title3")
        sp = e.get("start_page")
        ep = e.get("end_page")
        pages = f"{sp}-{ep}" if sp and ep else (str(sp) if sp else None)

        urls = e.get("urls") or []
        url = e.get("url") or (urls[0] if urls else None)
        tag_names = [k.strip() for k in (e.get("keywords") or []) if k and k.strip()]

        refs.append(
            ReferenceCreate(
                cite_key=e.get("id") or None,
                item_type=item_type,
                title=str(title).strip(),
                authors=authors,
                year=year,
                date_str=str(e.get("date") or year) if (e.get("date") or year) else None,
                journal=str(journal).strip() if journal else None,
                volume=str(e["volume"]) if e.get("volume") else None,
                issue=str(e["number"]) if e.get("number") else None,
                pages=pages,
                publisher=str(e["publisher"]).strip() if e.get("publisher") else None,
                doi=normalize_doi(e.get("doi")),
                url=str(url).strip() if url else None,
                abstract=str(e["abstract"]).strip() if e.get("abstract") else None,
                tag_names=tag_names,
            )
        )
    return refs


def detect_and_parse(text: str, fmt: str = "auto") -> list[ReferenceCreate]:
    stripped = text.strip()
    if not stripped:
        return []
    if fmt == "bibtex":
        return parse_bibtex(stripped)
    if fmt == "ris":
        return parse_ris(stripped)
    # Auto-detect
    if re.search(r"^TY\s{1,2}-\s+", stripped, flags=re.MULTILINE):
        return parse_ris(stripped)
    if re.search(r"@\w+\s*\{", stripped):
        return parse_bibtex(stripped)
    raise ValueError("Could not detect BibTeX or RIS format in the provided text.")
