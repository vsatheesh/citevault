from __future__ import annotations

from pathlib import Path

from app.db import get_conn
from app.models import (
    Author,
    BatchActionRequest,
    CollectionCreate,
    ReferenceCreate,
    ReferenceUpdate,
)
from app.repositories import collections as coll_repo
from app.repositories import references as ref_repo


def test_crud_cite_key_and_fts(temp_db: Path) -> None:
    with get_conn(temp_db) as conn:
        r1 = ref_repo.create_reference(
            conn,
            ReferenceCreate(
                title="Attention Is All You Need",
                authors=[Author(family="Vaswani", given="Ashish")],
                year=2017,
                journal="NeurIPS",
                doi="https://doi.org/10.48550/ARXIV.1706.03762",
                abstract="The dominant sequence transduction models rely on recurrence.",
                notes="Foundational transformer paper.",
                tag_names=["transformers", "NLP"],
            ),
        )
        assert r1.cite_key == "vaswani2017attention"
        assert r1.doi == "10.48550/arxiv.1706.03762"
        assert len(r1.tags) == 2

        # Collision appends 'a'
        r2 = ref_repo.create_reference(
            conn,
            ReferenceCreate(
                title="Attention mechanisms revisited",
                authors=[Author(family="Vaswani", given="Ashish")],
                year=2017,
            ),
        )
        assert r2.cite_key == "vaswani2017attentiona"

        # FTS5 search by abstract keyword & notes
        res_abs = ref_repo.list_references(conn, q="transduction")
        assert res_abs.total == 1
        assert res_abs.items[0].id == r1.id

        res_notes = ref_repo.list_references(conn, q="Foundational")
        assert res_notes.total == 1
        assert res_notes.items[0].id == r1.id

        # Update notes and verify FTS updated
        updated = ref_repo.update_reference(
            conn, r1.id, ReferenceUpdate(notes="Updated keynote summary", is_favorite=True)
        )
        assert updated is not None
        assert updated.is_favorite is True
        assert ref_repo.list_references(conn, q="keynote").total == 1
        assert ref_repo.list_references(conn, favorite=True).total == 1


def test_nested_collections_and_batch_actions(temp_db: Path) -> None:
    with get_conn(temp_db) as conn:
        parent = coll_repo.create_collection(conn, CollectionCreate(name="Genomics"))
        child = coll_repo.create_collection(
            conn, CollectionCreate(name="Single-Cell", parent_id=parent.id)
        )

        r1 = ref_repo.create_reference(
            conn,
            ReferenceCreate(title="Cell Atlas Paper", year=2023, collection_ids=[child.id]),
        )
        r2 = ref_repo.create_reference(
            conn,
            ReferenceCreate(title="Bulk RNA-seq Paper", year=2021),
        )

        # Querying parent collection includes child collection items
        parent_res = ref_repo.list_references(conn, collection_id=parent.id)
        assert parent_res.total == 1
        assert parent_res.items[0].id == r1.id

        # Batch add r2 to parent & set read status
        affected = ref_repo.batch_action(
            conn,
            BatchActionRequest(
                ids=[r2.id], action="add_collection", collection_id=parent.id
            ),
        )
        assert affected == 1
        assert ref_repo.list_references(conn, collection_id=parent.id).total == 2

        ref_repo.batch_action(
            conn,
            BatchActionRequest(
                ids=[r1.id, r2.id], action="set_read_status", read_status="read"
            ),
        )
        assert ref_repo.list_references(conn, read_status="read").total == 2

        # Batch delete
        deleted = ref_repo.batch_action(
            conn, BatchActionRequest(ids=[r1.id], action="delete")
        )
        assert deleted == 1
        assert ref_repo.list_references(conn).total == 1
