from __future__ import annotations

import httpx
import pytest
import respx

from citevault.config import CiteVaultConfig
from citevault.models import PaperRecord
from citevault.services.http_client import PoliteHttpClient
from citevault.services.oa_resolver import resolve_and_fetch_oa
from citevault.storage.blob_store import BlobStore
from conftest import make_pdf_bytes, make_valid_paper_pdf


@pytest.mark.asyncio
async def test_oa_version_doi_fallback_and_validation(temp_lib: CiteVaultConfig) -> None:
    rec = PaperRecord(
        cite_key="molder2021sustainable",
        title="Sustainable data analysis with Snakemake",
        year=2021,
        doi="10.12688/f1000research.29032.2",
        version_dois=["10.12688/f1000research.29032.3"],
    )
    valid_pdf = make_valid_paper_pdf(rec.title, extra_words=900)
    blobs = BlobStore(temp_lib)

    with respx.mock(assert_all_called=False) as mock:
        # Primary .2 DOI has no OA copy on Unpaywall
        mock.get("https://api.unpaywall.org/v2/10.12688/f1000research.29032.2").mock(
            return_value=httpx.Response(200, json={"is_oa": False})
        )
        # Version .3 DOI IS open access on Unpaywall!
        mock.get("https://api.unpaywall.org/v2/10.12688/f1000research.29032.3").mock(
            return_value=httpx.Response(
                200,
                json={
                    "is_oa": True,
                    "best_oa_location": {
                        "url_for_pdf": "https://f1000research.com/molder-v3.pdf",
                        "license": "cc-by",
                    },
                },
            )
        )
        mock.get("https://f1000research.com/molder-v3.pdf").mock(
            return_value=httpx.Response(200, content=valid_pdf)
        )
        # Other resolvers return 404/empty
        mock.route().mock(return_value=httpx.Response(404))

        async with PoliteHttpClient(temp_lib, rate_limit_enabled=False, backoff_base=0.01) as client:
            outcome = await resolve_and_fetch_oa(rec, client, temp_lib, blobs, download=True)

    assert outcome.status == "retrieved-pdf"
    assert rec.access.status == "retrieved-pdf"
    assert rec.access.source == "unpaywall"
    assert rec.access.license == "cc-by"
    assert len(rec.files) == 1
    assert rec.files[0].validated is True


@pytest.mark.asyncio
async def test_oa_rejects_stub_pdf_marks_free_not_downloaded(temp_lib: CiteVaultConfig) -> None:
    rec = PaperRecord(
        cite_key="stub2022paper",
        title="Plant Genomics Stub Test",
        year=2022,
        doi="10.1000/stub",
    )
    stub_pdf = make_pdf_bytes(["Plant Genomics Stub Test. Only 20 words here."])
    blobs = BlobStore(temp_lib)

    with respx.mock(assert_all_called=False) as mock:
        mock.get("https://api.unpaywall.org/v2/10.1000/stub").mock(
            return_value=httpx.Response(
                200,
                json={
                    "is_oa": True,
                    "best_oa_location": {"url_for_pdf": "https://example.org/stub.pdf"},
                },
            )
        )
        mock.get("https://example.org/stub.pdf").mock(
            return_value=httpx.Response(200, content=stub_pdf)
        )
        mock.route().mock(return_value=httpx.Response(404))

        async with PoliteHttpClient(temp_lib, rate_limit_enabled=False, backoff_base=0.01) as client:
            outcome = await resolve_and_fetch_oa(rec, client, temp_lib, blobs, download=True)

    assert outcome.status == "free-not-downloaded"
    assert rec.access.oa_url == "https://example.org/stub.pdf"
    assert len(rec.files) == 0


@pytest.mark.asyncio
async def test_polite_http_retry_429_and_cache(temp_lib: CiteVaultConfig) -> None:
    call_count = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"ok": True})

    with respx.mock() as mock:
        mock.get("https://api.crossref.org/works/10.1000/cached").mock(side_effect=handler)
        async with PoliteHttpClient(temp_lib, rate_limit_enabled=False, backoff_base=0.01) as client:
            r1 = await client.get("https://api.crossref.org/works/10.1000/cached")
            assert r1.status_code == 200
            assert r1.from_cache is False
            assert call_count == 2  # 1st was 429, 2nd succeeded

            # Second call hits SQLite cache (0 extra HTTP calls)
            r2 = await client.get("https://api.crossref.org/works/10.1000/cached")
            assert r2.status_code == 200
            assert r2.from_cache is True
            assert call_count == 2
