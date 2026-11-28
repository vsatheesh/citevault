from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.db import get_db_dep
from app.models import CollectionCreate, CollectionOut, CollectionUpdate
from app.repositories import collections as coll_repo

router = APIRouter(prefix="/api/collections", tags=["collections"])


@router.get("", response_model=list[CollectionOut])
def list_colls(conn: sqlite3.Connection = Depends(get_db_dep)) -> list[CollectionOut]:
    return coll_repo.list_collections(conn)


@router.post("", response_model=CollectionOut, status_code=201)
def create_coll(
    data: CollectionCreate, conn: sqlite3.Connection = Depends(get_db_dep)
) -> CollectionOut:
    return coll_repo.create_collection(conn, data)


@router.patch("/{collection_id}", response_model=CollectionOut)
def update_coll(
    collection_id: str,
    data: CollectionUpdate,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> CollectionOut:
    try:
        updated = coll_repo.update_collection(conn, collection_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Collection not found")
    return updated


@router.delete("/{collection_id}")
def delete_coll(
    collection_id: str, conn: sqlite3.Connection = Depends(get_db_dep)
) -> dict[str, bool]:
    deleted = coll_repo.delete_collection(conn, collection_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Collection not found")
    return {"deleted": True}
