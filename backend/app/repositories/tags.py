from __future__ import annotations

import sqlite3
import uuid

from app.models import TagCreate, TagOut, TagUpdate

DEFAULT_TAG_COLORS = [
    "#3b82f6",
    "#10b981",
    "#f59e0b",
    "#ef4444",
    "#8b5cf6",
    "#ec4899",
    "#06b6d4",
    "#84cc16",
]


def _pick_color(name: str) -> str:
    return DEFAULT_TAG_COLORS[sum(ord(c) for c in name.lower()) % len(DEFAULT_TAG_COLORS)]


def list_tags(conn: sqlite3.Connection) -> list[TagOut]:
    rows = conn.execute(
        """
        SELECT t.id, t.name, t.color, COUNT(rt.ref_id) AS cnt
        FROM tags t
        LEFT JOIN ref_tags rt ON rt.tag_id = t.id
        GROUP BY t.id
        ORDER BY LOWER(t.name) ASC
        """
    ).fetchall()
    return [
        TagOut(id=r["id"], name=r["name"], color=r["color"], count=r["cnt"])
        for r in rows
    ]


def get_tag(conn: sqlite3.Connection, tag_id: str) -> TagOut | None:
    row = conn.execute(
        """
        SELECT t.id, t.name, t.color, COUNT(rt.ref_id) AS cnt
        FROM tags t
        LEFT JOIN ref_tags rt ON rt.tag_id = t.id
        WHERE t.id = ?
        GROUP BY t.id
        """,
        (tag_id,),
    ).fetchone()
    if not row:
        return None
    return TagOut(id=row["id"], name=row["name"], color=row["color"], count=row["cnt"])


def get_or_create_tag_by_name(
    conn: sqlite3.Connection, name: str, color: str | None = None
) -> TagOut:
    cleaned = name.strip()
    row = conn.execute(
        "SELECT id, name, color FROM tags WHERE LOWER(name) = LOWER(?)", (cleaned,)
    ).fetchone()
    if row:
        return TagOut(id=row["id"], name=row["name"], color=row["color"], count=0)
    tid = str(uuid.uuid4())
    chosen_color = color or _pick_color(cleaned)
    conn.execute(
        "INSERT INTO tags (id, name, color) VALUES (?, ?, ?)",
        (tid, cleaned, chosen_color),
    )
    return TagOut(id=tid, name=cleaned, color=chosen_color, count=0)


def create_tag(conn: sqlite3.Connection, data: TagCreate) -> TagOut:
    return get_or_create_tag_by_name(conn, data.name, data.color)


def update_tag(conn: sqlite3.Connection, tag_id: str, data: TagUpdate) -> TagOut | None:
    existing = get_tag(conn, tag_id)
    if not existing:
        return None
    fields = data.model_fields_set
    name = data.name.strip() if "name" in fields and data.name is not None else existing.name
    color = data.color if "color" in fields else existing.color
    conn.execute("UPDATE tags SET name = ?, color = ? WHERE id = ?", (name, color, tag_id))
    return get_tag(conn, tag_id)


def delete_tag(conn: sqlite3.Connection, tag_id: str) -> bool:
    cur = conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
    return cur.rowcount > 0
