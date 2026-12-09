from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from citevault.config import CiteVaultConfig, load_config
from citevault.models import (
    Author,
    CustomFields,
    FileEntry,
    ItemType,
    PaperRecord,
    ReadingStatus,
    VerificationEntry,
    generate_cite_key,
    normalize_arxiv_id,
    normalize_doi,
    normalize_pmid,
    today_iso,
)
from citevault.services.exporters import (
    COMPARE_COLUMNS,
    build_comparison_rows,
    export_bibtex,
    export_comparison_csv,
    export_comparison_markdown,
    export_csl_json,
    export_ris,
    record_to_csl,
)
from citevault.services.http_client import PoliteHttpClient
from citevault.services.importers import (
    extract_pdf_stub_metadata,
    parse_bibtex_records,
    parse_ris_records,
)
from citevault.services.lint import lint_library, verify_record
from citevault.services.oa_resolver import resolve_and_fetch_oa
from citevault.services.pdf_validator import validate_pdf_bytes
from citevault.services.resolvers import resolve_identifier
from citevault.storage.blob_store import BlobStore
from citevault.storage.index import SearchIndex
from citevault.storage.yaml_store import YamlStore, init_library

REPO_ROOT = Path(__file__).resolve().parents[3]


def _resolve_frontend_dist() -> Path:
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "frontend_dist")
    candidates.append(Path(__file__).resolve().parent / "static")
    candidates.append(REPO_ROOT / "frontend" / "dist")
    for c in candidates:
        if (c / "index.html").is_file():
            return c
    return candidates[-1]


FRONTEND_DIST_DIR = _resolve_frontend_dist()


def _get_ctx() -> tuple[CiteVaultConfig, YamlStore, BlobStore, SearchIndex]:
    env_lib = os.environ.get("CITEVAULT_LIB")
    if env_lib:
        lib_path = Path(env_lib).expanduser().resolve()
    elif getattr(sys, "frozen", False):
        # Standalone Windows/desktop executable: store user library in ~/Documents/CiteVault
        lib_path = Path.home() / "Documents" / "CiteVault"
    else:
        cfg_probe = load_config()
        if (cfg_probe.library_path / "citevault.toml").is_file():
            lib_path = cfg_probe.library_path
        else:
            lib_path = REPO_ROOT / "library"
    if not (lib_path / "records").is_dir():
        init_library(lib_path)
    cfg = load_config(lib_path)
    return cfg, YamlStore(cfg), BlobStore(cfg), SearchIndex(cfg)


def _serialize_record(rec: PaperRecord, store: YamlStore) -> dict[str, Any]:
    data = rec.to_yaml_dict()
    data["notes"] = store.read_note(rec.cite_key)
    data["csl_json"] = record_to_csl(rec)
    return data


def _find_duplicate(store: YamlStore, rec: PaperRecord) -> PaperRecord | None:
    target_dois = set(rec.all_dois())
    for existing in store.load_all():
        if target_dois and (target_dois & set(existing.all_dois())):
            return existing
        if rec.pmid and existing.pmid and rec.pmid == existing.pmid:
            return existing
        if rec.arxiv_id and existing.arxiv_id:
            a1 = re.sub(r"v\d+$", "", rec.arxiv_id, flags=re.IGNORECASE)
            a2 = re.sub(r"v\d+$", "", existing.arxiv_id, flags=re.IGNORECASE)
            if a1 == a2:
                return existing
    return None


class ReferenceCreateIn(BaseModel):
    cite_key: str | None = None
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
    doi: str | None = None
    pmid: str | None = None
    arxiv_id: str | None = None
    url: str | None = None
    abstract: str | None = None
    tags: list[str] = Field(default_factory=list)
    custom: CustomFields = Field(default_factory=CustomFields)
    notes: str = ""


class ReferencePatchIn(BaseModel):
    item_type: ItemType | None = None
    title: str | None = None
    authors: list[Author] | None = None
    year: int | None = None
    date: str | None = None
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
    tags: list[str] | None = None
    custom: CustomFields | None = None
    verification: dict[str, VerificationEntry] | None = None
    notes: str | None = None


class BatchActionIn(BaseModel):
    cite_keys: list[str]
    action: Literal[
        "add_tag",
        "add_area",
        "set_reading_status",
        "set_must_read",
        "delete",
    ]
    tag: str | None = None
    area: str | None = None
    reading_status: ReadingStatus | None = None
    must_read: bool | None = None


