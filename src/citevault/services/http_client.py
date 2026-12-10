"""Polite async HTTP client with SQLite response caching, per-host rate limiting, and 429/5xx retries."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from citevault.config import CiteVaultConfig

CACHE_SCHEMA = """
CREATE TABLE IF NOT EXISTS http_cache (
    cache_key TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    headers_json TEXT NOT NULL,
    body BLOB NOT NULL,
    fetched_at REAL NOT NULL
);
"""

# Minimum seconds between requests to the same host
DEFAULT_HOST_MIN_INTERVAL: dict[str, float] = {
    "api.semanticscholar.org": 1.1,
    "eutils.ncbi.nlm.nih.gov": 0.35,
    "export.arxiv.org": 1.0,
    "api.unpaywall.org": 0.15,
    "api.crossref.org": 0.1,
    "api.openalex.org": 0.1,
    "www.ebi.ac.uk": 0.15,
}


@dataclass
class CachedResponse:
    status_code: int
    headers: dict[str, str]
    content: bytes
    from_cache: bool = False

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.text)


class PoliteHttpClient:
    """Polite async HTTP client with SQLite response caching, per-host rate limits, and 429/5xx retries."""

    def __init__(
        self,
        cfg: CiteVaultConfig,
        *,
        max_retries: int = 3,
        backoff_base: float = 0.5,
        timeout: float = 20.0,
        rate_limit_enabled: bool = True,
    ) -> None:
        self.cfg = cfg
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.timeout = timeout
        self.rate_limit_enabled = rate_limit_enabled
        self._last_request_by_host: dict[str, float] = {}
        self._client: httpx.AsyncClient | None = None
        self._conn: sqlite3.Connection | None = None

    async def __aenter__(self) -> PoliteHttpClient:
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.cfg.http_cache_path))
        self._conn.execute(CACHE_SCHEMA)
        self._conn.commit()
        self._client = httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=True,
            headers={"User-Agent": self.cfg.user_agent},
        )
        return self

    async def __aexit__(self, *args: Any) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _cache_key(self, url: str, params: dict[str, Any] | None) -> str:
        raw = url + "|" + json.dumps(params or {}, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _cache_get(self, key: str, ttl_seconds: float) -> CachedResponse | None:
        if self._conn is None or ttl_seconds <= 0:
            return None
        row = self._conn.execute(
            "SELECT status_code, headers_json, body, fetched_at FROM http_cache WHERE cache_key = ?",
            (key,),
        ).fetchone()
        if not row:
            return None
        if time.time() - row[3] > ttl_seconds:
            return None
        return CachedResponse(
            status_code=row[0],
            headers=json.loads(row[1]),
            content=row[2],
            from_cache=True,
        )

    def _cache_put(self, key: str, url: str, resp: CachedResponse) -> None:
        if self._conn is None:
            return
        self._conn.execute(
            """
            INSERT OR REPLACE INTO http_cache (cache_key, url, status_code, headers_json, body, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                key,
                url,
                resp.status_code,
                json.dumps(resp.headers),
                resp.content,
                time.time(),
            ),
        )
        self._conn.commit()

    async def _throttle(self, url: str) -> None:
        if not self.rate_limit_enabled:
            return
        host = urlparse(url).netloc.lower()
        min_interval = DEFAULT_HOST_MIN_INTERVAL.get(host, 0.05)
        now = time.monotonic()
        last = self._last_request_by_host.get(host)
        if last is not None:
            wait = min_interval - (now - last)
            if wait > 0:
                await asyncio.sleep(wait)
        self._last_request_by_host[host] = time.monotonic()

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        use_cache: bool = True,
        ttl_days: int | None = None,
    ) -> CachedResponse:
        assert self._client is not None, "PoliteHttpClient must be used as an async context manager"
        ttl_sec = (ttl_days if ttl_days is not None else self.cfg.cache_ttl_days) * 86400.0
        key = self._cache_key(url, params)
        if use_cache:
            cached = self._cache_get(key, ttl_sec)
            if cached is not None:
                return cached

        attempt = 0
        while True:
            await self._throttle(url)
            try:
                r = await self._client.get(url, params=params, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt >= self.max_retries:
                    raise
                await asyncio.sleep(self.backoff_base * (2**attempt))
                attempt += 1
                continue

            if r.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                retry_after = r.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    delay = min(float(retry_after), 15.0)
                else:
                    delay = self.backoff_base * (2**attempt)
                await asyncio.sleep(delay)
                attempt += 1
                continue

            resp = CachedResponse(
                status_code=r.status_code,
                headers={k.lower(): v for k, v in r.headers.items()},
                content=r.content,
                from_cache=False,
            )
            if use_cache and r.status_code in (200, 404):
                self._cache_put(key, url, resp)
            return resp
