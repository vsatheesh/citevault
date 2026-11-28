from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Any

from app.models import (
    Author,
    BatchActionRequest,
    ReferenceCreate,
    ReferenceListResponse,
    ReferenceOut,
    ReferenceUpdate,
    TagOut,
)
from app.repositories.attachments import (
    delete_attachment_files_for_ref,
    list_attachments_for_refs,
)
from app.repositories.tags import get_or_create_tag_by_name
from app.services.exporters import reference_to_csl

STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "for", "to", "with", "and", "or",
    "by", "from", "at", "as", "into", "via", "using", "toward", "towards",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug_ascii(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", norm.lower())


def normalize_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    s = doi.strip()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    return s.strip().lower() or None


def normalize_pmid(pmid: str | None) -> str | None:
    if not pmid:
        return None
    s = re.sub(r"^pmid:\s*", "", pmid.strip(), flags=re.IGNORECASE)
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


def generate_cite_key(
    conn: sqlite3.Connection,
    authors: list[Author],
    year: int | None,
    title: str,
    preferred: str | None = None,
    exclude_id: str | None = None,
) -> str:
    if preferred:
        base = re.sub(r"[^a-zA-Z0-9_:-]+", "", preferred.strip())
    else:
        base = ""

    if not base:
        surname = "anon"
        if authors:
            first = authors[0]
            raw = first.family or first.literal or first.given or "anon"
            cleaned = _slug_ascii(raw.split()[-1] if " " in raw and not first.family else raw)
            if cleaned:
                surname = cleaned

        year_part = str(year) if year else "nd"

        word_part = ""
        for token in re.findall(r"[A-Za-z0-9]+", title or ""):
            low = _slug_ascii(token)
            if low and low not in STOPWORDS and len(low) >= 2:
                word_part = low
                break
        if not word_part:
            word_part = "ref"

        base = f"{surname}{year_part}{word_part}"

    candidate = base
    suffix_idx = 0
    while True:
        row = conn.execute(
            "SELECT id FROM ref_items WHERE cite_key = ?", (candidate,)
        ).fetchone()
        if not row or (exclude_id and row["id"] == exclude_id):
            return candidate
        # a, b, ..., z, aa, ab...
        suffix = _alpha_suffix(suffix_idx)
        candidate = f"{base}{suffix}"
        suffix_idx += 1


def _alpha_suffix(n: int) -> str:
    chars = []
    n += 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("a") + rem))
    return "".join(reversed(chars))


def find_duplicate(
    conn: sqlite3.Connection,
    doi: str | None = None,
    pmid: str | None = None,
    arxiv_id: str | None = None,
) -> tuple[str, str] | None:
    ndoi = normalize_doi(doi)
    if ndoi:
        row = conn.execute(
            "SELECT id, title FROM ref_items WHERE LOWER(doi) = ?", (ndoi,)
        ).fetchone()
        if row:
            return row["id"], row["title"]
    npmid = normalize_pmid(pmid)
    if npmid:
        row = conn.execute(
            "SELECT id, title FROM ref_items WHERE pmid = ?", (npmid,)
        ).fetchone()
        if row:
            return row["id"], row["title"]
    narxiv = normalize_arxiv_id(arxiv_id)
    if narxiv:
        base_arxiv = re.sub(r"v\d+$", "", narxiv, flags=re.IGNORECASE)
        row = conn.execute(
            "SELECT id, title FROM ref_items WHERE arxiv_id = ? OR arxiv_id LIKE ?",
            (narxiv, f"{base_arxiv}%"),
        ).fetchone()
        if row:
            return row["id"], row["title"]
    return None