class ImportResolveIn(BaseModel):
    identifiers: list[str]


class ImportTextIn(BaseModel):
    text: str
    format: Literal["auto", "bibtex", "ris"] = "auto"


class ImportCommitIn(BaseModel):
    records: list[dict[str, Any]]
    tags: list[str] = Field(default_factory=list)
    areas: list[str] = Field(default_factory=list)
    skip_duplicates: bool = True
    fetch_oa_pdf: bool = True


class ExportIn(BaseModel):
    cite_keys: list[str] | None = None
    tag: str | None = None
    area: str | None = None
    label: str | None = None
    format: Literal["bibtex", "ris", "csl-json", "compare-md", "compare-csv"] = "bibtex"


app = FastAPI(title="CiteVault Unified API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    cfg, store, _blobs, _index = _get_ctx()
    return {
        "status": "ok",
        "library": str(cfg.library_path),
        "records": len(store.list_keys()),
    }


@app.get("/api/references")
def list_references(
    q: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    area: str | None = Query(default=None),
    label: str | None = Query(default=None),
    reading_status: str | None = Query(default=None),
    access_status: str | None = Query(default=None),
    must_read: bool | None = Query(default=None),
    unverified: bool = Query(default=False),
    sort: str = Query(default="year"),
    order: str = Query(default="desc"),
) -> dict[str, Any]:
    _cfg, store, _blobs, index = _get_ctx()
    matched = index.search(
        store,
        q=q,
        tag=tag,
        area=area,
        label=label,
        reading_status=reading_status,
        access_status=access_status,
        must_read=must_read,
        unverified_only=unverified,
    )

    reverse = order.lower() != "asc"
    if sort == "year":
        matched.sort(key=lambda r: (r.year or 0, r.cite_key), reverse=reverse)
    elif sort == "title":
        matched.sort(key=lambda r: r.title.lower(), reverse=reverse)
    elif sort == "cite_key":
        matched.sort(key=lambda r: r.cite_key.lower(), reverse=reverse)
    elif sort == "author":
        matched.sort(
            key=lambda r: (r.authors[0].family.lower() if r.authors else "zzz"),
            reverse=reverse,
        )

    all_recs = store.load_all()
    tag_counts: dict[str, int] = {}
    area_counts: dict[str, int] = {}
    label_counts: dict[str, int] = {}
    for r in all_recs:
        for t in r.tags:
            tag_counts[t] = tag_counts.get(t, 0) + 1
        for a in r.custom.areas:
            area_counts[a] = area_counts.get(a, 0) + 1
        if r.custom.label:
            label_counts[r.custom.label] = label_counts.get(r.custom.label, 0) + 1

    stats = {
        "all": len(all_recs),
        "must_read": sum(1 for r in all_recs if r.custom.must_read),
        "unread": sum(1 for r in all_recs if r.custom.reading_status == "unread"),
        "unverified": sum(
            1
            for r in all_recs
            if any(not v.checked_against_abstract for v in r.verification.values())
        ),
        "needs_pdf": sum(1 for r in all_recs if r.access.status != "retrieved-pdf"),
    }

    return {
        "items": [_serialize_record(r, store) for r in matched],
        "total": len(matched),
        "stats": stats,
        "facets": {
            "tags": [{"name": k, "count": v} for k, v in sorted(tag_counts.items(), key=lambda x: x[0].lower())],
            "areas": [{"name": k, "count": v} for k, v in sorted(area_counts.items(), key=lambda x: x[0].lower())],
            "labels": [{"name": k, "count": v} for k, v in sorted(label_counts.items())],
        },
    }


@app.post("/api/references", status_code=201)
def create_reference(data: ReferenceCreateIn) -> dict[str, Any]:
    _cfg, store, _blobs, index = _get_ctx()
    existing = set(store.list_keys())
    ckey = generate_cite_key(
        data.authors,
        data.year,
        data.title,
        existing_keys=existing,
        preferred=data.cite_key,
    )
    rec = PaperRecord(
        cite_key=ckey,
        item_type=data.item_type,
        title=data.title.strip(),
        authors=data.authors,
        year=data.year,
        date=data.date or (str(data.year) if data.year else None),
        journal=data.journal,
        volume=data.volume,
        issue=data.issue,
        pages=data.pages,
        publisher=data.publisher,
        doi=normalize_doi(data.doi),
        pmid=normalize_pmid(data.pmid),
        arxiv_id=normalize_arxiv_id(data.arxiv_id),
        url=data.url,
        abstract=data.abstract,
        tags=list(dict.fromkeys(t.strip() for t in data.tags if t.strip())),
        custom=data.custom,
    )
    rec.set_provenance(["title", "authors", "year", "journal", "doi"], "user")
    store.save(rec)
    if data.notes.strip():
        store.write_note(ckey, data.notes)
    index.upsert(rec, data.notes)
    return _serialize_record(rec, store)


@app.get("/api/references/{cite_key}")
def get_reference(cite_key: str) -> dict[str, Any]:
    _cfg, store, _blobs, _index = _get_ctx()
    rec = store.load(cite_key)
    if not rec:
        raise HTTPException(status_code=404, detail="Reference not found")
    return _serialize_record(rec, store)


@app.patch("/api/references/{cite_key}")
def patch_reference(cite_key: str, data: ReferencePatchIn) -> dict[str, Any]:
    _cfg, store, _blobs, index = _get_ctx()
    rec = store.load(cite_key)
    if not rec:
        raise HTTPException(status_code=404, detail="Reference not found")

    fields = data.model_fields_set
    edited_fields: list[str] = []
    for f in (
        "item_type",
        "title",
        "authors",
        "year",
        "date",
        "journal",
        "volume",
        "issue",
        "pages",
        "publisher",
        "url",
        "abstract",
    ):
        if f in fields:
            val = getattr(data, f)
            if f == "title" and isinstance(val, str):
                val = val.strip()
            setattr(rec, f, val)
            edited_fields.append(f)

    if "doi" in fields:
        rec.doi = normalize_doi(data.doi)
        edited_fields.append("doi")
    if "pmid" in fields:
        rec.pmid = normalize_pmid(data.pmid)
        edited_fields.append("pmid")
    if "arxiv_id" in fields:
        rec.arxiv_id = normalize_arxiv_id(data.arxiv_id)
        edited_fields.append("arxiv_id")
    if "tags" in fields and data.tags is not None:
        rec.tags = list(dict.fromkeys(t.strip() for t in data.tags if t.strip()))
    if "custom" in fields and data.custom is not None:
        rec.custom = data.custom
        edited_fields.append("custom")
    if "verification" in fields and data.verification is not None:
        rec.verification = data.verification

    if edited_fields:
        rec.set_provenance(edited_fields, "user")

    store.save(rec)
    note_text = store.read_note(cite_key)
    if "notes" in fields and data.notes is not None:
        note_text = data.notes
        store.write_note(cite_key, note_text)

    index.upsert(rec, note_text)
    return _serialize_record(rec, store)


@app.delete("/api/references/{cite_key}")
def delete_reference(cite_key: str) -> dict[str, bool]:
    _cfg, store, _blobs, index = _get_ctx()
    if not store.delete(cite_key):
        raise HTTPException(status_code=404, detail="Reference not found")
    note_p = store.note_path(cite_key)
    if note_p.is_file():
        note_p.unlink()
    index.rebuild(store)
    return {"deleted": True}


@app.post("/api/references/batch")
def batch_references(req: BatchActionIn) -> dict[str, int]:
    _cfg, store, _blobs, index = _get_ctx()
    affected = 0
    for ck in req.cite_keys:
        if req.action == "delete":
            if store.delete(ck):
                affected += 1
            continue
        rec = store.load(ck)
        if not rec:
            continue
        if req.action == "add_tag" and req.tag:
            t = req.tag.strip()
            if t and t not in rec.tags:
                rec.tags.append(t)
            affected += 1
        elif req.action == "add_area" and req.area:
            a = req.area.strip()
            if a and a not in rec.custom.areas:
                rec.custom.areas.append(a)
            affected += 1
        elif req.action == "set_reading_status" and req.reading_status:
            rec.custom.reading_status = req.reading_status
            affected += 1
        elif req.action == "set_must_read" and req.must_read is not None:
            rec.custom.must_read = req.must_read
            affected += 1
        store.save(rec)
        index.upsert(rec, store.read_note(ck))

    if req.action == "delete" and affected > 0:
        index.rebuild(store)
    return {"affected": affected}


@app.post("/api/references/{cite_key}/attachments", status_code=201)
async def upload_attachment(
    cite_key: str,
    file: UploadFile = File(...),
    skip_validation: bool = Form(default=False),
) -> dict[str, Any]:
    cfg, store, blobs, index = _get_ctx()
    rec = store.load(cite_key)
    if not rec:
        raise HTTPException(status_code=404, detail="Reference not found")

    data = await file.read()
    if not data or not data.lstrip().startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF")

    report = validate_pdf_bytes(data, rec.title, cfg.pdf_validation, allow_single_page=True)
    if not report.valid and not skip_validation:
        raise HTTPException(
            status_code=422,
            detail=f"PDF validation failed: {'; '.join(report.reasons)}",
        )

    digest, _path, _new = blobs.put_bytes(data, ext=".pdf")
    entry = FileEntry(
        sha256=digest,
        original_name=file.filename or f"{cite_key}.pdf",
        size_bytes=len(data),
        pages=report.pages or None,
        word_count=report.word_count or None,
        title_match_score=report.title_match_score,
        validated=report.valid,
        added_at=today_iso(),
    )
    if not any(f.sha256 == digest for f in rec.files):
        rec.files.append(entry)
    rec.access.status = "retrieved-pdf"
    rec.access.checked_at = today_iso()
    rec.access.source = "user"
    store.save(rec)
    index.upsert(rec, store.read_note(cite_key))
    return entry.model_dump(mode="json")


@app.get("/api/attachments/{sha256}/file")
def serve_attachment(
    sha256: str,
    download: bool = Query(default=False),
    filename: str = Query(default="document.pdf"),
) -> FileResponse:
    _cfg, _store, blobs, _index = _get_ctx()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", sha256):
        raise HTTPException(status_code=400, detail="Invalid SHA-256 digest")
    path = blobs.get_path(sha256, ext=".pdf")
    if not path:
        raise HTTPException(status_code=404, detail="PDF blob not found")
    disposition = "attachment" if download else "inline"
    encoded = quote(filename)
    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        headers={"Content-Disposition": f"{disposition}; filename*=UTF-8''{encoded}"},
    )


