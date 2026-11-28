from __future__ import annotations

import sqlite3
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app.db import get_db_dep
from app.models import AttachmentOut
from app.repositories import attachments as att_repo
from app.repositories import references as ref_repo
from app.services.pdfs import extract_pdf_info, get_pdf_file_path

router = APIRouter(tags=["attachments"])


@router.post(
    "/api/references/{ref_id}/attachments",
    response_model=AttachmentOut,
    status_code=201,
)
async def upload_attachment(
    ref_id: str,
    file: UploadFile = File(...),
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> AttachmentOut:
    ref = ref_repo.get_reference(conn, ref_id)
    if not ref:
        raise HTTPException(status_code=404, detail="Reference not found")

    pdf_bytes = await file.read()
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF")

    filename = file.filename or "document.pdf"
    extracted_text = ""
    try:
        info = extract_pdf_info(pdf_bytes, filename)
        extracted_text = info.extracted_text
    except Exception:
        pass

    att = att_repo.create_attachment(
        conn,
        ref_id=ref_id,
        filename=filename,
        pdf_bytes=pdf_bytes,
        extracted_text=extracted_text,
    )
    ref_repo.sync_fts(conn, ref_id)
    return att


@router.get("/api/attachments/{attachment_id}/file")
def serve_attachment(
    attachment_id: str,
    download: bool = Query(default=False),
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> FileResponse:
    row = att_repo.get_attachment_row(conn, attachment_id)
    if not row:
        raise HTTPException(status_code=404, detail="Attachment not found")

    path = get_pdf_file_path(row["stored_name"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="PDF file missing on disk")

    disposition = "attachment" if download else "inline"
    encoded_name = quote(row["filename"])
    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{encoded_name}"
        },
    )


@router.delete("/api/attachments/{attachment_id}")
def delete_attachment(
    attachment_id: str,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> dict[str, bool]:
    ref_id = att_repo.delete_attachment(conn, attachment_id)
    if not ref_id:
        raise HTTPException(status_code=404, detail="Attachment not found")
    ref_repo.sync_fts(conn, ref_id)
    return {"deleted": True}
