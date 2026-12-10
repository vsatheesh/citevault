from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from citevault.config import CiteVaultConfig
from citevault.models import FileEntry, PaperRecord, today_iso
from citevault.services.http_client import PoliteHttpClient
from citevault.services.pdf_validator import ValidationReport, validate_pdf_bytes
from citevault.storage.blob_store import BlobStore

logger = logging.getLogger(__name__)
OA_REQUEST_ERRORS = (httpx.HTTPError, ValueError, KeyError, OSError)


@dataclass
class OaCandidate:
    source: str
    doi_used: str
    pdf_url: str | None = None
    landing_url: str | None = None
    text_url: str | None = None
    license: str | None = None


@dataclass
class OaResolutionOutcome:
    status: str
    source: str | None = None
    oa_url: str | None = None
    license: str | None = None
    file_entry: FileEntry | None = None
    validation_report: ValidationReport | None = None
    notes: str | None = None


async def _query_unpaywall(
    doi: str, client: PoliteHttpClient, email: str | None
) -> list[OaCandidate]:
    if not email:
        return []
    resp = await client.get(
        f"https://api.unpaywall.org/v2/{doi}",
        params={"email": email},
    )
    if resp.status_code != 200:
        return []
    data: dict[str, Any] = resp.json()
    if not data.get("is_oa"):
        return []
    out: list[OaCandidate] = []
    locs = []
    if data.get("best_oa_location"):
        locs.append(data["best_oa_location"])
    for loc in data.get("oa_locations") or []:
        if loc not in locs:
            locs.append(loc)
    for loc in locs:
        pdf_url = loc.get("url_for_pdf")
        landing = loc.get("url_for_landing_page") or loc.get("url")
        if pdf_url or landing:
            out.append(
                OaCandidate(
                    source="unpaywall",
                    doi_used=doi,
                    pdf_url=pdf_url,
                    landing_url=landing,
                    license=loc.get("license"),
                )
            )
    return out


async def _query_europe_pmc(doi: str, client: PoliteHttpClient) -> list[OaCandidate]:
    resp = await client.get(
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        params={"query": f'DOI:"{doi}"', "format": "json", "resultType": "core"},
    )
    if resp.status_code != 200:
        return []
    results = (resp.json().get("resultList") or {}).get("result") or []
    out: list[OaCandidate] = []
    for item in results:
        pmcid = item.get("pmcid")
        is_oa = str(item.get("isOpenAccess", "")).upper() == "Y"
        for ft in (item.get("fullTextUrlList") or {}).get("fullTextUrl") or []:
            style = str(ft.get("documentStyle", "")).lower()
            avail = str(ft.get("availabilityCode", "")).upper()
            url = ft.get("url")
            if not url or avail not in ("OA", "F"):
                continue
            if style == "pdf":
                out.append(OaCandidate(source="europepmc", doi_used=doi, pdf_url=url))
            elif style in ("html", "doi"):
                out.append(OaCandidate(source="europepmc", doi_used=doi, landing_url=url))
        if pmcid and is_oa:
            out.append(
                OaCandidate(
                    source="pmc",
                    doi_used=doi,
                    pdf_url=f"https://europepmc.org/articles/{pmcid}?pdf=render",
                    text_url=f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML",
                    landing_url=f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
                )
            )
    return out


async def _query_openalex(doi: str, client: PoliteHttpClient) -> list[OaCandidate]:
    resp = await client.get(f"https://api.openalex.org/works/https://doi.org/{doi}")
    if resp.status_code != 200:
        return []
    data = resp.json()
    oa = data.get("open_access") or {}
    best = data.get("best_oa_location") or {}
    pdf_url = best.get("pdf_url")
    landing = best.get("landing_page_url") or oa.get("oa_url")
    if not (pdf_url or landing):
        return []
    return [
        OaCandidate(
            source="openalex",
            doi_used=doi,
            pdf_url=pdf_url,
            landing_url=landing,
            license=best.get("license"),
        )
    ]


async def _query_semantic_scholar(
    doi: str, client: PoliteHttpClient, api_key: str | None
) -> list[OaCandidate]:
    headers = {"x-api-key": api_key} if api_key else None
    resp = await client.get(
        f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}",
        params={"fields": "isOpenAccess,openAccessPdf"},
        headers=headers,
    )
    if resp.status_code != 200:
        return []
    data = resp.json()
    oa_pdf = data.get("openAccessPdf") or {}
    url = oa_pdf.get("url")
    if not url:
        return []
    return [OaCandidate(source="semantic_scholar", doi_used=doi, pdf_url=url)]


