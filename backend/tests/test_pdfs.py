from __future__ import annotations

import io
from pathlib import Path

import httpx
import respx
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.config import get_pdfs_dir


def _make_pdf_bytes(
    text: str,
    title: str | None = None,
    author: str | None = None,
) -> bytes:
    """Create a minimal valid single-page PDF with real extractable text."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)

    # Register Helvetica Type1 font on the page
    font_dict = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font_dict)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )

    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)

    meta: dict[str, str] = {}
    if title:
        meta["/Title"] = title
    if author:
        meta["/Author"] = author
    if meta:
        writer.add_metadata(meta)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_attach_serve_fts_and_delete_pdf(client: TestClient) -> None:
    ref_resp = client.post(
        "/api/references",
        json={"title": "CRISPR Genome Editing", "year": 2020},
    )
    assert ref_resp.status_code == 201
    ref_id = ref_resp.json()["id"]

    pdf_bytes = _make_pdf_bytes("Cas9 ribonucleoprotein complex enables precise editing.")
    up_resp = client.post(
        f"/api/references/{ref_id}/attachments",
        files={"file": ("crispr.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_resp.status_code == 201
    att = up_resp.json()
    assert att["filename"] == "crispr.pdf"
    assert att["size_bytes"] == len(pdf_bytes)

    # Serve inline
    serve_resp = client.get(f"/api/attachments/{att['id']}/file")
    assert serve_resp.status_code == 200
    assert serve_resp.headers["content-type"] == "application/pdf"
    assert "inline" in serve_resp.headers["content-disposition"]
    assert serve_resp.content == pdf_bytes

    # Full-text search finds phrase inside the PDF
    search_resp = client.get("/api/references", params={"q": "ribonucleoprotein"})
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert len(search_resp.json()["items"][0]["attachments"]) == 1

    # Delete attachment removes file from disk
    stored_path = Path(get_pdfs_dir()) / f"{att['id']}.pdf"
    assert stored_path.is_file()
    del_resp = client.delete(f"/api/attachments/{att['id']}")
    assert del_resp.status_code == 200
    assert not stored_path.is_file()


def test_import_pdf_with_doi_enrichment(client: TestClient) -> None:
    pdf_bytes = _make_pdf_bytes(
        "Published in Nature. DOI: 10.1038/nature14539 Deep learning review.",
        title="Fallback Title",
    )
    with respx.mock(assert_all_called=False) as mock:
        mock.get("https://api.crossref.org/works/10.1038/nature14539").mock(
            return_value=httpx.Response(
                200,
                json={
                    "message": {
                        "type": "journal-article",
                        "title": ["Deep learning"],
                        "author": [{"given": "Yann", "family": "LeCun"}],
                        "container-title": ["Nature"],
                        "issued": {"date-parts": [[2015]]},
                        "DOI": "10.1038/nature14539",
                    }
                },
            )
        )
        resp = client.post(
            "/api/import/pdf",
            files={"file": ("lecun2015.pdf", pdf_bytes, "application/pdf")},
            data={"tag_names": "ml, review"},
        )
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "Deep learning"
    assert body["doi"] == "10.1038/nature14539"
    assert len(body["attachments"]) == 1
    assert body["attachments"][0]["filename"] == "lecun2015.pdf"
    assert {t["name"] for t in body["tags"]} == {"ml", "review"}


def test_import_pdf_fallback_metadata(client: TestClient) -> None:
    pdf_bytes = _make_pdf_bytes(
        "An unpublished lab protocol with no DOI.",
        title="Lab Protocol for RNA Extraction",
        author="Ada Lovelace",
    )
    resp = client.post(
        "/api/import/pdf",
        files={"file": ("protocol.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "Lab Protocol for RNA Extraction"
    assert body["authors"][0]["family"] == "Lovelace"
    assert len(body["attachments"]) == 1
