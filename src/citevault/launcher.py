"""Standalone desktop/Windows launcher that picks a free localhost port and opens CiteVault in the browser."""

from __future__ import annotations

import argparse
import logging
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from citevault import __version__
from citevault.config import resolve_app_library_path
from citevault.storage.yaml_store import init_library
from citevault.web.app import app

logger = logging.getLogger(__name__)


def _ensure_stdio_for_gui_bundle(lib_path: Path) -> None:
    """Redirect stdout/stderr to a log file when launched as a console-less macOS .app bundle."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    log_dir = lib_path / ".citevault"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = (log_dir / "citevault.log").open("a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = log_file
    if sys.stderr is None:
        sys.stderr = log_file


def find_free_port(host: str = "127.0.0.1", start: int = 8420, end: int = 8499) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def _open_browser_when_ready(url: str) -> None:
    time.sleep(1.0)
    try:
        webbrowser.open(url)
    except (webbrowser.Error, OSError) as exc:
        logger.warning("Could not auto-open browser at %s: %s", url, exc)


def main() -> None:
    parser = argparse.ArgumentParser(prog="CiteVault", description="Launch the local CiteVault app.")
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    parser.add_argument("--lib", type=Path, default=None, help="Path to CiteVault library folder")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8420)
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    if args.version:
        print(f"CiteVault {__version__}")
        return

    lib_path = resolve_app_library_path(args.lib)
    if not (lib_path / "records").is_dir():
        init_library(lib_path)
    _ensure_stdio_for_gui_bundle(lib_path)
    os.environ["CITEVAULT_LIB"] = str(lib_path)

    port = find_free_port(args.host, start=args.port)
    url = f"http://{args.host}:{port}"

    print("=" * 60)
    print(f"  CiteVault {__version__}")
    print(f"  App URL : {url}")
    print(f"  Library : {lib_path}")
    print("  Close this window (or press Ctrl+C) to stop CiteVault.")
    print("=" * 60, flush=True)

    if not args.no_browser:
        threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()

    # Disable uvicorn's TTY-detecting log_config when running inside a console-less .app bundle
    use_default_log_cfg = sys.stderr is not None and hasattr(sys.stderr, "isatty") and sys.stderr.isatty()
    uvicorn.run(
        app,
        host=args.host,
        port=port,
        log_level="warning",
        **({} if use_default_log_cfg else {"log_config": None}),
    )


if __name__ == "__main__":
    main()