def _sync_fts(conn: sqlite3.Connection, ref_id: str) -> None:
    conn.execute("DELETE FROM ref_fts WHERE ref_id = ?", (ref_id,))
    row = conn.execute("SELECT * FROM ref_items WHERE id = ?", (ref_id,)).fetchone()
    if not row:
        return
    authors = [Author(**a) for a in json.loads(row["authors_json"] or "[]")]
    authors_text = " ".join(
        filter(None, [f"{a.given} {a.family} {a.literal or ''}".strip() for a in authors])
    )
    tag_rows = conn.execute(
        """
        SELECT t.name FROM tags t
        JOIN ref_tags rt ON rt.tag_id = t.id
        WHERE rt.ref_id = ?
        """,
        (ref_id,),
    ).fetchall()
    tags_text = " ".join(r["name"] for r in tag_rows)
    att_rows = conn.execute(
        "SELECT extracted_text FROM attachments WHERE ref_id = ?",
        (ref_id,),
    ).fetchall()
    pdf_text = "\n".join(r["extracted_text"] for r in att_rows if r["extracted_text"])
    notes_and_pdf = "\n".join(filter(None, [row["notes"] or "", pdf_text]))
    conn.execute(
        """
        INSERT INTO ref_fts (ref_id, cite_key, title, authors_text, journal, abstract, notes, doi, tags_text)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ref_id,
            row["cite_key"] or "",
            row["title"] or "",
            authors_text,
            row["journal"] or "",
            row["abstract"] or "",
            notes_and_pdf,
            row["doi"] or "",
            tags_text,
        ),
    )


def sync_fts(conn: sqlite3.Connection, ref_id: str) -> None:
    _sync_fts(conn, ref_id)


def _hydrate_references(
    conn: sqlite3.Connection, rows: list[sqlite3.Row]
) -> list[ReferenceOut]:
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    placeholders = ",".join("?" for _ in ids)

    coll_map: dict[str, list[str]] = {rid: [] for rid in ids}
    for cr in conn.execute(
        f"SELECT ref_id, collection_id FROM ref_collections WHERE ref_id IN ({placeholders})",
        ids,
    ).fetchall():
        coll_map[cr["ref_id"]].append(cr["collection_id"])

    tag_map: dict[str, list[TagOut]] = {rid: [] for rid in ids}
    for tr in conn.execute(
        f"""
        SELECT rt.ref_id, t.id, t.name, t.color
        FROM ref_tags rt
        JOIN tags t ON t.id = rt.tag_id
        WHERE rt.ref_id IN ({placeholders})
        ORDER BY LOWER(t.name) ASC
        """,
        ids,
    ).fetchall():
        tag_map[tr["ref_id"]].append(
            TagOut(id=tr["id"], name=tr["name"], color=tr["color"], count=0)
        )

    att_map = list_attachments_for_refs(conn, ids)

    out: list[ReferenceOut] = []
    for r in rows:
        authors = [Author(**a) for a in json.loads(r["authors_json"] or "[]")]
        extra = json.loads(r["extra_json"] or "{}")
        ref = ReferenceOut(
            id=r["id"],
            cite_key=r["cite_key"],
            item_type=r["item_type"],
            title=r["title"],
            authors=authors,
            year=r["year"],
            date_str=r["date_str"],
            journal=r["journal"],
            volume=r["volume"],
            issue=r["issue"],
            pages=r["pages"],
            publisher=r["publisher"],
            doi=r["doi"],
            pmid=r["pmid"],
            arxiv_id=r["arxiv_id"],
            url=r["url"],
            abstract=r["abstract"],
            notes=r["notes"] or "",
            extra=extra,
            is_favorite=bool(r["is_favorite"]),
            read_status=r["read_status"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
            collection_ids=coll_map[r["id"]],
            tags=tag_map[r["id"]],
            attachments=att_map.get(r["id"], []),
        )
        ref.csl_json = reference_to_csl(ref, ref_id=ref.id)
        out.append(ref)
    return out


def get_reference(conn: sqlite3.Connection, ref_id: str) -> ReferenceOut | None:
    row = conn.execute("SELECT * FROM ref_items WHERE id = ?", (ref_id,)).fetchone()
    if not row:
        return None
    return _hydrate_references(conn, [row])[0]


def get_references_by_ids(conn: sqlite3.Connection, ids: list[str]) -> list[ReferenceOut]:
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT * FROM ref_items WHERE id IN ({placeholders}) ORDER BY year DESC, LOWER(title) ASC",
        ids,
    ).fetchall()
    return _hydrate_references(conn, rows)


def _build_fts_query(raw: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_.\-/]+", raw.strip())
    if not tokens:
        return ""
    parts = []
    for t in tokens:
        safe = t.replace('"', "")
        if safe:
            parts.append(f'"{safe}"*')
    return " AND ".join(parts)


def list_references(
    conn: sqlite3.Connection,
    q: str | None = None,
    collection_id: str | None = None,
    tag_id: str | None = None,
    favorite: bool | None = None,
    read_status: str | None = None,
    item_type: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    sort: str = "created_at",
    order: str = "desc",
) -> ReferenceListResponse:
    where: list[str] = []
    params: list[Any] = []
    joins: list[str] = []

    fts_query = _build_fts_query(q) if q else ""
    if fts_query:
        joins.append("JOIN ref_fts ON ref_fts.ref_id = r.id")
        where.append("ref_fts MATCH ?")
        params.append(fts_query)

    if collection_id:
        # Include descendant collections recursively
        joins.append(
            """
            JOIN ref_collections rc ON rc.ref_id = r.id
            """
        )
        where.append(
            """
            rc.collection_id IN (
                WITH RECURSIVE sub(id) AS (
                    SELECT id FROM collections WHERE id = ?
                    UNION ALL
                    SELECT c.id FROM collections c JOIN sub s ON c.parent_id = s.id
                )
                SELECT id FROM sub
            )
            """
        )
        params.append(collection_id)

    if tag_id:
        joins.append("JOIN ref_tags rt ON rt.ref_id = r.id")
        where.append("rt.tag_id = ?")
        params.append(tag_id)

    if favorite is not None:
        where.append("r.is_favorite = ?")
        params.append(1 if favorite else 0)

    if read_status:
        where.append("r.read_status = ?")
        params.append(read_status)

    if item_type:
        where.append("r.item_type = ?")
        params.append(item_type)

    if year_from is not None:
        where.append("r.year >= ?")
        params.append(year_from)

    if year_to is not None:
        where.append("r.year <= ?")
        params.append(year_to)

    direction = "ASC" if order.lower() == "asc" else "DESC"
    sort_map = {
        "created_at": f"r.created_at {direction}",
        "updated_at": f"r.updated_at {direction}",
        "year": f"COALESCE(r.year, 0) {direction}, LOWER(r.title) ASC",
        "title": f"LOWER(r.title) {direction}",
        "author": f"LOWER(r.authors_json) {direction}",
        "journal": f"LOWER(COALESCE(r.journal, '')) {direction}",
        "relevance": "bm25(ref_fts) ASC" if fts_query else f"r.created_at {direction}",
    }
    order_sql = sort_map.get(sort, f"r.created_at {direction}")

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""
    join_sql = "\n".join(joins)

    sql = f"""
        SELECT DISTINCT r.*
        FROM ref_items r
        {join_sql}
        {where_sql}
        ORDER BY {order_sql}
    """
    rows = conn.execute(sql, params).fetchall()
    items = _hydrate_references(conn, rows)

    stats_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_all,
            SUM(CASE WHEN is_favorite = 1 THEN 1 ELSE 0 END) AS favorites,
            SUM(CASE WHEN read_status = 'unread' THEN 1 ELSE 0 END) AS unread,
            SUM(CASE WHEN read_status = 'reading' THEN 1 ELSE 0 END) AS reading,
            SUM(CASE WHEN read_status = 'read' THEN 1 ELSE 0 END) AS read
        FROM ref_items
        """
    ).fetchone()

    stats = {
        "all": stats_row["total_all"] or 0,
        "favorites": stats_row["favorites"] or 0,
        "unread": stats_row["unread"] or 0,
        "reading": stats_row["reading"] or 0,
        "read": stats_row["read"] or 0,
    }
    return ReferenceListResponse(items=items, total=len(items), stats=stats)


