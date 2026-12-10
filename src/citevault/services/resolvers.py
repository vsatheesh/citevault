"""Scholarly metadata resolvers for DOIs (Crossref + OpenAlex), PubMed PMIDs, and arXiv IDs."""

from __future__ import annotations

import html
import logging
import re
import xml.etree.ElementTree as ET
from typing import Any

import httpx

logger = logging.getLogger(__name__)

from citevault.models import (
    Author,
    ItemType,
    PaperRecord,
    RetractionStatus,
    generate_cite_key,
    normalize_arxiv_id,
    normalize_doi,
    normalize_pmid,
    today_iso,
)
from citevault.services.http_client import PoliteHttpClient

CROSSREF_TYPE_MAP: dict[str, ItemType] = {
    "journal-article": "article-journal",
    "proceedings-article": "paper-conference",
    "book": "book",
    "monograph": "book",
    "edited-book": "book",
    "book-chapter": "chapter",
    "dissertation": "thesis",
    "report": "report",
    "posted-content": "preprint",
}

DOI_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/\S+)$", re.IGNORECASE)
ARXIV_RE = re.compile(
    r"^(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:\s*)?(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)(?:\.pdf)?$",
    re.IGNORECASE,
)
PMID_RE = re.compile(r"^(?:https?://pubmed\.ncbi\.nlm\.nih\.gov/|pmid:\s*)?(\d{5,9})/?$", re.IGNORECASE)


def detect_identifier(raw: str) -> tuple[str, str] | None:
    s = raw.strip()
    if not s:
        return None
    m = DOI_RE.match(s)
    if m:
        doi = normalize_doi(m.group(1))
        if doi:
            return ("doi", doi)
    m = ARXIV_RE.match(s)
    if m and ("." in m.group(1) or "/" in m.group(1)):
        aid = normalize_arxiv_id(m.group(1))
        if aid:
            return ("arxiv", aid)
    m = PMID_RE.match(s)
    if m:
        pmid = normalize_pmid(m.group(1))
        if pmid:
            return ("pmid", pmid)
    return None


def _strip_tags(text: str | None) -> str | None:
    if not text:
        return None
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or None


def _reconstruct_openalex_abstract(inverted_index: dict[str, list[int]] | None) -> str | None:
    if not inverted_index:
        return None
    positions: list[tuple[int, str]] = []
    for word, idxs in inverted_index.items():
        for i in idxs:
            positions.append((i, word))
    if not positions:
        return None
    positions.sort(key=lambda x: x[0])
    return " ".join(w for _, w in positions)


def extract_crossref_relations(msg: dict[str, Any]) -> tuple[list[str], str | None, str | None]:
    """Extract (version_dois, preprint_doi, published_doi) from Crossref relation metadata."""
    rel = msg.get("relation") or {}
    version_dois: list[str] = []
    preprint_doi: str | None = None
    published_doi: str | None = None

    for key in ("is-version-of", "has-version"):
        for item in rel.get(key) or []:
            if item.get("id-type") == "doi" and item.get("id"):
                d = normalize_doi(item["id"])
                if d and d not in version_dois:
                    version_dois.append(d)

    for item in rel.get("has-preprint") or []:
        if item.get("id-type") == "doi" and item.get("id"):
            preprint_doi = normalize_doi(item["id"])
            break

    for item in rel.get("is-preprint-of") or []:
        if item.get("id-type") == "doi" and item.get("id"):
            published_doi = normalize_doi(item["id"])
            break

    return version_dois, preprint_doi, published_doi


def extract_crossref_retraction(msg: dict[str, Any]) -> tuple[RetractionStatus, str | None]:
    """Detect retraction, correction, or expression-of-concern from Crossref metadata."""
    for upd in msg.get("updated-by") or []:
        utype = str(upd.get("type") or "").lower()
        udoi = normalize_doi(upd.get("DOI"))
        if "retract" in utype:
            return "retracted", udoi
        if "expression" in utype or "concern" in utype:
            return "expression-of-concern", udoi
        if "correct" in utype or "errat" in utype or "corrigend" in utype:
            return "corrected", udoi

    for upd in msg.get("update-to") or []:
        utype = str(upd.get("type") or "").lower()
        udoi = normalize_doi(upd.get("DOI"))
        if "retract" in utype:
            return "retracted", udoi

    title_str = " ".join(msg.get("title") or []).lower()
    if title_str.startswith("retracted:") or title_str.startswith("retraction:"):
        return "retracted", normalize_doi(msg.get("DOI"))

    return "none", None


