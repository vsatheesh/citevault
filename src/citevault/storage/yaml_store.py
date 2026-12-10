"""Deterministic git-friendly YAML record store, Markdown notes manager, and library initializer."""

from __future__ import annotations

from pathlib import Path

import yaml

from citevault.config import CiteVaultConfig
from citevault.models import PaperRecord

DEFAULT_LIBRARY_TOML = """# CiteVault library configuration (safe to commit to git)
# Put private settings like contact_email or API keys in ~/.config/citevault/config.toml
# or set CITEVAULT_EMAIL / S2_API_KEY environment variables.

filename_template = "{year}_{author}_{topic}"
cache_ttl_days = 7

[pdf_validation]
min_pages = 2
min_words = 800
min_title_match = 0.45

# Optional: customize comparison table columns for your domain (e.g., biology or pipelines):
# [[compare.columns]]
# key = "cite_key"
# label = "Cite Key"
# [[compare.columns]]
# key = "custom.species"
# label = "Species"
# [[compare.columns]]
# key = "custom.extra.cenh3_modification"
# label = "CENH3 Modification"
"""

DEFAULT_LIBRARY_GITIGNORE = """# Binary PDFs (sync with Syncthing / rclone, never commit to git)
files/

# Disposable SQLite search index and HTTP response cache
.citevault/
"""


class _CleanYamlDumper(yaml.SafeDumper):
    pass


def _str_representer(dumper: yaml.SafeDumper, data: str) -> yaml.ScalarNode:
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_CleanYamlDumper.add_representer(str, _str_representer)


def init_library(lib_path: Path) -> Path:
    root = lib_path.expanduser().resolve()
    (root / "records").mkdir(parents=True, exist_ok=True)
    (root / "notes").mkdir(parents=True, exist_ok=True)
    (root / "files" / "sha256").mkdir(parents=True, exist_ok=True)
    (root / ".citevault").mkdir(parents=True, exist_ok=True)

    toml_path = root / "citevault.toml"
    if not toml_path.exists():
        toml_path.write_text(DEFAULT_LIBRARY_TOML, encoding="utf-8")

    gitignore_path = root / ".gitignore"
    if not gitignore_path.exists():
        gitignore_path.write_text(DEFAULT_LIBRARY_GITIGNORE, encoding="utf-8")

    return root


class YamlStore:
    def __init__(self, cfg: CiteVaultConfig) -> None:
        self.cfg = cfg

    def record_path(self, cite_key: str) -> Path:
        return self.cfg.records_dir / f"{cite_key}.yaml"

    def note_path(self, cite_key: str) -> Path:
        return self.cfg.notes_dir / f"{cite_key}.md"

    def exists(self, cite_key: str) -> bool:
        return self.record_path(cite_key).is_file()

    def list_keys(self) -> list[str]:
        if not self.cfg.records_dir.is_dir():
            return []
        return sorted(p.stem for p in self.cfg.records_dir.glob("*.yaml"))

    def load(self, cite_key: str) -> PaperRecord | None:
        path = self.record_path(cite_key)
        if not path.is_file():
            return None
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        return PaperRecord.model_validate(raw)

    def load_all(self) -> list[PaperRecord]:
        records: list[PaperRecord] = []
        for key in self.list_keys():
            rec = self.load(key)
            if rec is not None:
                records.append(rec)
        return records

    def save(self, record: PaperRecord) -> Path:
        self.cfg.records_dir.mkdir(parents=True, exist_ok=True)
        path = self.record_path(record.cite_key)
        tmp = path.with_suffix(".yaml.tmp")
        text = yaml.dump(
            record.to_yaml_dict(),
            Dumper=_CleanYamlDumper,
            sort_keys=False,
            allow_unicode=True,
            width=100,
        )
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
        return path

    def delete(self, cite_key: str) -> bool:
        path = self.record_path(cite_key)
        if not path.is_file():
            return False
        path.unlink()
        return True

    def read_note(self, cite_key: str) -> str:
        path = self.note_path(cite_key)
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8")

    def write_note(self, cite_key: str, content: str) -> Path:
        self.cfg.notes_dir.mkdir(parents=True, exist_ok=True)
        path = self.note_path(cite_key)
        path.write_text(content, encoding="utf-8")
        return path