@app.delete("/api/references/{cite_key}/attachments/{sha256}")
def unlink_attachment(cite_key: str, sha256: str) -> dict[str, bool]:
    _cfg, store, _blobs, index = _get_ctx()
    rec = store.load(cite_key)
    if not rec:
        raise HTTPException(status_code=404, detail="Reference not found")
    before = len(rec.files)
    rec.files = [f for f in rec.files if f.sha256 != sha256]
    if len(rec.files) == before:
        raise HTTPException(status_code=404, detail="Attachment not linked to record")
    if not rec.files and rec.access.status == "retrieved-pdf":
        rec.access.status = "unchecked"
    store.save(rec)
    index.upsert(rec, store.read_note(cite_key))
    return {"deleted": True}


@app.post("/api/references/{cite_key}/verify")
async def verify_one(cite_key: str) -> dict[str, Any]:
    cfg, store, _blobs, index = _get_ctx()
    rec = store.load(cite_key)
    if not rec:
        raise HTTPException(status_code=404, detail="Reference not found")
    async with PoliteHttpClient(cfg) as client:
        notes = await verify_record(rec, client)
    store.save(rec)
    index.upsert(rec, store.read_note(cite_key))
    return {"notes": notes, "record": _serialize_record(rec, store)}


@app.post("/api/references/{cite_key}/oa")
async def resolve_oa_one(cite_key: str) -> dict[str, Any]:
    cfg, store, blobs, index = _get_ctx()
    rec = store.load(cite_key)
    if not rec:
        raise HTTPException(status_code=404, detail="Reference not found")
    async with PoliteHttpClient(cfg) as client:
        outcome = await resolve_and_fetch_oa(rec, client, cfg, blobs, download=True)
    store.save(rec)
    index.upsert(rec, store.read_note(cite_key))
    return {
        "status": outcome.status,
        "source": outcome.source,
        "oa_url": outcome.oa_url,
        "notes": outcome.notes,
        "record": _serialize_record(rec, store),
    }