async def fetch_crossref_raw(doi: str, client: PoliteHttpClient) -> dict[str, Any] | None:
    resp = await client.get(
        f"https://api.crossref.org/works/{doi}",
        headers={"Accept": "application/json"},
    )
    if resp.status_code != 200:
        return None
    return resp.json().get("message", {})


async def resolve_doi(
    doi: str,
    client: PoliteHttpClient,
    existing_keys: set[str] | None = None,
) -> PaperRecord:
    msg = await fetch_crossref_raw(doi, client)
    if msg is not None:
        return await _record_from_crossref(msg, doi, client, existing_keys)

    # Fallback to OpenAlex
    oa_resp = await client.get(f"https://api.openalex.org/works/https://doi.org/{doi}")
    if oa_resp.status_code == 200:
        return _record_from_openalex(oa_resp.json(), doi, existing_keys)

    raise ValueError(f"Could not resolve DOI '{doi}' via Crossref or OpenAlex")


async def _record_from_crossref(
    msg: dict[str, Any],
    doi: str,
    client: PoliteHttpClient,
    existing_keys: set[str] | None,
) -> PaperRecord:
    titles = msg.get("title") or []
    title = _strip_tags(titles[0]) if titles else f"Untitled ({doi})"

    authors: list[Author] = []
    for a in msg.get("author") or []:
        if a.get("family") or a.get("given"):
            authors.append(Author(family=a.get("family", ""), given=a.get("given", "")))
        elif a.get("name"):
            authors.append(Author(literal=a["name"]))

    year: int | None = None
    date_str: str | None = None
    for key in ("published-print", "published-online", "issued", "created"):
        dp = (msg.get(key) or {}).get("date-parts")
        if dp and dp[0] and dp[0][0]:
            parts = dp[0]
            year = int(parts[0])
            date_str = "-".join(
                f"{int(p):02d}" if idx > 0 else str(int(p)) for idx, p in enumerate(parts)
            )
            break

    containers = msg.get("container-title") or []
    journal = _strip_tags(containers[0]) if containers else None
    item_type: ItemType = CROSSREF_TYPE_MAP.get(msg.get("type", "journal-article"), "misc")
    norm_doi = normalize_doi(msg.get("DOI") or doi)
    version_dois, preprint_doi, published_doi = extract_crossref_relations(msg)
    retraction_status, retraction_doi = extract_crossref_retraction(msg)

    abstract = _strip_tags(msg.get("abstract"))
    abstract_source = "crossref" if abstract else None
    if not abstract and norm_doi:
        try:
            oa_resp = await client.get(f"https://api.openalex.org/works/https://doi.org/{norm_doi}")
            if oa_resp.status_code == 200:
                abstract = _reconstruct_openalex_abstract(
                    oa_resp.json().get("abstract_inverted_index")
                )
                if abstract:
                    abstract_source = "openalex"
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("OpenAlex abstract enrichment failed for %s: %s", norm_doi, exc)

    cite_key = generate_cite_key(authors, year, title or "", existing_keys=existing_keys)
    rec = PaperRecord(
        cite_key=cite_key,
        item_type=item_type,
        title=title or f"Untitled ({doi})",
        authors=authors,
        year=year,
        date=date_str,
        journal=journal,
        volume=msg.get("volume"),
        issue=msg.get("issue"),
        pages=msg.get("page"),
        publisher=msg.get("publisher"),
        doi=norm_doi,
        version_dois=version_dois,
        preprint_doi=preprint_doi,
        published_doi=published_doi,
        url=msg.get("URL") or (f"https://doi.org/{norm_doi}" if norm_doi else None),
        abstract=abstract,
    )
    rec.quality.doi_verified = True
    rec.quality.doi_verified_at = today_iso()
    rec.quality.retraction_status = retraction_status
    rec.quality.retraction_notice_doi = retraction_doi

    rec.set_provenance(["title", "authors", "year", "journal", "doi"], "crossref")
    if abstract_source:
        rec.set_provenance(["abstract"], abstract_source)  # type: ignore[arg-type]
    return rec


