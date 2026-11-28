from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone

from app.models import AttachmentOut
from app.services.pdfs import delete_pdf_file, save_pdf_file


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def list_attachments_for_refs(
    conn: sqlite3.Connection, ref_ids: list[str]
) -> dict[str, list[AttachmentOut]]:
    if not ref_ids:
        return {}
    placeholders = ",".join("?" for _ in ref_ids)
    result: dict[str, list[AttachmentOut]] = {rid: [] for rid in ref_ids}
    rows = conn.execute(
        f"""
        SELECT id, ref_id, filename, mime_type, size_bytes, created_at
        FROM attachments
        WHERE ref_id IN ({placeholders})
        ORDER BY created_at ASC
        """,
        ref_ids,
    ).fetchall()
    for r in rows:
        result[r["ref_id"]].append(
            AttachmentOut(
                id=r["id"],
                ref_id=r["ref_id"],
                filename=r["filename"],
                mime_type=r["mime_type"],
                size_bytes=r["size_bytes"],
                created_at=r["created_at"],
            )
        )
    return result


def get_attachment_row(conn: sqlite3.Connection, attachment_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM attachments WHERE id = ?", (attachment_id,)
    ).fetchone()


def create_attachment(
    conn: sqlite3.Connection,
    ref_id: str,
    filename: str,
    pdf_bytes: bytes,
    extracted_text: str = "",
) -> AttachmentOut:
    aid = str(uuid.uuid4())
    stored_name, sha256, size_bytes = save_pdf_file(pdf_bytes, aid)
    now = _now()
    conn.execute(
        """
        INSERT INTO attachments (
            id, ref_id, filename, stored_name, mime_type, size_bytes, sha256, extracted_text, created_at
        ) VALUES (?, ?, ?, ?, 'application/pdf', ?, ?, ?, ?)
        """,
        (aid, ref_id, filename, stored_name, size_bytes, sha256, extracted_text, now),
    )
    return AttachmentOut(
        id=aid,
        ref_id=ref_id,
        filename=filename,
        mime_type="application/pdf",
        size_bytes=size_bytes,
        created_at=now,
    )


def delete_attachment(conn: sqlite3.Connection, attachment_id: str) -> str | None:
    """Delete attachment row + disk file. Returns parent ref_id if deleted, else None."""
    row = get_attachment_row(conn, attachment_id)
    if not row:
        return None
    ref_id = row["ref_id"]
    stored_name = row["stored_name"]
    conn.execute("DELETE FROM attachments WHERE id = ?", (attachment_id,))
    delete_pdf_file(stored_name)
    return ref_id


def delete_attachment_files_for_ref(conn: sqlite3.Connection, ref_id: str) -> None:
    rows = conn.execute(
        "SELECT stored_name FROM attachments WHERE ref_id = ?", (ref_id,)
    ).fetchall()
    for r in rows:
        delete_pdf_file(r["stored_name"])