@app.get("/api/compare")
def get_compare(
    area: str | None = Query(default=None),
    label: str | None = Query(default=None),
) -> dict[str, Any]:
    cfg, store, _blobs, index = _get_ctx()
    records = index.search(store, area=area, label=label)
    cols = cfg.compare_columns
    return {
        "columns": [{"key": c.key, "label": c.label} for c in cols],
        "rows": build_comparison_rows(records, columns=cols),
        "markdown": export_comparison_markdown(records, columns=cols),
    }


@app.get("/api/lint")
async def get_lint(offline: bool = Query(default=True), strict: bool = Query(default=False)) -> dict[str, Any]:
    cfg, store, _blobs, _index = _get_ctx()
    if offline:
        report = await lint_library(store, None, check_online=False, strict=strict)
    else:
        async with PoliteHttpClient(cfg) as client:
            report = await lint_library(store, client, check_online=True, strict=strict)
    return {
        "ok": report.ok,
        "checked_records": report.checked_records,
        "errors": report.error_count,
        "warnings": report.warning_count,
        "issues": [i.__dict__ for i in report.issues],
    }


@app.post("/api/import/resolve")
async def import_resolve(req: ImportResolveIn) -> dict[str, Any]:
    cfg, store, _blobs, _index = _get_ctx()
    existing_keys = set(store.list_keys())
    items: list[dict[str, Any]] = []
    async with PoliteHttpClient(cfg) as client:
        for raw in req.identifiers:
            cleaned = raw.strip()
            if not cleaned:
                continue
            try:
                rec = await resolve_identifier(cleaned, client, existing_keys=existing_keys)
                existing_keys.add(rec.cite_key)
                dup = _find_duplicate(store, rec)
                items.append(
                    {
                        "source": cleaned,
                        "record": rec.to_yaml_dict(),
                        "duplicate_of": dup.cite_key if dup else None,
                        "duplicate_title": dup.title if dup else None,
                    }
                )
            except Exception as exc:
                items.append({"source": cleaned, "error": str(exc)})
    return {"items": items}


