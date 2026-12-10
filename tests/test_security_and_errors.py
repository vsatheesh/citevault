from __future__ import annotations

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from citevault.config import CiteVaultConfig
from citevault.models import PaperRecord
from citevault.services.http_client import PoliteHttpClient
from citevault.services.oa_resolver import resolve_and_fetch_oa
from citevault.storage.blob_store import BlobStore
from citevault.web.app import app
from conftest import make_valid_paper_pdf


def test_localhost_guard_blocks_dns_rebinding_and_missing_host(temp_lib: CiteVaultConfig) -> None:
    # Default TestClient uses Host: testserver -> MUST be rejected (not in production allowlist)
    default_client = TestClient(app)
    assert default_client.get("/api/health").status_code == 403

    # DNS rebinding Host header -> rejected on both read and write routes
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.get("/api/health", headers={"Host": "evil.example:8420"}).status_code == 403
    assert (
        client.delete("/api/references/foo", headers={"Host": "evil.example:8420"}).status_code
        == 403
    )
    assert client.get("/api/health", headers={"Host": ""}).status_code == 403

    # Legitimate localhost & 127.0.0.1 succeed
    assert client.get("/api/health", headers={"Host": "127.0.0.1:8420"}).status_code == 200
    assert client.get("/api/health", headers={"Host": "localhost:8420"}).status_code == 200


def test_localhost_guard_blocks_cross_site_and_null_origin_writes(
    temp_lib: CiteVaultConfig,
) -> None:
    client = TestClient(app, base_url="http://127.0.0.1")
    pdf_bytes = make_valid_paper_pdf("Plant GWAS Security Test Paper", extra_words=900)

    # 1. Cross-site Origin on multipart form POST -> 403
    r_evil = client.post(
        "/api/import/pdf",
        headers={"Origin": "https://evil.example"},
        files={"file": ("evil.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_evil.status_code == 403

    # 2. Sandboxed iframe Origin: null -> 403
    r_null = client.post(
        "/api/import/pdf",
        headers={"Origin": "null"},
        files={"file": ("iframe.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_null.status_code == 403

    # 3. Sec-Fetch-Site: cross-site (even without Origin) -> 403
    r_sfs = client.post(
        "/api/import/pdf",
        headers={"Sec-Fetch-Site": "cross-site"},
        files={"file": ("sfs.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_sfs.status_code == 403

    # 4. Legitimate local dev Origin (localhost:5173) -> allowed
    r_ok = client.post(
        "/api/import/pdf",
        headers={"Origin": "http://localhost:5173"},
        files={"file": ("ok.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_ok.status_code == 201


def test_pdf_import_surfaces_warning_on_doi_lookup_failure(temp_lib: CiteVaultConfig) -> None:
    client = TestClient(app, base_url="http://127.0.0.1")
    pdf_bytes = make_valid_paper_pdf(
        "Genome Editing in Crops DOI: 10.1038/s41467-025-99999-9", extra_words=900
    )

    with respx.mock(assert_all_called=False) as mock:
        mock.route().mock(return_value=httpx.Response(503))
        resp = client.post(
            "/api/import/pdf",
            files={"file": ("fallback.pdf", pdf_bytes, "application/pdf")},
        )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["used_stub_fallback"] is True
    assert len(body["warnings"]) >= 1
    assert any("10.1038/s41467-025-99999-9" in w and "fell back" in w for w in body["warnings"])


@pytest.mark.asyncio
async def test_oa_resolver_records_network_errors_in_access_notes(
    temp_lib: CiteVaultConfig,
) -> None:
    rec = PaperRecord(
        cite_key="neterr2025test",
        title="Network Error Visibility Test",
        year=2025,
        doi="10.1000/neterr",
    )
    blobs = BlobStore(temp_lib)

    with respx.mock(assert_all_called=False) as mock:
        mock.route().mock(side_effect=httpx.ConnectError("simulated network outage"))
        async with PoliteHttpClient(
            temp_lib, max_retries=0, rate_limit_enabled=False, backoff_base=0.01
        ) as client:
            outcome = await resolve_and_fetch_oa(rec, client, temp_lib, blobs, download=True)

    assert outcome.status == "no-open-copy-found"
    assert rec.access.notes is not None
    assert "Errors:" in rec.access.notes
    assert "simulated network outage" in rec.access.notes