def _record_from_openalex(
    data: dict[str, Any], doi: str, existing_keys: set[str] | None
) -> PaperRecord:
    title = _strip_tags(data.get("display_name") or data.get("title")) or f"Untitled ({doi})"
    authors: list[Author] = []
    for auth in data.get("authorships") or []:
        name = (auth.get("author") or {}).get("display_name")
        if name:
            parts = name.strip().rsplit(" ", 1)
            if len(parts) == 2:
                authors.append(Author(given=parts[0], family=parts[1]))
            else:
                authors.append(Author(literal=name))

    year = data.get("publication_year")
    loc = data.get("primary_location") or {}
    source = loc.get("source") or {}
    biblio = data.get("biblio") or {}
    fp, lp = biblio.get("first_page"), biblio.get("last_page")
    pages = f"{fp}-{lp}" if fp and lp else (fp or None)
    norm_doi = normalize_doi(data.get("doi") or doi)

    cite_key = generate_cite_key(authors, int(year) if year else None, title, existing_keys=existing_keys)
    rec = PaperRecord(
        cite_key=cite_key,
        item_type="article-journal",
        title=title,
        authors=authors,
        year=int(year) if year else None,
        date=data.get("publication_date") or (str(year) if year else None),
        journal=source.get("display_name"),
        volume=biblio.get("volume"),
        issue=biblio.get("issue"),
        pages=pages,
        publisher=source.get("host_organization_name"),
        doi=norm_doi,
        url=loc.get("landing_page_url") or (f"https://doi.org/{norm_doi}" if norm_doi else None),
        abstract=_reconstruct_openalex_abstract(data.get("abstract_inverted_index")),
    )
    rec.set_provenance(["title", "authors", "year", "journal", "doi", "abstract"], "openalex")
    return rec


async def resolve_pmid(
    pmid: str,
    client: PoliteHttpClient,
    existing_keys: set[str] | None = None,
) -> PaperRecord:
    resp = await client.get(
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
        params={"db": "pubmed", "id": pmid, "retmode": "xml"},
    )
    if resp.status_code != 200:
        raise ValueError(f"PubMed lookup failed for PMID '{pmid}' (HTTP {resp.status_code})")

    root = ET.fromstring(resp.text)
    article = root.find(".//PubmedArticle")
    if article is None:
        raise ValueError(f"No PubMed article found for PMID '{pmid}'")

    title_el = article.find(".//Article/ArticleTitle")
    title = _strip_tags("".join(title_el.itertext())) if title_el is not None else f"PMID:{pmid}"

    authors: list[Author] = []
    for a_el in article.findall(".//AuthorList/Author"):
        last = a_el.findtext("LastName")
        fore = a_el.findtext("ForeName") or a_el.findtext("Initials")
        coll = a_el.findtext("CollectiveName")
        if last or fore:
            authors.append(Author(family=(last or "").strip(), given=(fore or "").strip()))
        elif coll:
            authors.append(Author(literal=coll.strip()))

    year_text = (
        article.findtext(".//Journal/JournalIssue/PubDate/Year")
        or article.findtext(".//Journal/JournalIssue/PubDate/MedlineDate")
        or article.findtext(".//ArticleDate/Year")
    )
    year: int | None = None
    if year_text:
        ym = re.search(r"(\d{4})", year_text)
        if ym:
            year = int(ym.group(1))

    journal = article.findtext(".//Journal/Title") or article.findtext(".//Journal/ISOAbbreviation")
    volume = article.findtext(".//Journal/JournalIssue/Volume")
    issue = article.findtext(".//Journal/JournalIssue/Issue")
    pages = article.findtext(".//Pagination/MedlinePgn")

    doi: str | None = None
    for aid in article.findall(".//ArticleIdList/ArticleId"):
        if aid.attrib.get("IdType") == "doi" and aid.text:
            doi = normalize_doi(aid.text)
            break

    abs_parts = []
    for ab in article.findall(".//Abstract/AbstractText"):
        label = ab.attrib.get("Label")
        text = "".join(ab.itertext()).strip()
        if text:
            abs_parts.append(f"{label}: {text}" if label else text)
    abstract = "\n\n".join(abs_parts) if abs_parts else None

    cite_key = generate_cite_key(authors, year, title or "", existing_keys=existing_keys)
    rec = PaperRecord(
        cite_key=cite_key,
        item_type="article-journal",
        title=title or f"PMID:{pmid}",
        authors=authors,
        year=year,
        date=str(year) if year else None,
        journal=journal,
        volume=volume,
        issue=issue,
        pages=pages,
        doi=doi,
        pmid=pmid,
        url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        abstract=abstract,
    )
    rec.set_provenance(["title", "authors", "year", "journal", "pmid", "abstract"], "pubmed")
    return rec


