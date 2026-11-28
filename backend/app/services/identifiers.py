from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import Any

import httpx

from app.config import USER_AGENT
from app.models import Author, ItemType, ReferenceCreate
from app.repositories.references import normalize_arxiv_id, normalize_doi, normalize_pmid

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
    """Return (kind, normalized_value) where kind is 'doi' | 'arxiv' | 'pmid'."""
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
        arxiv_id = normalize_arxiv_id(m.group(1))
        if arxiv_id:
            return ("arxiv", arxiv_id)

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


async def fetch_by_doi(doi: str, client: httpx.AsyncClient) -> ReferenceCreate:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    cr_url = f"https://api.crossref.org/works/{doi}"
    resp = await client.get(cr_url, headers=headers)
    if resp.status_code == 200:
        msg: dict[str, Any] = resp.json().get("message", {})
        ref = _parse_crossref_work(msg, doi)
        if not ref.abstract:
            # Opportunistic OpenAlex enrichment for abstract if missing
            try:
                oa_resp = await client.get(
                    f"https://api.openalex.org/works/https://doi.org/{doi}",
                    headers=headers,
                    timeout=5.0,
                )
                if oa_resp.status_code == 200:
                    oa_data = oa_resp.json()
                    ref.abstract = _reconstruct_openalex_abstract(
                        oa_data.get("abstract_inverted_index")
                    )
            except Exception:
                pass
        return ref

    # Fallback to OpenAlex
    oa_url = f"https://api.openalex.org/works/https://doi.org/{doi}"
    oa_resp = await client.get(oa_url, headers=headers)
    if oa_resp.status_code == 200:
        return _parse_openalex_work(oa_resp.json(), doi)

    raise ValueError(f"Could not resolve DOI '{doi}' (Crossref HTTP {resp.status_code})")


def _parse_crossref_work(msg: dict[str, Any], doi: str) -> ReferenceCreate:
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
            date_str = "-".join(f"{int(p):02d}" if idx > 0 else str(int(p)) for idx, p in enumerate(parts))
            break

    containers = msg.get("container-title") or []
    journal = _strip_tags(containers[0]) if containers else None

    cr_type = msg.get("type", "journal-article")
    item_type: ItemType = CROSSREF_TYPE_MAP.get(cr_type, "misc")

    return ReferenceCreate(
        item_type=item_type,
        title=title or f"Untitled ({doi})",
        authors=authors,
        year=year,
        date_str=date_str,
        journal=journal,
        volume=msg.get("volume"),
        issue=msg.get("issue"),
        pages=msg.get("page"),
        publisher=msg.get("publisher"),
        doi=normalize_doi(msg.get("DOI") or doi),
        url=msg.get("URL") or f"https://doi.org/{doi}",
        abstract=_strip_tags(msg.get("abstract")),
    )


def _parse_openalex_work(data: dict[str, Any], doi: str) -> ReferenceCreate:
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
    date_str = data.get("publication_date") or (str(year) if year else None)
    loc = data.get("primary_location") or {}
    source = loc.get("source") or {}
    biblio = data.get("biblio") or {}
    first_p = biblio.get("first_page")
    last_p = biblio.get("last_page")
    pages = f"{first_p}-{last_p}" if first_p and last_p else (first_p or None)

    return ReferenceCreate(
        item_type="article-journal",
        title=title,
        authors=authors,
        year=int(year) if year else None,
        date_str=date_str,
        journal=source.get("display_name"),
        volume=biblio.get("volume"),
        issue=biblio.get("issue"),
        pages=pages,
        publisher=source.get("host_organization_name"),
        doi=normalize_doi(data.get("doi") or doi),
        url=loc.get("landing_page_url") or f"https://doi.org/{doi}",
        abstract=_reconstruct_openalex_abstract(data.get("abstract_inverted_index")),
    )


async def fetch_by_pmid(pmid: str, client: httpx.AsyncClient) -> ReferenceCreate:
    url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
    params = {"db": "pubmed", "id": pmid, "retmode": "xml"}
    resp = await client.get(url, params=params, headers={"User-Agent": USER_AGENT})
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

    return ReferenceCreate(
        item_type="article-journal",
        title=title or f"PMID:{pmid}",
        authors=authors,
        year=year,
        date_str=str(year) if year else None,
        journal=journal,
        volume=volume,
        issue=issue,
        pages=pages,
        doi=doi,
        pmid=pmid,
        url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        abstract=abstract,
    )


async def fetch_by_arxiv(arxiv_id: str, client: httpx.AsyncClient) -> ReferenceCreate:
    url = "https://export.arxiv.org/api/query"
    resp = await client.get(url, params={"id_list": arxiv_id}, headers={"User-Agent": USER_AGENT})
    if resp.status_code != 200:
        raise ValueError(f"arXiv lookup failed for '{arxiv_id}' (HTTP {resp.status_code})")

    ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    root = ET.fromstring(resp.text)
    entry = root.find("atom:entry", ns)
    if entry is None:
        raise ValueError(f"No arXiv entry found for '{arxiv_id}'")

    title_raw = entry.findtext("atom:title", default="", namespaces=ns)
    title = re.sub(r"\s+", " ", title_raw).strip()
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

    summary_raw = entry.findtext("atom:summary", default="", namespaces=ns)
    abstract = re.sub(r"\s+", " ", summary_raw).strip() or None

    doi_el = entry.findtext("arxiv:doi", default="", namespaces=ns)
    journal_ref = entry.findtext("arxiv:journal_ref", default="", namespaces=ns).strip() or None

    return ReferenceCreate(
        item_type="article-journal" if journal_ref else "preprint",
        title=title,
        authors=authors,
        year=year,
        date_str=date_str,
        journal=journal_ref or "arXiv",
        doi=normalize_doi(doi_el) if doi_el else None,
        arxiv_id=arxiv_id,
        url=f"https://arxiv.org/abs/{arxiv_id}",
        abstract=abstract,
    )


async def resolve_identifier(raw: str, client: httpx.AsyncClient) -> ReferenceCreate:
    detected = detect_identifier(raw)
    if not detected:
        raise ValueError(
            f"Unrecognized identifier '{raw}'. Supported formats: DOI (10.xxxx/...), PMID, or arXiv ID (e.g. 1706.03762)."
        )
    kind, value = detected
    if kind == "doi":
        return await fetch_by_doi(value, client)
    if kind == "pmid":
        return await fetch_by_pmid(value, client)
    return await fetch_by_arxiv(value, client)
