from __future__ import annotations

import httpx
import respx
from fastapi.testclient import TestClient

from citevault.config import CiteVaultConfig
from citevault.web.app import app
from conftest import make_valid_paper_pdf


def test_unified_web_api_roundtrip(temp_lib: CiteVaultConfig) -> None:
    client = TestClient(app, base_url="http://127.0.0.1")

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # Create a reference via API -> writes records/<cite_key>.yaml + notes/<cite_key>.md
    create_resp = client.post(
        "/api/references",
        json={
            "title": "Sustainable data analysis with Snakemake",
            "authors": [{"family": "Mölder", "given": "Felix"}],
            "year": 2021,
            "journal": "F1000Research",
            "doi": "10.12688/f1000research.29032.2",
            "tags": ["workflow", "snakemake"],
            "custom": {
                "areas": ["workflow-management"],
                "label": "Tool",
                "language_or_workflow": "Python / Snakemake",
                "plant_support": "yes",
                "containers": ["docker", "singularity"],
                "must_read": True,
                "reading_status": "read",
                "contribution": "DAG workflow engine",
            },
            "notes": "# Notes\nGreat benchmark paper.",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    ck = created["cite_key"]
    assert ck == "molder2021sustainable"
    assert (temp_lib.records_dir / f"{ck}.yaml").is_file()
    assert (temp_lib.notes_dir / f"{ck}.md").is_file()
    assert created["_provenance"]["title"]["source"] == "user"

    # Attach validated PDF -> stored by SHA-256
    pdf_bytes = make_valid_paper_pdf("Sustainable data analysis with Snakemake", extra_words=900)
    up_resp = client.post(
        f"/api/references/{ck}/attachments",
        files={"file": ("snakemake.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_resp.status_code == 201
    sha = up_resp.json()["sha256"]
    assert up_resp.json()["validated"] is True

    # Serve PDF by SHA-256
    dl = client.get(f"/api/attachments/{sha}/file")
    assert dl.status_code == 200
    assert dl.content == pdf_bytes

    # Compare endpoint returns structured rows + Markdown
    cmp_resp = client.get("/api/compare")
    assert cmp_resp.status_code == 200
    assert len(cmp_resp.json()["rows"]) == 1
    assert "| molder2021sustainable |" in cmp_resp.json()["markdown"]

    # Verify DOI via mocked Crossref
    with respx.mock() as mock:
        mock.get("https://api.crossref.org/works/10.12688/f1000research.29032.2").mock(
            return_value=httpx.Response(
                200,
                json={"message": {"DOI": "10.12688/f1000research.29032.2", "title": ["Snakemake"]}},
            )
        )
        ver = client.post(f"/api/references/{ck}/verify")
    assert ver.status_code == 200
    assert ver.json()["record"]["quality"]["doi_verified"] is True

    # Export BibTeX and Comparison CSV
    bib = client.post("/api/export", json={"format": "bibtex"})
    assert bib.status_code == 200
    assert "@article{molder2021sustainable," in bib.text

    csv_exp = client.post("/api/export", json={"format": "compare-csv"})
    assert csv_exp.status_code == 200
    assert "molder2021sustainable" in csv_exp.text