def create_reference(conn: sqlite3.Connection, data: ReferenceCreate) -> ReferenceOut:
    rid = str(uuid.uuid4())
    now = _now()
    cite_key = generate_cite_key(conn, data.authors, data.year, data.title, preferred=data.cite_key)
    doi = normalize_doi(data.doi)
    pmid = normalize_pmid(data.pmid)
    arxiv_id = normalize_arxiv_id(data.arxiv_id)

    conn.execute(
        """
        INSERT INTO ref_items (
            id, cite_key, item_type, title, authors_json, year, date_str,
            journal, volume, issue, pages, publisher, doi, pmid, arxiv_id,
            url, abstract, notes, extra_json, is_favorite, read_status,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            rid,
            cite_key,
            data.item_type,
            data.title.strip(),
            json.dumps([a.model_dump() for a in data.authors]),
            data.year,
            data.date_str,
            data.journal,
            data.volume,
            data.issue,
            data.pages,
            data.publisher,
            doi,
            pmid,
            arxiv_id,
            data.url,
            data.abstract,
            data.notes,
            json.dumps(data.extra),
            1 if data.is_favorite else 0,
            data.read_status,
            now,
            now,
        ),
    )

    for cid in set(data.collection_ids):
        conn.execute(
            "INSERT OR IGNORE INTO ref_collections (ref_id, collection_id) VALUES (?, ?)",
            (rid, cid),
        )

    tag_ids = set(data.tag_ids)
    for tname in data.tag_names:
        if tname.strip():
            tag = get_or_create_tag_by_name(conn, tname)
            tag_ids.add(tag.id)
    for tid in tag_ids:
        conn.execute(
            "INSERT OR IGNORE INTO ref_tags (ref_id, tag_id) VALUES (?, ?)",
            (rid, tid),
        )

    _sync_fts(conn, rid)
    ref = get_reference(conn, rid)
    assert ref is not None
    return ref


def update_reference(
    conn: sqlite3.Connection, ref_id: str, data: ReferenceUpdate
) -> ReferenceOut | None:
    existing = get_reference(conn, ref_id)
    if not existing:
        return None

    fields = data.model_fields_set
    authors = data.authors if "authors" in fields and data.authors is not None else existing.authors
    title = data.title.strip() if "title" in fields and data.title is not None else existing.title
    year = data.year if "year" in fields else existing.year

    cite_key = existing.cite_key
    if "cite_key" in fields and data.cite_key:
        cite_key = generate_cite_key(
            conn, authors, year, title, preferred=data.cite_key, exclude_id=ref_id
        )

    doi = normalize_doi(data.doi) if "doi" in fields else existing.doi
    pmid = normalize_pmid(data.pmid) if "pmid" in fields else existing.pmid
    arxiv_id = normalize_arxiv_id(data.arxiv_id) if "arxiv_id" in fields else existing.arxiv_id

    conn.execute(
        """
        UPDATE ref_items SET
            cite_key = ?, item_type = ?, title = ?, authors_json = ?,
            year = ?, date_str = ?, journal = ?, volume = ?, issue = ?,
            pages = ?, publisher = ?, doi = ?, pmid = ?, arxiv_id = ?,
            url = ?, abstract = ?, notes = ?, extra_json = ?,
            is_favorite = ?, read_status = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            cite_key,
            data.item_type if "item_type" in fields and data.item_type else existing.item_type,
            title,
            json.dumps([a.model_dump() for a in authors]),
            year,
            data.date_str if "date_str" in fields else existing.date_str,
            data.journal if "journal" in fields else existing.journal,
            data.volume if "volume" in fields else existing.volume,
            data.issue if "issue" in fields else existing.issue,
            data.pages if "pages" in fields else existing.pages,
            data.publisher if "publisher" in fields else existing.publisher,
            doi,
            pmid,
            arxiv_id,
            data.url if "url" in fields else existing.url,
            data.abstract if "abstract" in fields else existing.abstract,
            data.notes if "notes" in fields and data.notes is not None else existing.notes,
            json.dumps(data.extra if "extra" in fields and data.extra is not None else existing.extra),
            1 if (data.is_favorite if "is_favorite" in fields and data.is_favorite is not None else existing.is_favorite) else 0,
            data.read_status if "read_status" in fields and data.read_status else existing.read_status,
            _now(),
            ref_id,
        ),
    )

    if "collection_ids" in fields and data.collection_ids is not None:
        conn.execute("DELETE FROM ref_collections WHERE ref_id = ?", (ref_id,))
        for cid in set(data.collection_ids):
            conn.execute(
                "INSERT OR IGNORE INTO ref_collections (ref_id, collection_id) VALUES (?, ?)",
                (ref_id, cid),
            )

    if "tag_ids" in fields or "tag_names" in fields:
        conn.execute("DELETE FROM ref_tags WHERE ref_id = ?", (ref_id,))
        tag_ids = set(data.tag_ids or [])
        for tname in data.tag_names or []:
            if tname.strip():
                tag = get_or_create_tag_by_name(conn, tname)
                tag_ids.add(tag.id)
        for tid in tag_ids:
            conn.execute(
                "INSERT OR IGNORE INTO ref_tags (ref_id, tag_id) VALUES (?, ?)",
                (ref_id, tid),
            )

    _sync_fts(conn, ref_id)
    return get_reference(conn, ref_id)


