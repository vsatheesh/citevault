from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Response

from app.db import get_db_dep
from app.models import ExportRequest
from app.repositories import references as ref_repo
from app.services.exporters import export_bibtex, export_csl_json, export_ris

router = APIRouter(prefix="/api/export", tags=["export"])


@router.post("")
def export_references(
    req: ExportRequest,
    conn: sqlite3.Connection = Depends(get_db_dep),
) -> Response:
    if req.ids:
        refs = ref_repo.get_references_by_ids(conn, req.ids)
    else:
        res = ref_repo.list_references(
            conn,
            collection_id=req.collection_id,
            tag_id=req.tag_id,
            sort="year",
            order="desc",
        )
        refs = res.items

    if req.format == "bibtex":
        body = export_bibtex(refs)
        media_type = "application/x-bibtex; charset=utf-8"
        filename = "citevault-export.bib"
    elif req.format == "ris":
        body = export_ris(refs)
        media_type = "application/x-research-info-systems; charset=utf-8"
        filename = "citevault-export.ris"
    else:
        body = export_csl_json(refs)
        media_type = "application/json; charset=utf-8"
        filename = "citevault-export.json"

    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
