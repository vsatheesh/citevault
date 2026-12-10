"""Disposable, rebuildable SQLite FTS5 search and faceted-filter index derived from YAML records and notes."""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from citevault.config import CiteVaultConfig
from citevault.models import PaperRecord
from citevault.storage.yaml_store import YamlStore

INDEX_SCHEMA = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS papers (
    cite_key TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    authors_text TEXT NOT NULL,
    year INTEGER,
    journal TEXT,
    doi TEXT,
    pmid TEXT,
    arxiv_id TEXT,
    item_type TEXT NOT NULL,
    label TEXT,
    reading_status TEXT NOT NULL,
    must_read INTEGER NOT NULL DEFAULT 0,
    access_status TEXT NOT NULL,
    retraction_status TEXT NOT NULL,
    unverified_count INTEGER NOT NULL DEFAULT 0,
    tags_json TEXT NOT NULL DEFAULT '[]',
    areas_json TEXT NOT NULL DEFAULT '[]'
);

CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5(
    cite_key UNINDEXED,
    title,
    authors_text,
    journal,
    doi,
    abstract,
    notes,
    contribution,
    tags_text,
    areas_text,
    tokenize='porter unicode61'
);
"""


def _build_fts_query(raw: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_.\-/]+", raw.strip())
    parts = [f'"{t.replace(chr(34), "")}"*' for t in tokens if t]
    return " AND ".join(parts)


class SearchIndex:
    """Disposable, rebuildable SQLite FTS5 index derived purely from YAML records + Markdown notes."""

    def __init__(self, cfg: CiteVaultConfig) -> None:
        self.cfg = cfg

    def _connect(self) -> sqlite3.Connection:
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.cfg.index_db_path))
        conn.row_factory = sqlite3.Row
        conn.executescript(INDEX_SCHEMA)
        return conn

    def rebuild(self, store: YamlStore) -> int:
        if self.cfg.index_db_path.exists():
            self.cfg.index_db_path.unlink()
        records = store.load_all()
        conn = self._connect()
        try:
            for rec in records:
                self._upsert_in_conn(conn, rec, store.read_note(rec.cite_key))
            conn.commit()
            return len(records)
        finally:
            conn.close()

    def upsert(self, record: PaperRecord, note_text: str = "") -> None:
        conn = self._connect()
        try:
            self._upsert_in_conn(conn, record, note_text)
            conn.commit()
        finally:
            conn.close()

    def _upsert_in_conn(
        self, conn: sqlite3.Connection, rec: PaperRecord, note_text: str
    ) -> None:
        authors_text = "; ".join(a.display_name() for a in rec.authors)
        unverified = sum(
            1 for v in rec.verification.values() if not v.checked_against_abstract
        )
        conn.execute("DELETE FROM papers WHERE cite_key = ?", (rec.cite_key,))
        conn.execute("DELETE FROM papers_fts WHERE cite_key = ?", (rec.cite_key,))

        conn.execute(
            """
            INSERT INTO papers (
                cite_key, title, authors_text, year, journal, doi, pmid, arxiv_id,
                item_type, label, reading_status, must_read, access_status,
                retraction_status, unverified_count, tags_json, areas_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.cite_key,
                rec.title,
                authors_text,
                rec.year,
                rec.journal,
                rec.doi,
                rec.pmid,
                rec.arxiv_id,
                rec.item_type,
                rec.custom.label,
                rec.custom.reading_status,
                1 if rec.custom.must_read else 0,
                rec.access.status,
                rec.quality.retraction_status,
                unverified,
                json.dumps(rec.tags),
                json.dumps(rec.custom.areas),
            ),
        )
        conn.execute(
            """
            INSERT INTO papers_fts (
                cite_key, title, authors_text, journal, doi, abstract,
                notes, contribution, tags_text, areas_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.cite_key,
                rec.title,
                authors_text,
                rec.journal or "",
                rec.doi or "",
                rec.abstract or "",
                note_text,
                rec.custom.contribution or "",
                " ".join(rec.tags),
                " ".join(rec.custom.areas),
            ),
        )

    def search(
        self,
        store: YamlStore,
        q: str | None = None,
        tag: str | None = None,
        area: str | None = None,
        label: str | None = None,
        reading_status: str | None = None,
        access_status: str | None = None,
        must_read: bool | None = None,
        unverified_only: bool = False,
    ) -> list[PaperRecord]:
        if not self.cfg.index_db_path.is_file():
            self.rebuild(store)

        conn = self._connect()
        try:
            joins: list[str] = []
            where: list[str] = []
            params: list[Any] = []

            fts_q = _build_fts_query(q) if q else ""
            if fts_q:
                joins.append("JOIN papers_fts ON papers_fts.cite_key = p.cite_key")
                where.append("papers_fts MATCH ?")
                params.append(fts_q)

            if label:
                where.append("LOWER(COALESCE(p.label, '')) = LOWER(?)")
                params.append(label)
            if reading_status:
                where.append("p.reading_status = ?")
                params.append(reading_status)
            if access_status:
                where.append("p.access_status = ?")
                params.append(access_status)
            if must_read is True:
                where.append("p.must_read = 1")
            if unverified_only:
                where.append("p.unverified_count > 0")

            where_sql = f"WHERE {' AND '.join(where)}" if where else ""
            join_sql = "\n".join(joins)
            order_sql = "bm25(papers_fts) ASC" if fts_q else "COALESCE(p.year, 0) DESC, p.cite_key ASC"

            rows = conn.execute(
                f"SELECT p.cite_key, p.tags_json, p.areas_json FROM papers p {join_sql} {where_sql} ORDER BY {order_sql}",
                params,
            ).fetchall()

            results: list[PaperRecord] = []
            for r in rows:
                if tag:
                    tags_lower = [t.lower() for t in json.loads(r["tags_json"])]
                    if tag.lower() not in tags_lower:
                        continue
                if area:
                    areas_lower = [a.lower() for a in json.loads(r["areas_json"])]
                    if area.lower() not in areas_lower:
                        continue
                rec = store.load(r["cite_key"])
                if rec is not None:
                    results.append(rec)
            return results
        finally:
            conn.close()
