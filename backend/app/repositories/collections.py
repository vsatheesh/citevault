from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone

from app.models import CollectionCreate, CollectionOut, CollectionUpdate


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def list_collections(conn: sqlite3.Connection) -> list[CollectionOut]:
    rows = conn.execute(
        """
        SELECT c.id, c.name, c.parent_id, c.color, c.created_at,
               COUNT(rc.ref_id) AS cnt
        FROM collections c
        LEFT JOIN ref_collections rc ON rc.collection_id = c.id
        GROUP BY c.id
        ORDER BY LOWER(c.name) ASC
        """
    ).fetchall()
    return [
        CollectionOut(
            id=r["id"],
            name=r["name"],
            parent_id=r["parent_id"],
            color=r["color"],
            created_at=r["created_at"],
            count=r["cnt"],
        )
        for r in rows
    ]


def get_collection(conn: sqlite3.Connection, collection_id: str) -> CollectionOut | None:
    row = conn.execute(
        """
        SELECT c.id, c.name, c.parent_id, c.color, c.created_at,
               COUNT(rc.ref_id) AS cnt
        FROM collections c
        LEFT JOIN ref_collections rc ON rc.collection_id = c.id
        WHERE c.id = ?
        GROUP BY c.id
        """,
        (collection_id,),
    ).fetchone()
    if not row:
        return None
    return CollectionOut(
        id=row["id"],
        name=row["name"],
        parent_id=row["parent_id"],
        color=row["color"],
        created_at=row["created_at"],
        count=row["cnt"],
    )


def create_collection(conn: sqlite3.Connection, data: CollectionCreate) -> CollectionOut:
    cid = str(uuid.uuid4())
    now = _now()
    conn.execute(
        "INSERT INTO collections (id, name, parent_id, color, created_at) VALUES (?, ?, ?, ?, ?)",
        (cid, data.name.strip(), data.parent_id, data.color, now),
    )
    return CollectionOut(
        id=cid,
        name=data.name.strip(),
        parent_id=data.parent_id,
        color=data.color,
        created_at=now,
        count=0,
    )


def update_collection(
    conn: sqlite3.Connection, collection_id: str, data: CollectionUpdate
) -> CollectionOut | None:
    existing = get_collection(conn, collection_id)
    if not existing:
        return None
    fields = data.model_fields_set
    name = data.name.strip() if "name" in fields and data.name is not None else existing.name
    parent_id = data.parent_id if "parent_id" in fields else existing.parent_id
    if parent_id == collection_id:
        raise ValueError("A collection cannot be its own parent")
    color = data.color if "color" in fields else existing.color
    conn.execute(
        "UPDATE collections SET name = ?, parent_id = ?, color = ? WHERE id = ?",
        (name, parent_id, color, collection_id),
    )
    return get_collection(conn, collection_id)


def delete_collection(conn: sqlite3.Connection, collection_id: str) -> bool:
    cur = conn.execute("DELETE FROM collections WHERE id = ?", (collection_id,))
    return cur.rowcount > 0
