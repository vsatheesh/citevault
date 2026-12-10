"""Pure ASGI localhost guard middleware preventing DNS rebinding and cross-site form POST CSRF."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlparse

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _parse_host_header(raw_host: str) -> str | None:
    """Extract normalized lowercase hostname from an HTTP Host header (stripping port)."""
    s = raw_host.strip()
    if not s:
        return None
    # Reject whitespace or path/userinfo tricks
    if any(ch in s for ch in (" ", "\t", "/", "@", "\\")):
        return None
    parsed = urlparse(f"http://{s}")
    if not parsed.hostname:
        return None
    return parsed.hostname.lower()


def _parse_origin_host(raw_origin: str) -> str | None:
    """Extract normalized lowercase hostname from an Origin header. Returns None for 'null' or invalid."""
    s = raw_origin.strip()
    if not s or s.lower() == "null":
        return None
    parsed = urlparse(s)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    return parsed.hostname.lower()


async def _send_forbidden(send: Any, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": 403,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class LocalhostGuardMiddleware:
    """Pure ASGI middleware closing localhost DNS rebinding and cross-site form POST CSRF."""

    def __init__(self, app: Any, *, extra_allowed_hosts: set[str] | None = None) -> None:
        self.app = app
        self.allowed_hosts = LOCAL_HOSTS | {h.lower() for h in (extra_allowed_hosts or set())}

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }

        # 1. Host header check on ALL HTTP requests (blocks DNS rebinding)
        raw_host = headers.get("host", "")
        host = _parse_host_header(raw_host)
        if host is None or host not in self.allowed_hosts:
            await _send_forbidden(send, f"Forbidden Host header: '{raw_host}'")
            return

        # 2. Origin & Sec-Fetch-Site check on ALL state-changing methods (blocks cross-site form POSTs)
        method = str(scope.get("method", "GET")).upper()
        if method not in SAFE_METHODS:
            if "origin" in headers:
                origin_host = _parse_origin_host(headers["origin"])
                if origin_host is None or origin_host not in self.allowed_hosts:
                    await _send_forbidden(send, f"Forbidden Origin header: '{headers['origin']}'")
                    return

            fetch_site = headers.get("sec-fetch-site", "").strip().lower()
            if fetch_site == "cross-site":
                await _send_forbidden(send, "Forbidden cross-site write request")
                return

        await self.app(scope, receive, send)
