"""SHA-256 content-addressed file store and configurable human-readable filename exporter."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from citevault.config import CiteVaultConfig
from citevault.models import STOPWORDS, PaperRecord


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def camel_topic(title: str, max_words: int = 3) -> str:
    norm = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode("ascii")
    tokens = re.findall(r"[A-Za-z0-9]+", norm)
    chosen: list[str] = []
    for t in tokens:
        if t.lower() in STOPWORDS and len(chosen) > 0:
            continue
        if t.lower() in STOPWORDS and len(tokens) > max_words:
            continue
        chosen.append(t[0].upper() + t[1:].lower() if len(t) > 1 else t.upper())
        if len(chosen) >= max_words:
            break
    return "".join(chosen) or "Paper"


def render_filename_stem(record: PaperRecord, template: str = "{year}_{author}_{topic}") -> str:
    year = str(record.year) if record.year else "ND"
    author = record.authors[0].surname_ascii() if record.authors else "Anon"
    topic = camel_topic(record.title, max_words=3)
    raw = template.format(
        year=year,
        author=author,
        topic=topic,
        cite_key=record.cite_key,
    )
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw).strip("_")
    return safe or record.cite_key


@dataclass
class ExportedFilePlan:
    cite_key: str
    sha256: str
    source_path: Path
    dest_path: Path
    exists_already: bool


class BlobStore:
    """Content-addressed file store keyed by SHA-256 (never renames blobs)."""

    def __init__(self, cfg: CiteVaultConfig) -> None:
        self.cfg = cfg

    def blob_path(self, digest: str, ext: str = ".pdf") -> Path:
        h = digest.lower().strip()
        suffix = ext if ext.startswith(".") else f".{ext}"
        return self.cfg.files_dir / h[:2] / h[2:4] / f"{h}{suffix}"

    def put_bytes(self, data: bytes, ext: str = ".pdf") -> tuple[str, Path, bool]:
        """Store bytes by SHA-256. Returns (sha256, path, created_new)."""
        digest = sha256_bytes(data)
        target = self.blob_path(digest, ext=ext)
        if target.is_file():
            return digest, target, False
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
        return digest, target, True

    def put_file(self, src: Path, ext: str | None = None) -> tuple[str, Path, bool]:
        chosen_ext = ext or src.suffix or ".pdf"
        return self.put_bytes(src.read_bytes(), ext=chosen_ext)

    def get_path(self, digest: str, ext: str = ".pdf") -> Path | None:
        p = self.blob_path(digest, ext=ext)
        return p if p.is_file() else None

    def plan_named_export(
        self,
        records: list[PaperRecord],
        out_dir: Path,
        template: str | None = None,
    ) -> list[ExportedFilePlan]:
        tpl = template or self.cfg.filename_template
        used_names: dict[str, int] = {}
        plans: list[ExportedFilePlan] = []

        for rec in sorted(records, key=lambda r: r.cite_key):
            for f in rec.files:
                ext = Path(f.original_name).suffix or ".pdf"
                src = self.get_path(f.sha256, ext=ext)
                if not src:
                    continue
                stem = render_filename_stem(rec, template=tpl)
                count = used_names.get(stem, 0)
                used_names[stem] = count + 1
                final_stem = stem if count == 0 else f"{stem}_{chr(ord('a') + count - 1)}"
                dest = out_dir / f"{final_stem}{ext}"
                plans.append(
                    ExportedFilePlan(
                        cite_key=rec.cite_key,
                        sha256=f.sha256,
                        source_path=src,
                        dest_path=dest,
                        exists_already=dest.exists() or dest.is_symlink(),
                    )
                )
        return plans

    def execute_named_export(
        self,
        plans: list[ExportedFilePlan],
        symlink: bool = False,
        overwrite: bool = False,
    ) -> int:
        written = 0
        for p in plans:
            p.dest_path.parent.mkdir(parents=True, exist_ok=True)
            if p.dest_path.exists() or p.dest_path.is_symlink():
                if not overwrite:
                    continue
                p.dest_path.unlink()
            if symlink:
                os.symlink(p.source_path, p.dest_path)
            else:
                shutil.copy2(p.source_path, p.dest_path)
            written += 1
        return written