async def _query_crossref_oa(doi: str, client: PoliteHttpClient) -> list[OaCandidate]:
    resp = await client.get(f"https://api.crossref.org/works/{doi}")
    if resp.status_code != 200:
        return []
    msg = resp.json().get("message") or {}
    licenses = msg.get("license") or []
    lic_url = licenses[0].get("URL") if licenses else None
    out: list[OaCandidate] = []
    for link in msg.get("link") or []:
        ctype = str(link.get("content-type", "")).lower()
        url = link.get("URL")
        if url and "pdf" in ctype:
            out.append(
                OaCandidate(
                    source="crossref",
                    doi_used=doi,
                    pdf_url=url,
                    license=lic_url,
                )
            )
    return out


async def discover_oa_candidates(
    record: PaperRecord,
    client: PoliteHttpClient,
    cfg: CiteVaultConfig,
) -> list[OaCandidate]:
    """Run the legitimate OA resolver chain across primary and version DOIs."""
    candidates: list[OaCandidate] = []
    dois = record.all_dois()

    # Direct arXiv PDF if arxiv_id is known
    if record.arxiv_id:
        candidates.append(
            OaCandidate(
                source="arxiv",
                doi_used=record.doi or f"arXiv:{record.arxiv_id}",
                pdf_url=f"https://arxiv.org/pdf/{record.arxiv_id}.pdf",
                landing_url=f"https://arxiv.org/abs/{record.arxiv_id}",
            )
        )

    for doi in dois:
        for name, fn in (
            ("unpaywall", lambda d=doi: _query_unpaywall(d, client, cfg.contact_email)),
            ("europepmc", lambda d=doi: _query_europe_pmc(d, client)),
            ("openalex", lambda d=doi: _query_openalex(d, client)),
            ("semantic_scholar", lambda d=doi: _query_semantic_scholar(d, client, cfg.semantic_scholar_api_key)),
            ("crossref", lambda d=doi: _query_crossref_oa(d, client)),
        ):
            try:
                found = await fn()
                candidates.extend(found)
            except OA_REQUEST_ERRORS as exc:
                logger.warning("OA resolver '%s' failed for DOI %s: %s", name, doi, exc)
                continue

    return candidates


