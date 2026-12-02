from __future__ import annotations

from pathlib import Path

import httpx
import respx
from typer.testing import CliRunner

from citevault.cli import app
from citevault.config import CiteVaultConfig
from citevault.models import Author, CustomFields, PaperRecord, VerificationEntry
from citevault.storage.yaml_store import YamlStore

runner = CliRunner()


def test_cli_init_add_compare_export(tmp_path: Path, monkeypatch) -> None:
    lib = tmp_path / "gwas_lib"
    monkeypatch.setenv("CITEVAULT_EMAIL", "test@example.edu")

    res_init = runner.invoke(app, ["init", str(lib)])
    assert res_init.exit_code == 0
    assert (lib / "records").is_dir()
    assert (lib / ".gitignore").is_file()

    # Mock Crossref add
    with respx.mock(assert_all_called=False) as mock:
        mock.get("https://api.crossref.org/works/10.1038/nature14539").mock(
            return_value=httpx.Response(
                200,
                json={
                    "message": {
                        "type": "journal-article",
                        "title": ["Deep learning"],
                        "author": [{"given": "Yann", "family": "LeCun"}],
                        "container-title": ["Nature"],
                        "issued": {"date-parts": [[2015]]},
                        "DOI": "10.1038/nature14539",
                    }
                },
            )
        )
        mock.route().mock(return_value=httpx.Response(404))
        res_add = runner.invoke(
            app,
            [
                "add",
                "10.1038/nature14539",
                "--lib",
                str(lib),
                "--tag",
                "ml",
                "--area",
                "gwas",
                "--label",
                "Review",
            ],
        )
    assert res_add.exit_code == 0, res_add.output
    assert (lib / "records" / "lecun2015deep.yaml").is_file()

    # Export BibTeX & comparison markdown
    res_bib = runner.invoke(app, ["export", "--format", "bibtex", "--lib", str(lib)])
    assert res_bib.exit_code == 0
    assert "@article{lecun2015deep," in res_bib.output

    res_cmp = runner.invoke(app, ["compare", "--format", "md", "--lib", str(lib)])
    assert res_cmp.exit_code == 0
    assert "| lecun2015deep |" in res_cmp.output


def test_lint_ci_fails_on_retracted_duplicate_and_strict_unverified(
    temp_lib: CiteVaultConfig,
) -> None:
    store = YamlStore(temp_lib)

    r1 = PaperRecord(
        cite_key="smith2020bad",
        title="Retracted GWAS Pipeline",
        authors=[Author(family="Smith", given="Jane")],
        year=2020,
        doi="10.1000/retracted",
        custom=CustomFields(label="Pipeline", contribution="LLM summary"),
        verification={"contribution": VerificationEntry(source="llm", checked_against_abstract=False)},
    )
    r2 = PaperRecord(
        cite_key="smith2020dup",
        title="Duplicate DOI Entry",
        year=2020,
        doi="10.1000/retracted",
    )
    store.save(r1)
    store.save(r2)

    with respx.mock() as mock:
        mock.get("https://api.crossref.org/works/10.1000/retracted").mock(
            return_value=httpx.Response(
                200,
                json={
                    "message": {
                        "DOI": "10.1000/retracted",
                        "title": ["Retracted GWAS Pipeline"],
                        "updated-by": [
                            {"type": "retraction", "DOI": "10.1000/retraction-notice"}
                        ],
                    }
                },
            )
        )
        res = runner.invoke(app, ["lint", "--strict", "--format", "json", "--lib", str(temp_lib.library_path)])

    assert res.exit_code == 1
    assert "DUPLICATE_DOI" in res.output
    assert "RETRACTED_PAPER" in res.output
    assert "UNVERIFIED_FIELD" in res.output


def test_configurable_compare_columns_and_citation_hygiene(
    temp_lib: CiteVaultConfig,
) -> None:
    # Configure biology-specific comparison columns in citevault.toml
    toml_path = temp_lib.library_path / "citevault.toml"
    toml_path.write_text(
        toml_path.read_text(encoding="utf-8")
        + """
[[compare.columns]]
key = "cite_key"
label = "Cite Key"

[[compare.columns]]
key = "custom.species"
label = "Species"

[[compare.columns]]
key = "custom.extra.cenh3_modification"
label = "CENH3 Modification"

[[compare.columns]]
key = "custom.extra.hir_percent"
label = "Haploid Induction Rate"
""",
        encoding="utf-8",
    )

    store = YamlStore(temp_lib)
    rec = PaperRecord(
        cite_key="ravi2010haploid",
        title="HAPLOID PLANTS PRODUCED BY CENTROMERE-MEDIATED GENOME ELIMINATION",
        authors=[],
        year=2010,
        doi="10.1038/nature08842",
        custom=CustomFields(
            species=["Arabidopsis thaliana"],
            extra={
                "cenh3_modification": "GFP-tailswap",
                "hir_percent": "25-45%",
            },
        ),
    )
    # Mark journal as user-locked empty/custom to test protection during verify
    rec.set_provenance(["journal"], "user")
    store.save(rec)

    # 1. Custom compare columns render in Markdown
    cmp_res = runner.invoke(app, ["compare", "--format", "md", "--lib", str(temp_lib.library_path)])
    assert cmp_res.exit_code == 0, cmp_res.output
    assert "| Cite Key | Species | CENH3 Modification | Haploid Induction Rate |" in cmp_res.output
    assert "| ravi2010haploid | Arabidopsis thaliana | GFP-tailswap | 25-45% |" in cmp_res.output

    # 2. Citation-hygiene warnings catch ALL_CAPS_TITLE, MISSING_AUTHORS, MISSING_BIBLIO_FIELDS
    lint_res = runner.invoke(
        app, ["lint", "--offline", "--format", "json", "--lib", str(temp_lib.library_path)]
    )
    assert lint_res.exit_code == 0
    assert "ALL_CAPS_TITLE" in lint_res.output
    assert "MISSING_AUTHORS" in lint_res.output
    assert "MISSING_BIBLIO_FIELDS" in lint_res.output

    # 3. Verify respects `source: user` lock on `journal`, while backfilling unlocked `volume` & `pages`
    with respx.mock() as mock:
        mock.get("https://api.crossref.org/works/10.1038/nature08842").mock(
            return_value=httpx.Response(
                200,
                json={
                    "message": {
                        "DOI": "10.1038/nature08842",
                        "title": ["Haploid plants produced by centromere-mediated genome elimination"],
                        "container-title": ["Nature"],
                        "volume": "464",
                        "page": "615-618",
                    }
                },
            )
        )
        ver_res = runner.invoke(app, ["verify", "ravi2010haploid", "--lib", str(temp_lib.library_path)])
    assert ver_res.exit_code == 0, ver_res.output
    updated = store.load("ravi2010haploid")
    assert updated is not None
    assert updated.journal is None  # Protected by source: user
    assert updated.volume == "464"  # Backfilled from Crossref
    assert updated.pages == "615-618"
    assert updated.provenance["volume"].source == "crossref"
