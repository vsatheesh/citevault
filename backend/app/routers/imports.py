from __future__ import annotations

import sqlite3

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.db import get_db_dep
from app.models import (
    ImportCommitRequest,
    ImportCommitResponse,
    ImportPreviewItem,
    ImportResolveRequest,
    ImportResolveResponse,
    ImportTextRequest,
    ReferenceOut,
)
from app.repositories import attachments as att_repo
from app.repositories import references as ref_repo
from app.services.identifiers import fetch_by_arxiv, fetch_by_doi, resolve_identifier
from app.services.parsers import detect_and_parse
from app.services.pdfs import extract_pdf_info, extraction_to_reference_create

router = APIRouter(prefix="/api/import", tags=["import"])


@router.post("/resolve", response_model=ImportResolveResponse)
async def resolve_identifiers(
    req: ImportResolveRequest,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> ImportResolveResponse:
    items: list[ImportPreviewItem] = []
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        for raw in req.identifiers:
            cleaned = raw.strip()
            if not cleaned:
                continue
            try:
                ref = await resolve_identifier(cleaned, client)
                dup = ref_repo.find_duplicate(
                    conn, doi=ref.doi, pmid=ref.pmid, arxiv_id=ref.arxiv_id
                )
                items.append(
                    ImportPreviewItem(
                        source=cleaned,
                        reference=ref,
                        duplicate_of=dup[0] if dup else None,
                        duplicate_title=dup[1] if dup else None,
                    )
                )
            except Exception as exc:
                items.append(ImportPreviewItem(source=cleaned, error=str(exc)))
    return ImportResolveResponse(items=items)


@router.post("/parse-text", response_model=ImportResolveResponse)
def parse_import_text(
    req: ImportTextRequest,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> ImportResolveResponse:
    try:
        parsed = detect_and_parse(req.text, fmt=req.format)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    items: list[ImportPreviewItem] = []
    for idx, ref in enumerate(parsed, start=1):
        dup = ref_repo.find_duplicate(
            conn, doi=ref.doi, pmid=ref.pmid, arxiv_id=ref.arxiv_id
        )
        items.append(
            ImportPreviewItem(
                source=ref.cite_key or f"entry-{idx}",
                reference=ref,
                duplicate_of=dup[0] if dup else None,
                duplicate_title=dup[1] if dup else None,
            )
        )
    return ImportResolveResponse(items=items)


@router.post("/parse-file", response_model=ImportResolveResponse)
async def parse_import_file(
    file: UploadFile = File(...),
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> ImportResolveResponse:
    content_bytes = await file.read()
    try:
        text = content_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content_bytes.decode("latin-1")

    filename = (file.filename or "").lower()
    fmt = "auto"
    if filename.endswith(".bib"):
        fmt = "bibtex"
    elif filename.endswith(".ris"):
        fmt = "ris"

    try:
        parsed = detect_and_parse(text, fmt=fmt)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    items: list[ImportPreviewItem] = []
    for idx, ref in enumerate(parsed, start=1):
        dup = ref_repo.find_duplicate(
            conn, doi=ref.doi, pmid=ref.pmid, arxiv_id=ref.arxiv_id
        )
        items.append(
            ImportPreviewItem(
                source=ref.cite_key or f"{file.filename}#{idx}",
                reference=ref,
                duplicate_of=dup[0] if dup else None,
                duplicate_title=dup[1] if dup else None,
            )
        )
    return ImportResolveResponse(items=items)


@router.post("/commit", response_model=ImportCommitResponse)
def commit_import(
    req: ImportCommitRequest,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> ImportCommitResponse:
    imported: list[ReferenceOut] = []
    skipped = 0

    for ref in req.references:
        if req.skip_duplicates:
            dup = ref_repo.find_duplicate(
                conn, doi=ref.doi, pmid=ref.pmid, arxiv_id=ref.arxiv_id
            )
            if dup:
                skipped += 1
                continue

        if req.collection_id and req.collection_id not in ref.collection_ids:
            ref.collection_ids = [*ref.collection_ids, req.collection_id]
        if req.tag_names:
            ref.tag_names = list(dict.fromkeys([*ref.tag_names, *req.tag_names]))

        created = ref_repo.create_reference(conn, ref)
        imported.append(created)

    return ImportCommitResponse(imported=imported, skipped_count=skipped)


@router.post("/pdf", response_model=ReferenceOut, status_code=201)
async def import_pdf(
    file: UploadFile = File(...),
    collection_id: str | None = Form(default=None),
    tag_names: str = Form(default=""),
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> ReferenceOut:
    pdf_bytes = await file.read()
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF")

    filename = file.filename or "document.pdf"
    try:
        ext = extract_pdf_info(pdf_bytes, filename)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {exc}") from exc

    # Try enriching metadata from Crossref/OpenAlex/arXiv if DOI or arXiv ID was found
    ref_create = None
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        if ext.doi:
            try:
                ref_create = await fetch_by_doi(ext.doi, client)
            except Exception:
                ref_create = None
        if ref_create is None and ext.arxiv_id:
            try:
                ref_create = await fetch_by_arxiv(ext.arxiv_id, client)
            except Exception:
                ref_create = None

    if ref_create is None:
        ref_create = extraction_to_reference_create(ext)

    if collection_id:
        ref_create.collection_ids = [collection_id]
    parsed_tags = [t.strip() for t in tag_names.split(",") if t.strip()]
    if parsed_tags:
        ref_create.tag_names = list(dict.fromkeys([*ref_create.tag_names, *parsed_tags]))

    created = ref_repo.create_reference(conn, ref_create)
    att_repo.create_attachment(
        conn,
        ref_id=created.id,
        filename=filename,
        pdf_bytes=pdf_bytes,
        extracted_text=ext.extracted_text,
    )
    ref_repo.sync_fts(conn, created.id)
    updated = ref_repo.get_reference(conn, created.id)
    assert updated is not None
    return updated
