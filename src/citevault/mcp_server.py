"""Model Context Protocol (MCP) server exposing CiteVault search, import, provenance-tracked annotation, lint, and export."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from citevault import __version__
from citevault.config import CiteVaultConfig, load_config, resolve_app_library_path
from citevault.models import PaperLabel, PaperRecord, VerificationEntry, today_iso
from citevault.services.exporters import (
    export_bibtex,
    export_comparison_csv,
    export_comparison_markdown,
    export_csl_json,
    export_ris,
    record_to_csl,
)
from citevault.services.http_client import PoliteHttpClient
from citevault.services.lint import lint_library, verify_record
from citevault.services.oa_resolver import OA_REQUEST_ERRORS, resolve_and_fetch_oa
from citevault.services.resolvers import resolve_identifier
from citevault.storage.blob_store import BlobStore
from citevault.storage.index import SearchIndex
from citevault.storage.yaml_store import YamlStore, init_library

logger = logging.getLogger(__name__)


def _load_ctx(library_path: Path | None) -> tuple[CiteVaultConfig, YamlStore, BlobStore, SearchIndex]:
    lib = resolve_app_library_path(library_path)
    if not (lib / "records").is_dir():
        init_library(lib)
    cfg = load_config(lib)
    return cfg, YamlStore(cfg), BlobStore(cfg), SearchIndex(cfg)


def _is_user_locked(rec: PaperRecord, field_key: str) -> bool:
    prov = rec.provenance.get(field_key)
    return prov is not None and prov.source == "user"


def create_mcp_server(library_path: Path | None = None) -> MCPServer:
    """Create a CiteVault MCPServer bound to the given (or default) library."""
    mcp = MCPServer(
        name="CiteVault",
        version=__version__,
        instructions=(
            "Local-first, git-friendly reference manager. "
            "All AI-written annotations are automatically marked source='llm' with "
            "checked_against_abstract=False, and user-edited fields (source='user') are never overwritten."
        ),
    )

    @mcp.tool(description="Search the CiteVault library using SQLite FTS5 full-text search and faceted filters.")
    def search_papers(
        query: str | None = None,
        tag: str | None = None,
        area: str | None = None,
        label: str | None = None,
        reading_status: str | None = None,
        access_status: str | None = None,
        must_read: bool | None = None,
        unverified_only: bool = False,
        limit: int = 25,
    ) -> dict[str, Any]:
        _cfg, store, _blobs, index = _load_ctx(library_path)
        matches = index.search(
            store,
            q=query,
            tag=tag,
            area=area,
            label=label,
            reading_status=reading_status,
            access_status=access_status,
            must_read=must_read,
            unverified_only=unverified_only,
        )
        items = [
            {
                "cite_key": r.cite_key,
                "title": r.title,
                "authors": [a.display_name() for a in r.authors],
                "year": r.year,
                "journal": r.journal,
                "doi": r.doi,
                "label": r.custom.label,
                "areas": r.custom.areas,
                "tags": r.tags,
                "reading_status": r.custom.reading_status,
                "access_status": r.access.status,
                "unverified_fields": [
                    k for k, v in r.verification.items() if not v.checked_against_abstract
                ],
            }
            for r in matches[: max(1, min(limit, 200))]
        ]
        return {"total": len(matches), "returned": len(items), "items": items}

    @mcp.tool(description="Fetch the full YAML metadata, Markdown notes, and CSL-JSON for a paper by cite_key.")
    def get_paper(cite_key: str) -> dict[str, Any]:
        _cfg, store, _blobs, _index = _load_ctx(library_path)
        rec = store.load(cite_key)
        if rec is None:
            raise ValueError(f"Paper '{cite_key}' not found in library")
        data = rec.to_yaml_dict()
        data["notes"] = store.read_note(cite_key)
        data["csl_json"] = record_to_csl(rec)
        return data

    @mcp.tool(
        description=(
            "Add a paper by DOI, PMID, or arXiv ID. Optionally downloads and validates "
            "an open-access PDF via Unpaywall/OpenAlex/Europe PMC/Crossref/arXiv."
        )
    )
    async def add_paper(
        identifier: str,
        tags: list[str] | None = None,
        areas: list[str] | None = None,
        label: PaperLabel | None = None,
        fetch_oa_pdf: bool = True,
        no_abstract: bool = False,
    ) -> dict[str, Any]:
        cfg, store, blobs, index = _load_ctx(library_path)
        existing_keys = set(store.list_keys())
        warnings: list[str] = []

        async with PoliteHttpClient(cfg) as client:
            rec = await resolve_identifier(identifier, client, existing_keys=existing_keys)
            if tags:
                rec.tags = list(dict.fromkeys([*rec.tags, *(t.strip() for t in tags if t.strip())]))
            if areas:
                rec.custom.areas = list(
                    dict.fromkeys([*rec.custom.areas, *(a.strip() for a in areas if a.strip())])
                )
            if label:
                rec.custom.label = label
                rec.set_provenance(["custom.label"], "llm")
            if no_abstract:
                rec.abstract = None
            if fetch_oa_pdf and (rec.doi or rec.arxiv_id):
                try:
                    await resolve_and_fetch_oa(rec, client, cfg, blobs, download=True)
                except OA_REQUEST_ERRORS as exc:
                    msg = f"OA PDF fetch failed for {rec.cite_key}: {exc}"
                    logger.warning(msg)
                    warnings.append(msg)

        store.save(rec)
        index.upsert(rec, store.read_note(rec.cite_key))
        return {
            "cite_key": rec.cite_key,
            "title": rec.title,
            "doi": rec.doi,
            "access_status": rec.access.status,
            "files_count": len(rec.files),
            "warnings": warnings,
        }

    @mcp.tool(
        description=(
            "Annotate a paper with LLM-drafted structured custom fields, contribution summary, tags, or notes. "
            "Automatically marks fields source='llm' with checked_against_abstract=False and never overwrites "
            "fields marked source='user'."
        )
    )
    def annotate_paper(
        cite_key: str,
        contribution: str | None = None,
        label: PaperLabel | None = None,
        areas: list[str] | None = None,
        tags: list[str] | None = None,
        language_or_workflow: str | None = None,
        plant_support: str | None = None,
        species: list[str] | None = None,
        data_type: list[str] | None = None,
        containers: list[str] | None = None,
        models: list[str] | None = None,
        extra: dict[str, Any] | None = None,
        notes_append: str | None = None,
    ) -> dict[str, Any]:
        _cfg, store, _blobs, index = _load_ctx(library_path)
        rec = store.load(cite_key)
        if rec is None:
            raise ValueError(f"Paper '{cite_key}' not found in library")

        now = today_iso()
        updated_fields: list[str] = []
        skipped_locked: list[str] = []

        scalar_updates: dict[str, Any] = {
            "contribution": contribution,
            "label": label,
            "language_or_workflow": language_or_workflow,
            "plant_support": plant_support,
        }
        for fname, val in scalar_updates.items():
            if val is None:
                continue
            prov_key = f"custom.{fname}"
            if _is_user_locked(rec, prov_key):
                skipped_locked.append(prov_key)
                continue
            setattr(rec.custom, fname, val)
            rec.set_provenance([prov_key], "llm", when=now)
            updated_fields.append(prov_key)
            if fname == "contribution":
                rec.verification["contribution"] = VerificationEntry(
                    source="llm", date=now, checked_against_abstract=False
                )

        list_updates: dict[str, list[str] | None] = {
            "areas": areas,
            "species": species,
            "data_type": data_type,
            "containers": containers,
            "models": models,
        }
        for fname, vals in list_updates.items():
            if vals is None:
                continue
            prov_key = f"custom.{fname}"
            if _is_user_locked(rec, prov_key):
                skipped_locked.append(prov_key)
                continue
            merged = list(dict.fromkeys([*getattr(rec.custom, fname), *(v.strip() for v in vals if v.strip())]))
            setattr(rec.custom, fname, merged)
            rec.set_provenance([prov_key], "llm", when=now)
            updated_fields.append(prov_key)

        if tags:
            rec.tags = list(dict.fromkeys([*rec.tags, *(t.strip() for t in tags if t.strip())]))
            updated_fields.append("tags")

        if extra:
            for k, v in extra.items():
                prov_key = f"custom.extra.{k}"
                if _is_user_locked(rec, prov_key):
                    skipped_locked.append(prov_key)
                    continue
                rec.custom.extra[k] = v
                rec.set_provenance([prov_key], "llm", when=now)
                updated_fields.append(prov_key)

        store.save(rec)
        note_text = store.read_note(cite_key)
        if notes_append and notes_append.strip():
            sep = "\n\n" if note_text.strip() else ""
            note_text = f"{note_text.rstrip()}{sep}{notes_append.strip()}\n"
            store.write_note(cite_key, note_text)
            updated_fields.append("notes")

        index.upsert(rec, note_text)
        return {
            "cite_key": cite_key,
            "updated_fields": updated_fields,
            "skipped_user_locked": skipped_locked,
            "unverified_fields": [
                k for k, v in rec.verification.items() if not v.checked_against_abstract
            ],
        }

    @mcp.tool(description="Verify a paper's DOI against Crossref, updating version/preprint DOIs and retraction status.")
    async def verify_paper(cite_key: str) -> dict[str, Any]:
        cfg, store, _blobs, index = _load_ctx(library_path)
        rec = store.load(cite_key)
        if rec is None:
            raise ValueError(f"Paper '{cite_key}' not found in library")
        async with PoliteHttpClient(cfg) as client:
            notes = await verify_record(rec, client)
        store.save(rec)
        index.upsert(rec, store.read_note(cite_key))
        return {
            "cite_key": cite_key,
            "doi_verified": rec.quality.doi_verified,
            "retraction_status": rec.quality.retraction_status,
            "version_dois": rec.version_dois,
            "notes": notes,
        }

    @mcp.tool(description="Run CiteVault bibliography lint (duplicates, broken DOIs, retractions, hygiene, unverified fields).")
    async def lint_bibliography(offline: bool = True, strict: bool = False) -> dict[str, Any]:
        cfg, store, _blobs, _index = _load_ctx(library_path)
        if offline:
            report = await lint_library(store, None, check_online=False, strict=strict)
        else:
            async with PoliteHttpClient(cfg) as client:
                report = await lint_library(store, client, check_online=True, strict=strict)
        return {
            "ok": report.ok,
            "checked_records": report.checked_records,
            "errors": report.error_count,
            "warnings": report.warning_count,
            "issues": [i.__dict__ for i in report.issues],
        }

    @mcp.tool(description="Export matching papers to bibtex, ris, csl-json, compare-md, or compare-csv.")
    def export_bibliography(
        format: Literal["bibtex", "ris", "csl-json", "compare-md", "compare-csv"] = "bibtex",
        cite_keys: list[str] | None = None,
        tag: str | None = None,
        area: str | None = None,
        label: str | None = None,
        no_abstract: bool = False,
    ) -> dict[str, Any]:
        cfg, store, _blobs, index = _load_ctx(library_path)
        if cite_keys:
            records = [r for ck in cite_keys if (r := store.load(ck)) is not None]
        else:
            records = index.search(store, tag=tag, area=area, label=label)

        if format == "bibtex":
            content = export_bibtex(records)
        elif format == "ris":
            content = export_ris(records)
        elif format == "compare-md":
            content = export_comparison_markdown(records, columns=cfg.compare_columns)
        elif format == "compare-csv":
            content = export_comparison_csv(records, columns=cfg.compare_columns)
        else:
            content = export_csl_json(records, include_abstract=not no_abstract)

        return {"format": format, "count": len(records), "content": content}

    return mcp