@app.post("/api/import/parse-text")
def import_parse_text(req: ImportTextIn) -> dict[str, Any]:
    _cfg, store, _blobs, _index = _get_ctx()
    existing_keys = set(store.list_keys())
    stripped = req.text.strip()
    if not stripped:
        return {"items": []}
    try:
        if req.format == "ris" or (
            req.format == "auto" and re.search(r"^TY\s{1,2}-\s+", stripped, flags=re.MULTILINE)
        ):
            parsed = parse_ris_records(stripped, existing_keys=existing_keys)
        else:
            parsed = parse_bibtex_records(stripped, existing_keys=existing_keys)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    items = []
    for rec in parsed:
        dup = _find_duplicate(store, rec)
        items.append(
            {
                "source": rec.cite_key,
                "record": rec.to_yaml_dict(),
                "duplicate_of": dup.cite_key if dup else None,
                "duplicate_title": dup.title if dup else None,
            }
        )
    return {"items": items}


@app.post("/api/import/parse-file")
async def import_parse_file(file: UploadFile = File(...)) -> dict[str, Any]:
    raw_bytes = await file.read()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")
    fname = (file.filename or "").lower()
    fmt: Literal["auto", "bibtex", "ris"] = (
        "ris" if fname.endswith(".ris") else ("bibtex" if fname.endswith(".bib") else "auto")
    )
    return import_parse_text(ImportTextIn(text=text, format=fmt))


@app.post("/api/import/commit")
async def import_commit(req: ImportCommitIn) -> dict[str, Any]:
    cfg, store, blobs, index = _get_ctx()
    existing_keys = set(store.list_keys())
    imported: list[dict[str, Any]] = []
    skipped = 0
    pdfs_fetched = 0

    async with PoliteHttpClient(cfg) as client:
        for raw in req.records:
            rec = PaperRecord.model_validate(raw)
            if req.skip_duplicates and _find_duplicate(store, rec) is not None:
                skipped += 1
                continue
            if rec.cite_key in existing_keys:
                rec.cite_key = generate_cite_key(
                    rec.authors, rec.year, rec.title, existing_keys=existing_keys, preferred=rec.cite_key
                )
            existing_keys.add(rec.cite_key)
            if req.tags:
                rec.tags = list(dict.fromkeys([*rec.tags, *[t.strip() for t in req.tags if t.strip()]]))
            if req.areas:
                rec.custom.areas = list(
                    dict.fromkeys([*rec.custom.areas, *[a.strip() for a in req.areas if a.strip()]])
                )
            if req.fetch_oa_pdf and (rec.doi or rec.arxiv_id) and not rec.files:
                try:
                    outcome = await resolve_and_fetch_oa(rec, client, cfg, blobs, download=True)
                    if outcome.status == "retrieved-pdf":
                        pdfs_fetched += 1
                except Exception:
                    pass
            store.save(rec)
            index.upsert(rec, store.read_note(rec.cite_key))
            imported.append(_serialize_record(rec, store))

    return {"imported": imported, "skipped_count": skipped, "pdfs_fetched": pdfs_fetched}