async def resolve_and_fetch_oa(
    record: PaperRecord,
    client: PoliteHttpClient,
    cfg: CiteVaultConfig,
    blob_store: BlobStore,
    *,
    download: bool = True,
    allow_single_page: bool = False,
) -> OaResolutionOutcome:
    """Resolve OA copies lazily (short-circuiting on first validated PDF), store by SHA-256, and update record.access."""
    now = today_iso()
    best_free_link: OaCandidate | None = None
    rejection_notes: list[str] = []

    async def _try_candidates(cands: list[OaCandidate]) -> OaResolutionOutcome | None:
        nonlocal best_free_link
        for cand in cands:
            if not download:
                if best_free_link is None:
                    best_free_link = cand
                continue

            if cand.pdf_url:
                try:
                    r = await client.get(cand.pdf_url, use_cache=False)
                except OA_REQUEST_ERRORS as exc:
                    logger.warning("OA PDF download failed (%s): %s", cand.pdf_url, exc)
                    rejection_notes.append(f"{cand.source}: download error ({exc})")
                    if best_free_link is None:
                        best_free_link = cand
                    continue

                if r.status_code == 200 and r.content.lstrip().startswith(b"%PDF"):
                    report = validate_pdf_bytes(
                        r.content,
                        record.title,
                        cfg.pdf_validation,
                        allow_single_page=allow_single_page,
                    )
                    if report.valid:
                        digest, _path, _new = blob_store.put_bytes(r.content, ext=".pdf")
                        entry = FileEntry(
                            sha256=digest,
                            original_name=f"{record.cite_key}.pdf",
                            mime_type="application/pdf",
                            size_bytes=len(r.content),
                            pages=report.pages,
                            word_count=report.word_count,
                            title_match_score=report.title_match_score,
                            validated=True,
                            added_at=now,
                        )
                        if not any(f.sha256 == digest for f in record.files):
                            record.files.append(entry)
                        record.access.status = "retrieved-pdf"
                        record.access.checked_at = now
                        record.access.source = cand.source
                        record.access.oa_url = cand.pdf_url
                        record.access.license = cand.license
                        record.access.notes = (
                            f"Retrieved via {cand.source} (DOI {cand.doi_used}); "
                            f"validated {report.pages}p, {report.word_count}w, title_match={report.title_match_score:.2f}"
                        )
                        return OaResolutionOutcome(
                            status="retrieved-pdf",
                            source=cand.source,
                            oa_url=cand.pdf_url,
                            license=cand.license,
                            file_entry=entry,
                            validation_report=report,
                            notes=record.access.notes,
                        )
                    else:
                        rejection_notes.append(
                            f"{cand.source} ({cand.pdf_url}) rejected: {'; '.join(report.reasons)}"
                        )
                else:
                    rejection_notes.append(
                        f"{cand.source} ({cand.pdf_url}) returned HTTP {r.status_code} or non-PDF"
                    )
                if best_free_link is None:
                    best_free_link = cand

            elif cand.text_url:
                try:
                    r = await client.get(cand.text_url, use_cache=False)
                    if r.status_code == 200 and len(r.text.split()) >= cfg.pdf_validation.min_words:
                        digest, _path, _new = blob_store.put_bytes(r.content, ext=".xml")
                        entry = FileEntry(
                            sha256=digest,
                            original_name=f"{record.cite_key}.xml",
                            mime_type="application/xml",
                            size_bytes=len(r.content),
                            word_count=len(r.text.split()),
                            validated=True,
                            added_at=now,
                        )
                        if not any(f.sha256 == digest for f in record.files):
                            record.files.append(entry)
                        record.access.status = "retrieved-text"
                        record.access.checked_at = now
                        record.access.source = cand.source
                        record.access.oa_url = cand.text_url
                        record.access.notes = f"Retrieved full-text XML via {cand.source}"
                        return OaResolutionOutcome(
                            status="retrieved-text",
                            source=cand.source,
                            oa_url=cand.text_url,
                            file_entry=entry,
                            notes=record.access.notes,
                        )
                except OA_REQUEST_ERRORS as exc:
                    logger.warning("OA text download failed (%s): %s", cand.text_url, exc)
                    rejection_notes.append(f"{cand.source}: text download error ({exc})")
                if best_free_link is None:
                    best_free_link = cand
            elif cand.landing_url and best_free_link is None:
                best_free_link = cand
        return None

    # 1. Direct arXiv PDF if known
    if record.arxiv_id:
        hit = await _try_candidates(
            [
                OaCandidate(
                    source="arxiv",
                    doi_used=record.doi or f"arXiv:{record.arxiv_id}",
                    pdf_url=f"https://arxiv.org/pdf/{record.arxiv_id}.pdf",
                    landing_url=f"https://arxiv.org/abs/{record.arxiv_id}",
                )
            ]
        )
        if hit is not None:
            return hit

    # 2. Query OA resolvers lazily in fastest/most-reliable order across primary & version DOIs
    for doi in record.all_dois():
        for name, fn in (
            ("unpaywall", lambda d=doi: _query_unpaywall(d, client, cfg.contact_email)),
            ("openalex", lambda d=doi: _query_openalex(d, client)),
            ("europepmc", lambda d=doi: _query_europe_pmc(d, client)),
            ("crossref", lambda d=doi: _query_crossref_oa(d, client)),
            ("semantic_scholar", lambda d=doi: _query_semantic_scholar(d, client, cfg.semantic_scholar_api_key)),
        ):
            try:
                found = await fn()
            except OA_REQUEST_ERRORS as exc:
                logger.warning("OA resolver '%s' failed for DOI %s: %s", name, doi, exc)
                rejection_notes.append(f"{name} lookup error ({exc})")
                continue
            if found:
                hit = await _try_candidates(found)
                if hit is not None:
                    return hit

    if best_free_link is None:
        record.access.status = "no-open-copy-found"
        record.access.checked_at = now
        base_note = "Checked Unpaywall, OpenAlex, Europe PMC, Crossref, Semantic Scholar, PMC."
        record.access.notes = (
            f"{base_note} Errors: {'; '.join(rejection_notes)}"
            if rejection_notes
            else base_note
        )
        return OaResolutionOutcome(status="no-open-copy-found", notes=record.access.notes)

    chosen_url = best_free_link.pdf_url or best_free_link.landing_url or best_free_link.text_url
    record.access.status = "free-not-downloaded"
    record.access.checked_at = now
    record.access.source = best_free_link.source
    record.access.oa_url = chosen_url
    record.access.license = best_free_link.license
    record.access.notes = (
        "; ".join(rejection_notes)
        if rejection_notes
        else f"Open copy available at {chosen_url} (not downloaded)"
    )
    return OaResolutionOutcome(
        status="free-not-downloaded",
        source=best_free_link.source,
        oa_url=chosen_url,
        license=best_free_link.license,
        notes=record.access.notes,
    )
