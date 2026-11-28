from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.db import get_db_dep
from app.models import TagCreate, TagOut, TagUpdate
from app.repositories import tags as tag_repo

router = APIRouter(prefix="/api/tags", tags=["tags"])


@router.get("", response_model=list[TagOut])
def list_all_tags(conn: sqlite3.Connection = Depends(get_db_dep)) -> list[TagOut]:
    return tag_repo.list_tags(conn)


@router.post("", response_model=TagOut, status_code=201)
def create_new_tag(
    data: TagCreate, conn: sqlite3.Connection = Depends(get_db_dep)
) -> TagOut:
    return tag_repo.create_tag(conn, data)


@router.patch("/{tag_id}", response_model=TagOut)
def update_existing_tag(
    tag_id: str, data: TagUpdate, conn: sqlite3.Connection = Depends(get_db_dep)
) -> TagOut:
    updated = tag_repo.update_tag(conn, tag_id, data)
    if not updated:
        raise HTTPException(status_code=404, detail="Tag not found")
    return updated


@router.delete("/{tag_id}")
def delete_existing_tag(
    tag_id: str, conn: sqlite3.Connection = Depends(get_db_dep)
) -> dict[str, bool]:
    deleted = tag_repo.delete_tag(conn, tag_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Tag not found")
    return {"deleted": True}