@app.post("/api/import/pdf", status_code=201)
async def import_pdf(
    file: UploadFile = File(...),
    areas: str = Form(default=""),
    tags: str = Form(default=""),
    skip_validation: bool = Form(default=False),
) -> dict[str, Any]:
    cfg, store, blobs, index = _get_ctx()
    pdf_bytes = await file.read()
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF")

    filename = file.filename or "document.pdf"
    existing_keys = set(store.list_keys())
    stub, doi, arxiv_id = extract_pdf_stub_metadata(pdf_bytes, filename, existing_keys=existing_keys)

    rec = stub
    async with PoliteHttpClient(cfg) as client:
        if doi:
            try:
                rec = await resolve_identifier(doi, client, existing_keys=existing_keys)
            except Exception:
                pass
        elif arxiv_id:
            try:
                rec = await resolve_identifier(f"arXiv:{arxiv_id}", client, existing_keys=existing_keys)
            except Exception:
                pass

    report = validate_pdf_bytes(pdf_bytes, rec.title, cfg.pdf_validation, allow_single_page=True)
    if not report.valid and not skip_validation:
        raise HTTPException(
            status_code=422,
            detail=f"PDF validation failed: {'; '.join(report.reasons)}",
        )

    digest, _path, _new = blobs.put_bytes(pdf_bytes, ext=".pdf")
    rec.files.append(
        FileEntry(
            sha256=digest,
            original_name=filename,
            size_bytes=len(pdf_bytes),
            pages=report.pages or None,
            word_count=report.word_count or None,
            title_match_score=report.title_match_score,
            validated=report.valid,
            added_at=today_iso(),
        )
    )
    rec.access.status = "retrieved-pdf"
    rec.access.checked_at = today_iso()
    rec.access.source = "user"

    parsed_tags = [t.strip() for t in tags.split(",") if t.strip()]
    if parsed_tags:
        rec.tags = list(dict.fromkeys([*rec.tags, *parsed_tags]))
    parsed_areas = [a.strip() for a in areas.split(",") if a.strip()]
    if parsed_areas:
        rec.custom.areas = list(dict.fromkeys([*rec.custom.areas, *parsed_areas]))

    store.save(rec)
    index.upsert(rec, store.read_note(rec.cite_key))
    return _serialize_record(rec, store)


@app.post("/api/export")
def export_endpoint(req: ExportIn) -> Response:
    cfg, store, _blobs, index = _get_ctx()
    if req.cite_keys:
        records = [r for ck in req.cite_keys if (r := store.load(ck)) is not None]
    else:
        records = index.search(store, tag=req.tag, area=req.area, label=req.label)

    if req.format == "bibtex":
        body, media, fname = export_bibtex(records), "application/x-bibtex; charset=utf-8", "citevault.bib"
    elif req.format == "ris":
        body, media, fname = export_ris(records), "application/x-research-info-systems; charset=utf-8", "citevault.ris"
    elif req.format == "compare-md":
        body, media, fname = (
            export_comparison_markdown(records, columns=cfg.compare_columns),
            "text/markdown; charset=utf-8",
            "comparison.md",
        )
    elif req.format == "compare-csv":
        body, media, fname = (
            export_comparison_csv(records, columns=cfg.compare_columns),
            "text/csv; charset=utf-8",
            "comparison.csv",
        )
    else:
        body, media, fname = export_csl_json(records), "application/json; charset=utf-8", "citevault.json"

    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


if FRONTEND_DIST_DIR.exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        candidate = FRONTEND_DIST_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))
