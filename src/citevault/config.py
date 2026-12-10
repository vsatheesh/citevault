"""Configuration loading for global user settings, per-library citevault.toml, and default paths."""

from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class PdfValidationConfig:
    min_pages: int = 2
    min_words: int = 800
    min_title_match: float = 0.45


@dataclass
class CompareColumn:
    key: str
    label: str


DEFAULT_COMPARE_COLUMNS: list[CompareColumn] = [
    CompareColumn("cite_key", "Cite Key"),
    CompareColumn("year", "Year"),
    CompareColumn("label", "Label"),
    CompareColumn("language_or_workflow", "Language / Workflow"),
    CompareColumn("plant_support", "Plant Support"),
    CompareColumn("data_type", "Input / Data Types"),
    CompareColumn("containers", "Containers"),
    CompareColumn("models", "Models"),
    CompareColumn("access", "Access"),
    CompareColumn("verified", "Abstract Checked"),
]


@dataclass
class CiteVaultConfig:
    library_path: Path
    contact_email: str | None = None
    semantic_scholar_api_key: str | None = None
    filename_template: str = "{year}_{author}_{topic}"
    cache_ttl_days: int = 7
    pdf_validation: PdfValidationConfig = field(default_factory=PdfValidationConfig)
    compare_columns: list[CompareColumn] = field(
        default_factory=lambda: list(DEFAULT_COMPARE_COLUMNS)
    )

    @property
    def records_dir(self) -> Path:
        return self.library_path / "records"

    @property
    def notes_dir(self) -> Path:
        return self.library_path / "notes"

    @property
    def files_dir(self) -> Path:
        return self.library_path / "files" / "sha256"

    @property
    def state_dir(self) -> Path:
        return self.library_path / ".citevault"

    @property
    def index_db_path(self) -> Path:
        return self.state_dir / "index.db"

    @property
    def http_cache_path(self) -> Path:
        return self.state_dir / "http_cache.db"

    @property
    def user_agent(self) -> str:
        if self.contact_email:
            return f"CiteVault/0.2 (mailto:{self.contact_email})"
        return "CiteVault/0.2 (local-first reference manager)"


def _read_toml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def find_library_root(explicit: Path | str | None = None) -> Path:
    if explicit is not None:
        return Path(explicit).expanduser().resolve()
    env_lib = os.environ.get("CITEVAULT_LIB")
    if env_lib:
        return Path(env_lib).expanduser().resolve()
    # Walk up from cwd looking for citevault.toml
    cur = Path.cwd().resolve()
    for parent in [cur, *cur.parents]:
        if (parent / "citevault.toml").is_file():
            return parent
    return cur


def resolve_app_library_path(
    explicit: Path | str | None = None,
    *,
    repo_root: Path | None = None,
) -> Path:
    """Single source of truth for resolving the Web UI / desktop launcher library path."""
    if explicit is not None:
        return Path(explicit).expanduser().resolve()
    env_lib = os.environ.get("CITEVAULT_LIB")
    if env_lib:
        return Path(env_lib).expanduser().resolve()
    if getattr(sys, "frozen", False):
        return Path.home() / "Documents" / "CiteVault"
    cur = find_library_root()
    if (cur / "citevault.toml").is_file():
        return cur
    if repo_root is not None:
        return repo_root / "library"
    return Path.home() / "Documents" / "CiteVault"


def load_config(library_path: Path | str | None = None) -> CiteVaultConfig:
    lib_root = find_library_root(library_path)
    global_cfg = _read_toml(Path.home() / ".config" / "citevault" / "config.toml")
    lib_cfg = _read_toml(lib_root / "citevault.toml")

    merged: dict[str, Any] = {**global_cfg, **lib_cfg}
    val_raw = {
        **(global_cfg.get("pdf_validation") or {}),
        **(lib_cfg.get("pdf_validation") or {}),
    }

    contact_email = (
        os.environ.get("CITEVAULT_EMAIL")
        or merged.get("contact_email")
        or None
    )
    s2_key = (
        os.environ.get("S2_API_KEY")
        or os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
        or merged.get("semantic_scholar_api_key")
        or None
    )

    raw_cols = (lib_cfg.get("compare") or {}).get("columns") or (
        global_cfg.get("compare") or {}
    ).get("columns")
    if isinstance(raw_cols, list) and raw_cols:
        compare_columns = [
            CompareColumn(key=str(c["key"]), label=str(c.get("label") or c["key"]))
            for c in raw_cols
            if isinstance(c, dict) and c.get("key")
        ]
    else:
        compare_columns = list(DEFAULT_COMPARE_COLUMNS)

    return CiteVaultConfig(
        library_path=lib_root,
        contact_email=contact_email,
        semantic_scholar_api_key=s2_key,
        filename_template=merged.get("filename_template", "{year}_{author}_{topic}"),
        cache_ttl_days=int(merged.get("cache_ttl_days", 7)),
        pdf_validation=PdfValidationConfig(
            min_pages=int(val_raw.get("min_pages", 2)),
            min_words=int(val_raw.get("min_words", 800)),
            min_title_match=float(val_raw.get("min_title_match", 0.45)),
        ),
        compare_columns=compare_columns,
    )
