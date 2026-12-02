from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from citevault.models import PaperRecord, normalize_doi, today_iso
from citevault.services.http_client import PoliteHttpClient
from citevault.services.resolvers import (
    extract_crossref_relations,
    extract_crossref_retraction,
    fetch_crossref_raw,
)
from citevault.storage.yaml_store import YamlStore


@dataclass
class LintIssue:
    severity: Literal["error", "warning"]
    code: str
    cite_key: str
    message: str


@dataclass
class LintReport:
    checked_records: int
    issues: list[LintIssue] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "warning")

    @property
    def ok(self) -> bool:
        return self.error_count == 0


def _is_user_locked(record: PaperRecord, field_name: str) -> bool:
    prov = record.provenance.get(field_name)
    return prov is not None and prov.source == "user"


async def verify_record(record: PaperRecord, client: PoliteHttpClient) -> list[str]:
    """Verify a record's DOI against Crossref, updating version/preprint links, retractions,
    and filling missing bibliographic fields without ever overwriting `source: user` edits."""
    notes: list[str] = []
    doi = normalize_doi(record.doi)
    if not doi:
        notes.append("No DOI present; skipped Crossref verification.")
        return notes

    msg = await fetch_crossref_raw(doi, client)
    if msg is None:
        record.quality.doi_verified = False
        notes.append(f"DOI '{doi}' failed to resolve on Crossref.")
        return notes

    record.quality.doi_verified = True
    record.quality.doi_verified_at = today_iso()

    # Backfill missing bibliographic fields from Crossref, strictly respecting `source: user` locks
    cr_map = {
        "journal": (msg.get("container-title") or [None])[0],
        "volume": msg.get("volume"),
        "issue": msg.get("issue"),
        "pages": msg.get("page"),
        "publisher": msg.get("publisher"),
    }
    filled: list[str] = []
    for fname, val in cr_map.items():
        if val and not getattr(record, fname) and not _is_user_locked(record, fname):
            setattr(record, fname, str(val))
            filled.append(fname)
    if filled:
        record.set_provenance(filled, "crossref")

    version_dois, preprint_doi, published_doi = extract_crossref_relations(msg)
    for vd in version_dois:
        if vd != doi and vd not in record.version_dois:
            record.version_dois.append(vd)
    if preprint_doi and not record.preprint_doi:
        record.preprint_doi = preprint_doi
    if published_doi and not record.published_doi:
        record.published_doi = published_doi

    status, notice_doi = extract_crossref_retraction(msg)
    record.quality.retraction_status = status
    record.quality.retraction_notice_doi = notice_doi

    if status != "none":
        notes.append(f"Quality alert: {status} (notice DOI: {notice_doi or 'unknown'})")
    else:
        suffix = f" (filled: {', '.join(filled)})" if filled else ""
        notes.append(f"DOI '{doi}' verified OK{suffix}.")
    return notes


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (title or "").lower())


