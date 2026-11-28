from __future__ import annotations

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

ReadStatus = Literal["unread", "reading", "read"]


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


class ReferenceBase(BaseModel):
    cite_key: str | None = None
    item_type: ItemType = "article-journal"
    title: str
    authors: list[Author] = Field(default_factory=list)
    year: int | None = None
    date_str: str | None = None
    journal: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    publisher: str | None = None
    doi: str | None = None
    pmid: str | None = None
    arxiv_id: str | None = None
    url: str | None = None
    abstract: str | None = None
    notes: str = ""
    extra: dict[str, Any] = Field(default_factory=dict)
    is_favorite: bool = False
    read_status: ReadStatus = "unread"


class ReferenceCreate(ReferenceBase):
    collection_ids: list[str] = Field(default_factory=list)
    tag_ids: list[str] = Field(default_factory=list)
    tag_names: list[str] = Field(default_factory=list)


class ReferenceUpdate(BaseModel):
    cite_key: str | None = None
    item_type: ItemType | None = None
    title: str | None = None
    authors: list[Author] | None = None
    year: int | None = None
    date_str: str | None = None
    journal: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    publisher: str | None = None
    doi: str | None = None
    pmid: str | None = None
    arxiv_id: str | None = None
    url: str | None = None
    abstract: str | None = None
    notes: str | None = None
    extra: dict[str, Any] | None = None
    is_favorite: bool | None = None
    read_status: ReadStatus | None = None
    collection_ids: list[str] | None = None
    tag_ids: list[str] | None = None
    tag_names: list[str] | None = None


class TagOut(BaseModel):
    id: str
    name: str
    color: str | None = None
    count: int = 0


class CollectionOut(BaseModel):
    id: str
    name: str
    parent_id: str | None = None
    color: str | None = None
    created_at: str
    count: int = 0


class AttachmentOut(BaseModel):
    id: str
    ref_id: str
    filename: str
    mime_type: str = "application/pdf"
    size_bytes: int
    created_at: str


class ReferenceOut(ReferenceBase):
    id: str
    cite_key: str
    created_at: str
    updated_at: str
    collection_ids: list[str] = Field(default_factory=list)
    tags: list[TagOut] = Field(default_factory=list)
    attachments: list[AttachmentOut] = Field(default_factory=list)
    csl_json: dict[str, Any] = Field(default_factory=dict)


class ReferenceListResponse(BaseModel):
    items: list[ReferenceOut]
    total: int
    stats: dict[str, int]


class BatchActionRequest(BaseModel):
    ids: list[str]
    action: Literal[
        "add_collection",
        "remove_collection",
        "add_tag",
        "remove_tag",
        "set_read_status",
        "set_favorite",
        "delete",
    ]
    collection_id: str | None = None
    tag_id: str | None = None
    tag_name: str | None = None
    read_status: ReadStatus | None = None
    is_favorite: bool | None = None


class CollectionCreate(BaseModel):
    name: str
    parent_id: str | None = None
    color: str | None = None


class CollectionUpdate(BaseModel):
    name: str | None = None
    parent_id: str | None = None
    color: str | None = None


class TagCreate(BaseModel):
    name: str
    color: str | None = None


class TagUpdate(BaseModel):
    name: str | None = None
    color: str | None = None


class ImportResolveRequest(BaseModel):
    identifiers: list[str]


class ImportTextRequest(BaseModel):
    text: str
    format: Literal["auto", "bibtex", "ris"] = "auto"


class ImportPreviewItem(BaseModel):
    source: str
    reference: ReferenceCreate | None = None
    duplicate_of: str | None = None
    duplicate_title: str | None = None
    error: str | None = None


class ImportResolveResponse(BaseModel):
    items: list[ImportPreviewItem]


class ImportCommitRequest(BaseModel):
    references: list[ReferenceCreate]
    collection_id: str | None = None
    tag_names: list[str] = Field(default_factory=list)
    skip_duplicates: bool = True


class ImportCommitResponse(BaseModel):
    imported: list[ReferenceOut]
    skipped_count: int


class ExportRequest(BaseModel):
    ids: list[str] | None = None
    collection_id: str | None = None
    tag_id: str | None = None
    format: Literal["bibtex", "ris", "csl-json"] = "bibtex"
