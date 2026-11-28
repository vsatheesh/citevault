from __future__ import annotations

from pathlib import Path

from citevault.config import CiteVaultConfig
from citevault.models import Author, CustomFields, FileEntry, PaperRecord, VerificationEntry
from citevault.storage.blob_store import BlobStore, render_filename_stem
from citevault.storage.index import SearchIndex
from citevault.storage.yaml_store import YamlStore


def test_yaml_roundtrip_provenance_and_reindex(temp_lib: CiteVaultConfig) -> None:
    store = YamlStore(temp_lib)
    index = SearchIndex(temp_lib)

    rec = PaperRecord(
        cite_key="molder2021sustainable",
        title="Sustainable data analysis with Snakemake",
        authors=[Author(family="Mölder", given="Felix")],
        year=2021,
        journal="F1000Research",
        doi="10.12688/f1000research.29032.2",
        version_dois=["10.12688/f1000research.29032.3"],
        tags=["workflow", "snakemake"],
        custom=CustomFields(
            areas=["workflow-management"],
            label="Tool",
            language_or_workflow="Python / Snakemake",
            plant_support="yes",
            containers=["docker", "singularity"],
            must_read=True,
            reading_status="read",
            contribution="Defines reproducible DAG workflows.",
        ),
        verification={
            "contribution": VerificationEntry(
                source="llm", checked_against_abstract=False
            )
        },
    )
    rec.set_provenance(["title", "doi"], "crossref")
    store.save(rec)
    store.write_note(rec.cite_key, "# Notes\nGreat benchmark for plantgwas orchestration.")

    # Reload from YAML and verify all structured & provenance fields survived
    loaded = store.load("molder2021sustainable")
    assert loaded is not None
    assert loaded.schema_version == 1
    assert loaded.provenance["doi"].source == "crossref"
    assert loaded.verification["contribution"].checked_against_abstract is False
    assert loaded.custom.containers == ["docker", "singularity"]

    # Delete index DB and rebuild purely from YAML + Markdown notes
    count = index.rebuild(store)
    assert count == 1
    assert len(index.search(store, q="plantgwas")) == 1
    assert len(index.search(store, unverified_only=True)) == 1
    assert len(index.search(store, area="workflow-management", must_read=True)) == 1


def test_sha256_blob_dedup_and_filename_template_export(
    temp_lib: CiteVaultConfig, tmp_path: Path
) -> None:
    store = YamlStore(temp_lib)
    blobs = BlobStore(temp_lib)

    pdf_bytes = b"%PDF-1.4\nfake content for hashing"
    h1, p1, created1 = blobs.put_bytes(pdf_bytes)
    h2, p2, created2 = blobs.put_bytes(pdf_bytes)
    assert h1 == h2
    assert p1 == p2
    assert created1 is True
    assert created2 is False

    r1 = PaperRecord(
        cite_key="molder2021sustainable",
        title="Sustainable data analysis with Snakemake",
        authors=[Author(family="Mölder", given="Felix")],
        year=2021,
        files=[FileEntry(sha256=h1, original_name="paper1.pdf", size_bytes=len(pdf_bytes))],
    )
    r2 = PaperRecord(
        cite_key="molder2021sustainablea",
        title="Sustainable data analysis with Snakemake",
        authors=[Author(family="Mölder", given="Felix")],
        year=2021,
        files=[FileEntry(sha256=h1, original_name="paper2.pdf", size_bytes=len(pdf_bytes))],
    )
    store.save(r1)
    store.save(r2)

    assert render_filename_stem(r1) == "2021_Molder_SustainableDataAnalysis"

    out_dir = tmp_path / "named_pdfs"
    plans = blobs.plan_named_export([r1, r2], out_dir=out_dir)
    assert len(plans) == 2
    assert plans[0].dest_path.name == "2021_Molder_SustainableDataAnalysis.pdf"
    assert plans[1].dest_path.name == "2021_Molder_SustainableDataAnalysis_a.pdf"

    written = blobs.execute_named_export(plans, symlink=True)
    assert written == 2
    assert plans[0].dest_path.is_symlink()
    assert plans[0].dest_path.resolve() == p1.resolve()
