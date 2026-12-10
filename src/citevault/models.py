"""Pydantic v2 data models for CiteVault YAML records, provenance, verification, and typed custom fields."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

ItemType = Literal[
    "article-journal",
    "paper-conference",
    "book",
    "chapter",
    "thesis",
    "report",
    "webpage",
    "preprint",
    "misc",
]

FieldSource = Literal[
    "crossref",
    "openalex",
    "pubmed",
    "arxiv",
    "bibtex",
    "ris",
    "pdf",
    "unpaywall",
    "europepmc",
    "semantic_scholar",
    "user",
    "llm",
]

PaperLabel = Literal[
    "Foundational",
    "Method",
    "Benchmark",
    "Review",
    "Tool",
    "Pipeline",
]

ReadingStatus = Literal["unread", "skimmed", "reading", "read"]

RetractionStatus = Literal[
    "none",
    "retracted",
    "corrected",
    "expression-of-concern",
]

AccessStatus = Literal[
    "unchecked",
    "retrieved-pdf",
    "retrieved-text",
    "free-not-downloaded",
    "no-open-copy-found",
]

STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "for", "to", "with", "and", "or",
    "by", "from", "at", "as", "into", "via", "using", "toward", "towards",
}


def today_iso() -> str:
    return date.today().isoformat()


def normalize_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    s = doi.strip()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    s = s.rstrip(".,;:)\\]}>\"'")
    return s.strip().lower() or None


def normalize_pmid(pmid: str | None) -> str | None:
    if not pmid:
        return None
    s = re.sub(r"^https?://pubmed\.ncbi\.nlm\.nih\.gov/", "", pmid.strip(), flags=re.IGNORECASE)
    s = re.sub(r"^pmid:\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\D+", "", s)
    return s or None


def normalize_arxiv_id(arxiv_id: str | None) -> str | None:
    if not arxiv_id:
        return None
    s = arxiv_id.strip()
    s = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^arxiv:\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\.pdf$", "", s, flags=re.IGNORECASE)
    return s.strip() or None


def slug_ascii(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", norm.lower())


def generate_cite_key(
    authors: list[Author],
    year: int | None,
    title: str,
    existing_keys: set[str] | None = None,
    preferred: str | None = None,
) -> str:
    existing = existing_keys or set()
    if preferred:
        base = re.sub(r"[^a-zA-Z0-9_:-]+", "", preferred.strip())
    else:
        base = ""

    if not base:
        surname = "anon"
        if authors:
            first = authors[0]
            raw = first.family or first.literal or first.given or "anon"
            cleaned = slug_ascii(raw.split()[-1] if " " in raw and not first.family else raw)
            if cleaned:
                surname = cleaned

        year_part = str(year) if year else "nd"
        word_part = ""
        for token in re.findall(r"[A-Za-z0-9]+", title or ""):
            low = slug_ascii(token)
            if low and low not in STOPWORDS and len(low) >= 2:
                word_part = low
                break
        base = f"{surname}{year_part}{word_part or 'ref'}"

    candidate = base
    idx = 0
    while candidate in existing:
        candidate = f"{base}{_alpha_suffix(idx)}"
        idx += 1
    return candidate


def _alpha_suffix(n: int) -> str:
    chars = []
    n += 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("a") + rem))
    return "".join(reversed(chars))


class Author(BaseModel):
    family: str = ""
    given: str = ""
    literal: str | None = None

    def display_name(self) -> str:
        if self.literal:
            return self.literal.strip()
        if self.family and self.given:
            return f"{self.family}, {self.given}"
        return (self.family or self.given).strip()

    def surname_ascii(self) -> str:
        raw = self.family or self.literal or self.given or "Anon"
        norm = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii")
        cleaned = re.sub(r"[^A-Za-z0-9]+", "", norm)
        return cleaned or "Anon"


class ProvenanceEntry(BaseModel):
    source: FieldSource
    date: str = Field(default_factory=today_iso)


class VerificationEntry(BaseModel):
    source: FieldSource = "llm"
    date: str = Field(default_factory=today_iso)
    checked_against_abstract: bool = False
    notes: str | None = None


class CustomFields(BaseModel):
    areas: list[str] = Field(default_factory=list)
    pipeline_step: str | None = None
    label: PaperLabel | None = None
    species: list[str] = Field(default_factory=list)
    data_type: list[str] = Field(default_factory=list)
    language_or_workflow: str | None = None
    plant_support: str | None = None
    containers: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    must_read: bool = False
    reading_status: ReadingStatus = "unread"
    review_section: str | None = None
    contribution: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class QualityStatus(BaseModel):
    doi_verified: bool = False
    doi_verified_at: str | None = None
    retraction_status: RetractionStatus = "none"
    retraction_notice_doi: str | None = None


class AccessInfo(BaseModel):
    status: AccessStatus = "unchecked"
    checked_at: str | None = None
    source: str | None = None
    oa_url: str | None = None
    license: str | None = None
    notes: str | None = None


class FileEntry(BaseModel):
    sha256: str
    original_name: str
    mime_type: str = "application/pdf"
    size_bytes: int
    pages: int | None = None
    word_count: int | None = None
    title_match_score: float | None = None
    validated: bool = False
    added_at: str = Field(default_factory=today_iso)


class PaperRecord(BaseModel):
    schema_version: Literal[1] = 1
    cite_key: str
    item_type: ItemType = "article-journal"
    title: str
    authors: list[Author] = Field(default_factory=list)
    year: int | None = None
    date: str | None = None
    journal: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    publisher: str | None = None

    # Identifiers & version/preprint links
    doi: str | None = None
    version_dois: list[str] = Field(default_factory=list)
    preprint_doi: str | None = None
    published_doi: str | None = None
    pmid: str | None = None
    arxiv_id: str | None = None
    url: str | None = None
    abstract: str | None = None

    # Organization
    tags: list[str] = Field(default_factory=list)
    custom: CustomFields = Field(default_factory=CustomFields)

    # Provenance, Verification, Quality, Access & Files
    verification: dict[str, VerificationEntry] = Field(default_factory=dict)
    provenance: dict[str, ProvenanceEntry] = Field(
        default_factory=dict, alias="_provenance"
    )
    quality: QualityStatus = Field(default_factory=QualityStatus)
    access: AccessInfo = Field(default_factory=AccessInfo)
    files: list[FileEntry] = Field(default_factory=list)

    model_config = {"populate_by_name": True}

    def set_provenance(self, fields: list[str], source: FieldSource, when: str | None = None) -> None:
        dt = when or today_iso()
        for f in fields:
            self.provenance[f] = ProvenanceEntry(source=source, date=dt)

    def all_dois(self) -> list[str]:
        seen: list[str] = []
        for candidate in [self.doi, self.published_doi, *self.version_dois, self.preprint_doi]:
            norm = normalize_doi(candidate)
            if norm and norm not in seen:
                seen.append(norm)
        return seen

    def to_yaml_dict(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, mode="json", exclude_none=False)
