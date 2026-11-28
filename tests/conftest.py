from __future__ import annotations

import io
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from citevault.config import CiteVaultConfig, load_config
from citevault.storage.yaml_store import init_library


def make_pdf_bytes(
    pages_text: list[str],
    title: str | None = None,
    author: str | None = None,
) -> bytes:
    """Build a valid multi-page PDF with real extractable text."""
    writer = PdfWriter()
    for text in pages_text:
        page = writer.add_blank_page(width=612, height=792)
        font_dict = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        font_ref = writer._add_object(font_dict)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
        )
        # Split into lines so long text extracts cleanly
        words = text.split()
        lines = [" ".join(words[i : i + 12]) for i in range(0, len(words), 12)] or [""]
        ops = ["BT /F1 10 Tf 50 750 Td 12 TL"]
        for line in lines[:55]:
            esc = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.append(f"({esc}) Tj T*")
        ops.append("ET")
        stream = DecodedStreamObject()
        stream.set_data("\n".join(ops).encode("latin-1", errors="ignore"))
        page[NameObject("/Contents")] = writer._add_object(stream)

    meta: dict[str, str] = {}
    if title:
        meta["/Title"] = title
    if author:
        meta["/Author"] = author
    if meta:
        writer.add_metadata(meta)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def make_valid_paper_pdf(title: str, extra_words: int = 900) -> bytes:
    filler = " ".join(f"genomics{i}" for i in range(extra_words // 2))
    filler2 = " ".join(f"pipeline{i}" for i in range(extra_words // 2))
    return make_pdf_bytes(
        [f"{title}. Abstract and introduction. {filler}", f"Methods and results. {filler2}"],
        title=title,
    )


@pytest.fixture()
def temp_lib(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CiteVaultConfig:
    lib_root = init_library(tmp_path / "my_lib")
    monkeypatch.setenv("CITEVAULT_EMAIL", "researcher@example.edu")
    monkeypatch.setenv("CITEVAULT_LIB", str(lib_root))
    return load_config(lib_root)
