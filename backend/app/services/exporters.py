from __future__ import annotations

import json
import re
from typing import Any

from app.models import Author, ReferenceBase, ReferenceOut

CSL_TO_BIBTEX_TYPE: dict[str, str] = {
    "article-journal": "article",
    "paper-conference": "inproceedings",
    "book": "book",
    "chapter": "incollection",
    "thesis": "phdthesis",
    "report": "techreport",
    "webpage": "misc",
    "preprint": "misc",
    "misc": "misc",
}

CSL_TO_RIS_TYPE: dict[str, str] = {
    "article-journal": "JOUR",
    "paper-conference": "CONF",
    "book": "BOOK",
    "chapter": "CHAP",
    "thesis": "THES",
    "report": "RPRT",
    "webpage": "ELEC",
    "preprint": "UNPB",
    "misc": "GEN",
}


def reference_to_csl(ref: ReferenceBase | ReferenceOut, ref_id: str | None = None) -> dict[str, Any]:
    """Convert a reference model to standard CSL-JSON."""
    csl_type = "article" if ref.item_type == "preprint" else ref.item_type
    if csl_type == "misc":
        csl_type = "document"

    csl: dict[str, Any] = {
        "id": ref.cite_key or ref_id or "ref",
        "type": csl_type,
        "title": ref.title,
    }

    if ref.authors:
        csl_authors = []
        for a in ref.authors:
            if a.literal:
                csl_authors.append({"literal": a.literal})
            else:
                entry: dict[str, str] = {}
                if a.family:
                    entry["family"] = a.family
                if a.given:
                    entry["given"] = a.given
                if entry:
                    csl_authors.append(entry)
        if csl_authors:
            csl["author"] = csl_authors

    if ref.date_str:
        parts = _parse_date_parts(ref.date_str)
        if parts:
            csl["issued"] = {"date-parts": [parts]}
    elif ref.year:
        csl["issued"] = {"date-parts": [[ref.year]]}

    if ref.journal:
        csl["container-title"] = ref.journal
    if ref.volume:
        csl["volume"] = ref.volume
    if ref.issue:
        csl["issue"] = ref.issue
    if ref.pages:
        csl["page"] = ref.pages
    if ref.publisher:
        csl["publisher"] = ref.publisher
    if ref.doi:
        csl["DOI"] = ref.doi
    if ref.pmid:
        csl["PMID"] = ref.pmid
    if ref.url:
        csl["URL"] = ref.url
    if ref.abstract:
        csl["abstract"] = ref.abstract
    if ref.arxiv_id and not ref.journal:
        csl["container-title"] = f"arXiv:{ref.arxiv_id}"
        csl["publisher"] = ref.publisher or "arXiv"

    return csl


def _parse_date_parts(date_str: str) -> list[int]:
    m = re.match(r"^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?", date_str.strip())
    if not m:
        return []
    return [int(g) for g in m.groups() if g is not None]


def _escape_bibtex(value: str) -> str:
    return value.replace("\r\n", " ").replace("\n", " ").strip()


def _format_bibtex_authors(authors: list[Author]) -> str:
    formatted: list[str] = []
    for a in authors:
        if a.literal:
            formatted.append("{" + _escape_bibtex(a.literal) + "}")
        elif a.family and a.given:
            formatted.append(f"{_escape_bibtex(a.family)}, {_escape_bibtex(a.given)}")
        elif a.family or a.given:
            formatted.append(_escape_bibtex(a.family or a.given))
    return " and ".join(formatted)


def export_bibtex(refs: list[ReferenceOut]) -> str:
    entries: list[str] = []
    for r in refs:
        btype = CSL_TO_BIBTEX_TYPE.get(r.item_type, "misc")
        fields: list[tuple[str, str]] = []
        if r.title:
            fields.append(("title", _escape_bibtex(r.title)))
        if r.authors:
            fields.append(("author", _format_bibtex_authors(r.authors)))
        if r.journal:
            key = "booktitle" if btype in ("inproceedings", "incollection") else "journal"
            fields.append((key, _escape_bibtex(r.journal)))
        if r.year:
            fields.append(("year", str(r.year)))
        if r.volume:
            fields.append(("volume", _escape_bibtex(r.volume)))
        if r.issue:
            fields.append(("number", _escape_bibtex(r.issue)))
        if r.pages:
            fields.append(("pages", _escape_bibtex(r.pages)))
        if r.publisher:
            fields.append(("publisher", _escape_bibtex(r.publisher)))
        if r.doi:
            fields.append(("doi", _escape_bibtex(r.doi)))
        if r.url:
            fields.append(("url", _escape_bibtex(r.url)))
        if r.arxiv_id:
            fields.append(("eprint", _escape_bibtex(r.arxiv_id)))
            fields.append(("archivePrefix", "arXiv"))
        if r.pmid:
            fields.append(("pmid", _escape_bibtex(r.pmid)))
        if r.abstract:
            fields.append(("abstract", _escape_bibtex(r.abstract)))

        lines = [f"@{btype}{{{r.cite_key},"]
        for k, v in fields:
            lines.append(f"  {k} = {{{v}}},")
        lines.append("}")
        entries.append("\n".join(lines))
    return "\n\n".join(entries) + ("\n" if entries else "")


def export_ris(refs: list[ReferenceOut]) -> str:
    blocks: list[str] = []
    for r in refs:
        lines: list[str] = [f"TY  - {CSL_TO_RIS_TYPE.get(r.item_type, 'GEN')}"]
        lines.append(f"ID  - {r.cite_key}")
        if r.title:
            lines.append(f"TI  - {r.title.strip()}")
        for a in r.authors:
            name = a.display_name()
            if name:
                lines.append(f"AU  - {name}")
        if r.year:
            lines.append(f"PY  - {r.year}")
        if r.date_str:
            lines.append(f"DA  - {r.date_str}")
        if r.journal:
            lines.append(f"JO  - {r.journal.strip()}")
        if r.volume:
            lines.append(f"VL  - {r.volume}")
        if r.issue:
            lines.append(f"IS  - {r.issue}")
        if r.pages:
            parts = re.split(r"[-–—]+", r.pages, maxsplit=1)
            lines.append(f"SP  - {parts[0].strip()}")
            if len(parts) > 1 and parts[1].strip():
                lines.append(f"EP  - {parts[1].strip()}")
        if r.publisher:
            lines.append(f"PB  - {r.publisher}")
        if r.doi:
            lines.append(f"DO  - {r.doi}")
        if r.url:
            lines.append(f"UR  - {r.url}")
        if r.abstract:
            lines.append(f"AB  - {r.abstract.replace(chr(10), ' ').strip()}")
        for t in r.tags:
            lines.append(f"KW  - {t.name}")
        lines.append("ER  - ")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def export_csl_json(refs: list[ReferenceOut]) -> str:
    return json.dumps([r.csl_json for r in refs], indent=2, ensure_ascii=False) + "\n"