def delete_reference(conn: sqlite3.Connection, ref_id: str) -> bool:
    delete_attachment_files_for_ref(conn, ref_id)
    conn.execute("DELETE FROM ref_fts WHERE ref_id = ?", (ref_id,))
    cur = conn.execute("DELETE FROM ref_items WHERE id = ?", (ref_id,))
    return cur.rowcount > 0


def batch_action(conn: sqlite3.Connection, req: BatchActionRequest) -> int:
    if not req.ids:
        return 0
    affected = 0
    if req.action == "delete":
        for rid in req.ids:
            if delete_reference(conn, rid):
                affected += 1
        return affected

    if req.action == "add_collection" and req.collection_id:
        for rid in req.ids:
            conn.execute(
                "INSERT OR IGNORE INTO ref_collections (ref_id, collection_id) VALUES (?, ?)",
                (rid, req.collection_id),
            )
            affected += 1
    elif req.action == "remove_collection" and req.collection_id:
        for rid in req.ids:
            cur = conn.execute(
                "DELETE FROM ref_collections WHERE ref_id = ? AND collection_id = ?",
                (rid, req.collection_id),
            )
            affected += cur.rowcount
    elif req.action == "add_tag":
        tid = req.tag_id
        if not tid and req.tag_name:
            tid = get_or_create_tag_by_name(conn, req.tag_name).id
        if tid:
            for rid in req.ids:
                conn.execute(
                    "INSERT OR IGNORE INTO ref_tags (ref_id, tag_id) VALUES (?, ?)",
                    (rid, tid),
                )
                _sync_fts(conn, rid)
                affected += 1
    elif req.action == "remove_tag" and req.tag_id:
        for rid in req.ids:
            cur = conn.execute(
                "DELETE FROM ref_tags WHERE ref_id = ? AND tag_id = ?",
                (rid, req.tag_id),
            )
            _sync_fts(conn, rid)
            affected += cur.rowcount
    elif req.action == "set_read_status" and req.read_status:
        now = _now()
        for rid in req.ids:
            cur = conn.execute(
                "UPDATE ref_items SET read_status = ?, updated_at = ? WHERE id = ?",
                (req.read_status, now, rid),
            )
            affected += cur.rowcount
    elif req.action == "set_favorite" and req.is_favorite is not None:
        now = _now()
        for rid in req.ids:
            cur = conn.execute(
                "UPDATE ref_items SET is_favorite = ?, updated_at = ? WHERE id = ?",
                (1 if req.is_favorite else 0, now, rid),
            )
            affected += cur.rowcount

    return affected