async def lint_library(
    store: YamlStore,
    client: PoliteHttpClient | None = None,
    *,
    check_online: bool = True,
    strict: bool = False,
) -> LintReport:
    records = store.load_all()
    report = LintReport(checked_records=len(records))

    seen_dois: dict[str, str] = {}
    seen_pmids: dict[str, str] = {}
    seen_arxiv: dict[str, str] = {}
    seen_titles: dict[str, str] = {}

    for rec in records:
        # 1. Duplicate checks
        for d in rec.all_dois():
            if d in seen_dois and seen_dois[d] != rec.cite_key:
                report.issues.append(
                    LintIssue(
                        severity="error",
                        code="DUPLICATE_DOI",
                        cite_key=rec.cite_key,
                        message=f"DOI '{d}' duplicates '{seen_dois[d]}'",
                    )
                )
            else:
                seen_dois[d] = rec.cite_key

        if rec.pmid:
            if rec.pmid in seen_pmids and seen_pmids[rec.pmid] != rec.cite_key:
                report.issues.append(
                    LintIssue(
                        severity="error",
                        code="DUPLICATE_PMID",
                        cite_key=rec.cite_key,
                        message=f"PMID '{rec.pmid}' duplicates '{seen_pmids[rec.pmid]}'",
                    )
                )
            else:
                seen_pmids[rec.pmid] = rec.cite_key

        if rec.arxiv_id:
            base_ax = re.sub(r"v\d+$", "", rec.arxiv_id, flags=re.IGNORECASE)
            if base_ax in seen_arxiv and seen_arxiv[base_ax] != rec.cite_key:
                report.issues.append(
                    LintIssue(
                        severity="error",
                        code="DUPLICATE_ARXIV",
                        cite_key=rec.cite_key,
                        message=f"arXiv '{rec.arxiv_id}' duplicates '{seen_arxiv[base_ax]}'",
                    )
                )
            else:
                seen_arxiv[base_ax] = rec.cite_key

        nt = _norm_title(rec.title)
        if nt and nt in seen_titles and seen_titles[nt] != rec.cite_key:
            report.issues.append(
                LintIssue(
                    severity="warning",
                    code="DUPLICATE_TITLE",
                    cite_key=rec.cite_key,
                    message=f"Title matches '{seen_titles[nt]}'",
                )
            )
        elif nt:
            seen_titles[nt] = rec.cite_key

        # 2. Online DOI resolution & retraction check
        if check_online and client is not None and rec.doi:
            msg = await fetch_crossref_raw(rec.doi, client)
            if msg is None:
                report.issues.append(
                    LintIssue(
                        severity="error",
                        code="UNRESOLVED_DOI",
                        cite_key=rec.cite_key,
                        message=f"DOI '{rec.doi}' does not resolve on Crossref",
                    )
                )
            else:
                status, notice = extract_crossref_retraction(msg)
                if status == "retracted":
                    report.issues.append(
                        LintIssue(
                            severity="error",
                            code="RETRACTED_PAPER",
                            cite_key=rec.cite_key,
                            message=f"Paper is RETRACTED (notice DOI: {notice or 'unknown'})",
                        )
                    )
                elif status in ("corrected", "expression-of-concern"):
                    report.issues.append(
                        LintIssue(
                            severity="warning",
                            code="PAPER_UPDATE",
                            cite_key=rec.cite_key,
                            message=f"Paper has Crossref status '{status}' (notice: {notice or 'unknown'})",
                        )
                    )
        elif rec.quality.retraction_status == "retracted":
            report.issues.append(
                LintIssue(
                    severity="error",
                    code="RETRACTED_PAPER",
                    cite_key=rec.cite_key,
                    message=f"Paper is marked RETRACTED (notice DOI: {rec.quality.retraction_notice_doi or 'unknown'})",
                )
            )

        # 3. Unverified LLM / contribution fields
        for fname, ventry in rec.verification.items():
            if not ventry.checked_against_abstract:
                report.issues.append(
                    LintIssue(
                        severity="error" if strict else "warning",
                        code="UNVERIFIED_FIELD",
                        cite_key=rec.cite_key,
                        message=f"Field '{fname}' (source={ventry.source}) is not checked against the abstract",
                    )
                )

        # 4. Citation-hygiene checks (common Crossref / Mendeley / Zotero mistakes)
        alpha_chars = [c for c in rec.title if c.isalpha()]
        if len(alpha_chars) >= 12 and all(c.isupper() for c in alpha_chars):
            report.issues.append(
                LintIssue(
                    severity="warning",
                    code="ALL_CAPS_TITLE",
                    cite_key=rec.cite_key,
                    message="Title is ALL CAPS; convert to sentence case before citing",
                )
            )

        if not rec.authors:
            report.issues.append(
                LintIssue(
                    severity="warning",
                    code="MISSING_AUTHORS",
                    cite_key=rec.cite_key,
                    message="Paper has no authors listed",
                )
            )

        if rec.item_type == "article-journal":
            missing: list[str] = []
            if not rec.year:
                missing.append("year")
            if not rec.journal:
                missing.append("journal")
            if not rec.volume and not rec.pages:
                missing.append("volume/pages")
            if missing:
                report.issues.append(
                    LintIssue(
                        severity="warning",
                        code="MISSING_BIBLIO_FIELDS",
                        cite_key=rec.cite_key,
                        message=f"Journal article is missing: {', '.join(missing)}",
                    )
                )

    return report
