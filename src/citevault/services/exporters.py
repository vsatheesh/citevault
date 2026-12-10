"""Exporters for BibTeX, RIS, CSL-JSON, and configurable Markdown/CSV comparison tables."""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from citevault.config import CompareColumn, DEFAULT_COMPARE_COLUMNS
from citevault.models import Author, PaperRecord

CSL_TO_BIBTEX: dict[str, str] = {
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

CSL_TO_RIS: dict[str, str] = {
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


def record_to_csl(rec: PaperRecord, *, include_abstract: bool = True) -> dict[str, Any]:
    csl_type = "article" if rec.item_type == "preprint" else rec.item_type
    if csl_type == "misc":
        csl_type = "document"
    csl: dict[str, Any] = {
        "id": rec.cite_key,
        "type": csl_type,
        "title": rec.title,
    }
    if rec.authors:
        csl["author"] = [
            {"literal": a.literal}
            if a.literal
            else {k: v for k, v in (("family", a.family), ("given", a.given)) if v}
            for a in rec.authors
        ]
    if rec.date:
        m = re.match(r"^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?", rec.date.strip())
        if m:
            csl["issued"] = {"date-parts": [[int(g) for g in m.groups() if g is not None]]}
    elif rec.year:
        csl["issued"] = {"date-parts": [[rec.year]]}
    if rec.journal:
        csl["container-title"] = rec.journal
    if rec.volume:
        csl["volume"] = rec.volume
    if rec.issue:
        csl["issue"] = rec.issue
    if rec.pages:
        csl["page"] = rec.pages
    if rec.publisher:
        csl["publisher"] = rec.publisher
    if rec.doi:
        csl["DOI"] = rec.doi
    if rec.pmid:
        csl["PMID"] = rec.pmid
    if rec.url:
        csl["URL"] = rec.url
    if include_abstract and rec.abstract:
        csl["abstract"] = rec.abstract
    return csl


def _bib_authors(authors: list[Author]) -> str:
    parts: list[str] = []
    for a in authors:
        if a.literal:
            parts.append("{" + a.literal.strip() + "}")
        elif a.family and a.given:
            parts.append(f"{a.family}, {a.given}")
        elif a.family or a.given:
            parts.append(a.family or a.given)
    return " and ".join(parts)


def export_bibtex(records: list[PaperRecord]) -> str:
    blocks: list[str] = []
    for r in records:
        btype = CSL_TO_BIBTEX.get(r.item_type, "misc")
        fields: list[tuple[str, str]] = [("title", r.title.replace("\n", " ").strip())]
        if r.authors:
            fields.append(("author", _bib_authors(r.authors)))
        if r.journal:
            key = "booktitle" if btype in ("inproceedings", "incollection") else "journal"
            fields.append((key, r.journal.strip()))
        if r.year:
            fields.append(("year", str(r.year)))
        if r.volume:
            fields.append(("volume", r.volume))
        if r.issue:
            fields.append(("number", r.issue))
        if r.pages:
            fields.append(("pages", r.pages))
        if r.publisher:
            fields.append(("publisher", r.publisher))
        if r.doi:
            fields.append(("doi", r.doi))
        if r.url:
            fields.append(("url", r.url))
        if r.arxiv_id:
            fields.append(("eprint", r.arxiv_id))
            fields.append(("archivePrefix", "arXiv"))
        if r.pmid:
            fields.append(("pmid", r.pmid))
        if r.tags:
            fields.append(("keywords", ", ".join(r.tags)))

        lines = [f"@{btype}{{{r.cite_key},"]
        for k, v in fields:
            lines.append(f"  {k} = {{{v}}},")
        lines.append("}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def export_ris(records: list[PaperRecord]) -> str:
    blocks: list[str] = []
    for r in records:
        lines = [f"TY  - {CSL_TO_RIS.get(r.item_type, 'GEN')}", f"ID  - {r.cite_key}"]
        lines.append(f"TI  - {r.title.strip()}")
        for a in r.authors:
            if a.display_name():
                lines.append(f"AU  - {a.display_name()}")
        if r.year:
            lines.append(f"PY  - {r.year}")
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
        if r.doi:
            lines.append(f"DO  - {r.doi}")
        if r.url:
            lines.append(f"UR  - {r.url}")
        for t in r.tags:
            lines.append(f"KW  - {t}")
        lines.append("ER  - ")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def export_csl_json(records: list[PaperRecord], *, include_abstract: bool = True) -> str:
    return (
        json.dumps(
            [record_to_csl(r, include_abstract=include_abstract) for r in records],
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )


COMPARE_COLUMNS: list[tuple[str, str]] = [
    (c.key, c.label) for c in DEFAULT_COMPARE_COLUMNS
]


def _format_cell(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "yes" if val else "no"
    if isinstance(val, list):
        return ", ".join(str(x) for x in val)
    return str(val)


def _extract_compare_value(rec: PaperRecord, key: str) -> str:
    if key == "verified":
        ver_vals = list(rec.verification.values())
        if not ver_vals:
            return "—"
        return "yes" if all(v.checked_against_abstract for v in ver_vals) else "NO"
    if key == "access":
        return rec.access.status
    if key == "authors":
        return "; ".join(a.display_name() for a in rec.authors)

    # Support dotted paths: custom.species, custom.extra.cenh3_modification, quality.retraction_status
    if "." in key:
        cur: Any = rec
        for part in key.split("."):
            if isinstance(cur, dict):
                cur = cur.get(part)
            else:
                cur = getattr(cur, part, None)
            if cur is None:
                return ""
        return _format_cell(cur)

    # Shorthand keys: check top-level record, then custom fields, then custom.extra
    if hasattr(rec, key):
        return _format_cell(getattr(rec, key))
    if hasattr(rec.custom, key):
        return _format_cell(getattr(rec.custom, key))
    if key in rec.custom.extra:
        return _format_cell(rec.custom.extra[key])
    return ""


def _resolve_columns(columns: list[CompareColumn] | None) -> list[tuple[str, str]]:
    if not columns:
        return COMPARE_COLUMNS
    return [(c.key, c.label) for c in columns]


def build_comparison_rows(
    records: list[PaperRecord],
    columns: list[CompareColumn] | None = None,
) -> list[dict[str, str]]:
    cols = _resolve_columns(columns)
    rows: list[dict[str, str]] = []
    for r in records:
        row = {k: _extract_compare_value(r, k) for k, _ in cols}
        if "cite_key" not in row:
            row["cite_key"] = r.cite_key
        rows.append(row)
    return rows


def export_comparison_markdown(
    records: list[PaperRecord],
    columns: list[CompareColumn] | None = None,
) -> str:
    cols = _resolve_columns(columns)
    rows = build_comparison_rows(records, columns=columns)
    header = "| " + " | ".join(label for _, label in cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    lines = [header, sep]
    for row in rows:
        vals = [row.get(k, "").replace("|", "\\|") for k, _ in cols]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines) + "\n"


def export_comparison_csv(
    records: list[PaperRecord],
    columns: list[CompareColumn] | None = None,
) -> str:
    cols = _resolve_columns(columns)
    rows = build_comparison_rows(records, columns=columns)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=[k for k, _ in cols], extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()
