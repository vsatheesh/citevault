from __future__ import annotations

from citevault.config import PdfValidationConfig
from citevault.services.pdf_validator import validate_pdf_bytes
from conftest import make_pdf_bytes, make_valid_paper_pdf


def test_valid_pdf_passes() -> None:
    title = "Genome-Wide Association Studies in Crop Plants"
    data = make_valid_paper_pdf(title, extra_words=900)
    report = validate_pdf_bytes(data, title, PdfValidationConfig())
    assert report.valid is True
    assert report.pages == 2
    assert report.word_count >= 800
    assert report.title_match_score >= 0.8


def test_single_page_figure_pdf_rejected() -> None:
    title = "Genome-Wide Association Studies in Crop Plants"
    long_text = f"{title} " + " ".join(f"word{i}" for i in range(900))
    data = make_pdf_bytes([long_text])
    report = validate_pdf_bytes(data, title, PdfValidationConfig())
    assert report.valid is False
    assert any("page_count" in r for r in report.reasons)


def test_abstract_only_stub_rejected() -> None:
    title = "Genome-Wide Association Studies in Crop Plants"
    stub = f"{title}. " + " ".join(f"abstract{i}" for i in range(200))
    data = make_pdf_bytes([stub, "Supplementary reference line only."])
    report = validate_pdf_bytes(data, title, PdfValidationConfig())
    assert report.valid is False
    assert any("word_count" in r for r in report.reasons)


def test_wrong_title_pdf_rejected() -> None:
    data = make_valid_paper_pdf("Completely Unrelated Astrophysics Monograph", extra_words=900)
    report = validate_pdf_bytes(data, "Plant GWAS Pipeline Comparison", PdfValidationConfig())
    assert report.valid is False
    assert any("title_match_score" in r for r in report.reasons)
