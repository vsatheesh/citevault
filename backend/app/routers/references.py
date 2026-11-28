from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_db_dep
from app.models import (
    BatchActionRequest,
    ReferenceCreate,
    ReferenceListResponse,
    ReferenceOut,
    ReferenceUpdate,
)
from app.repositories import references as ref_repo

router = APIRouter(prefix="/api/references", tags=["references"])


@router.get("", response_model=ReferenceListResponse)
def list_refs(
    q: str | None = Query(default=None),
    collection_id: str | None = Query(default=None),
    tag_id: str | None = Query(default=None),
    favorite: bool | None = Query(default=None),
    read_status: str | None = Query(default=None),
    item_type: str | None = Query(default=None),
    year_from: int | None = Query(default=None),
    year_to: int | None = Query(default=None),
    sort: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> ReferenceListResponse:
    return ref_repo.list_references(
        conn,
        q=q,
        collection_id=collection_id,
        tag_id=tag_id,
        favorite=favorite,
        read_status=read_status,
        item_type=item_type,
        year_from=year_from,
        year_to=year_to,
        sort=sort,
        order=order,
    )


@router.post("", response_model=ReferenceOut, status_code=201)
def create_ref(
    data: ReferenceCreate,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> ReferenceOut:
    return ref_repo.create_reference(conn, data)


@router.get("/{ref_id}", response_model=ReferenceOut)
def get_ref(
    ref_id: str,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> ReferenceOut:
    ref = ref_repo.get_reference(conn, ref_id)
    if not ref:
        raise HTTPException(status_code=404, detail="Reference not found")
    return ref


@router.patch("/{ref_id}", response_model=ReferenceOut)
def update_ref(
    ref_id: str,
    data: ReferenceUpdate,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> ReferenceOut:
    ref = ref_repo.update_reference(conn, ref_id, data)
    if not ref:
        raise HTTPException(status_code=404, detail="Reference not found")
    return ref


@router.delete("/{ref_id}")
def delete_ref(
    ref_id: str,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> dict[str, bool]:
    deleted = ref_repo.delete_reference(conn, ref_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Reference not found")
    return {"deleted": True}


@router.post("/batch")
def batch_refs(
    req: BatchActionRequest,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> dict[str, int]:
    affected = ref_repo.batch_action(conn, req)
    return {"affected": affected}
