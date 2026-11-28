from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT_DIR / "data"


def get_data_dir() -> Path:
    env_dir = os.environ.get("CITEVAULT_DATA_DIR")
    path = Path(env_dir).expanduser().resolve() if env_dir else DEFAULT_DATA_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_db_path() -> Path:
    env_db = os.environ.get("CITEVAULT_DB_PATH")
    if env_db:
        p = Path(env_db).expanduser().resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    return get_data_dir() / "library.db"


def get_pdfs_dir() -> Path:
    env_pdfs = os.environ.get("CITEVAULT_PDFS_DIR")
    if env_pdfs:
        p = Path(env_pdfs).expanduser().resolve()
    elif os.environ.get("CITEVAULT_DB_PATH"):
        p = get_db_path().parent / "pdfs"
    else:
        p = get_data_dir() / "pdfs"
    p.mkdir(parents=True, exist_ok=True)
    return p


USER_AGENT = os.environ.get(
    "CITEVAULT_USER_AGENT",
    "CiteVault/0.1 (local-first reference manager; mailto:citevault@localhost)",
)
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"