async def resolve_arxiv(
    arxiv_id: str,
    client: PoliteHttpClient,
    existing_keys: set[str] | None = None,
) -> PaperRecord:
    resp = await client.get(
        "https://export.arxiv.org/api/query",
        params={"id_list": arxiv_id},
    )
    if resp.status_code != 200:
        raise ValueError(f"arXiv lookup failed for '{arxiv_id}' (HTTP {resp.status_code})")

    ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    root = ET.fromstring(resp.text)
    entry = root.find("atom:entry", ns)
    if entry is None:
        raise ValueError(f"No arXiv entry found for '{arxiv_id}'")

    title = re.sub(r"\s+", " ", entry.findtext("atom:title", default="", namespaces=ns)).strip()
    if not title or title.lower() == "error":
        raise ValueError(f"Invalid arXiv entry for '{arxiv_id}'")

    authors: list[Author] = []
    for a_el in entry.findall("atom:author", ns):
        name = (a_el.findtext("atom:name", default="", namespaces=ns) or "").strip()
        if name:
            parts = name.rsplit(" ", 1)
            if len(parts) == 2:
                authors.append(Author(given=parts[0], family=parts[1]))
            else:
                authors.append(Author(literal=name))

    published = entry.findtext("atom:published", default="", namespaces=ns)
    year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
    date_str = published[:10] if len(published) >= 10 else (str(year) if year else None)
    abstract = re.sub(r"\s+", " ", entry.findtext("atom:summary", default="", namespaces=ns)).strip() or None
    doi_el = entry.findtext("arxiv:doi", default="", namespaces=ns)
    journal_ref = entry.findtext("arxiv:journal_ref", default="", namespaces=ns).strip() or None
    pub_doi = normalize_doi(doi_el) if doi_el else None

    cite_key = generate_cite_key(authors, year, title, existing_keys=existing_keys)
    rec = PaperRecord(
        cite_key=cite_key,
        item_type="article-journal" if journal_ref else "preprint",
        title=title,
        authors=authors,
        year=year,
        date=date_str,
        journal=journal_ref or "arXiv",
        doi=pub_doi,
        published_doi=pub_doi,
        arxiv_id=arxiv_id,
        url=f"https://arxiv.org/abs/{arxiv_id}",
        abstract=abstract,
    )
    rec.set_provenance(["title", "authors", "year", "arxiv_id", "abstract"], "arxiv")
    return rec


async def resolve_identifier(
    raw: str,
    client: PoliteHttpClient,
    existing_keys: set[str] | None = None,
) -> PaperRecord:
    detected = detect_identifier(raw)
    if not detected:
        raise ValueError(
            f"Unrecognized identifier '{raw}'. Supported: DOI (10.xxxx/...), PMID, or arXiv ID."
        )
    kind, val = detected
    if kind == "doi":
        return await resolve_doi(val, client, existing_keys=existing_keys)
    if kind == "pmid":
        return await resolve_pmid(val, client, existing_keys=existing_keys)
    return await resolve_arxiv(val, client, existing_keys=existing_keys)
