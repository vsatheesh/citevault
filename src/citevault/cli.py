from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from citevault.config import load_config
from citevault.models import FileEntry, PaperLabel, PaperRecord, today_iso
from citevault.services.exporters import (
    COMPARE_COLUMNS,
    build_comparison_rows,
    export_bibtex,
    export_comparison_csv,
    export_comparison_markdown,
    export_csl_json,
    export_ris,
)
from citevault.services.http_client import PoliteHttpClient
from citevault.services.importers import (
    extract_pdf_stub_metadata,
    parse_bibtex_records,
    parse_ris_records,
)
from citevault.services.lint import lint_library, verify_record
from citevault.services.oa_resolver import resolve_and_fetch_oa
from citevault.services.pdf_validator import validate_pdf_bytes
from citevault.services.resolvers import detect_identifier, resolve_identifier
from citevault.storage.blob_store import BlobStore
from citevault.storage.index import SearchIndex
from citevault.storage.yaml_store import YamlStore, init_library

app = typer.Typer(
    name="citevault",
    help="Git-friendly, provenance-tracked reference manager with SHA-256 PDF storage and CI lint.",
    no_args_is_help=True,
)
files_app = typer.Typer(help="Manage content-addressed PDF files and named exports.")
app.add_typer(files_app, name="files")

console = Console()


def _ctx(lib: Optional[Path]):
    cfg = load_config(lib)
    return cfg, YamlStore(cfg), BlobStore(cfg), SearchIndex(cfg)


@app.command()
def init(
    path: Path = typer.Argument(Path("."), help="Directory to initialize as a CiteVault library"),
) -> None:
    """Initialize a git-ready CiteVault library directory."""
    root = init_library(path)
    console.print(f"[green]Initialized CiteVault library at[/green] {root}")
    console.print("  records/   (git-tracked YAML metadata)")
    console.print("  notes/     (git-tracked Markdown notes)")
    console.print("  files/     (gitignored SHA-256 file store)")
    console.print("  .citevault/ (gitignored SQLite index & HTTP cache)")


@app.command()
def add(
    target: str = typer.Argument(..., help="DOI, PMID, arXiv ID, or path to a .bib/.ris/.pdf file"),
    lib: Optional[Path] = typer.Option(None, "--lib", help="Path to CiteVault library"),
    tag: list[str] = typer.Option([], "--tag", "-t", help="Tag(s) to apply"),
    area: list[str] = typer.Option([], "--area", "-a", help="Research area(s) to apply"),
    label: Optional[str] = typer.Option(None, "--label", help="Paper label (Foundational|Method|Benchmark|Review|Tool|Pipeline)"),
    allow_single_page: bool = typer.Option(False, "--allow-single-page", help="Allow 1-page PDFs when adding a PDF"),
    skip_validation: bool = typer.Option(False, "--skip-validation", help="Skip PDF validation gate when adding a local PDF"),
) -> None:
    """Add paper(s) by DOI, PMID, arXiv ID, BibTeX, RIS, or PDF."""
    cfg, store, blobs, index = _ctx(lib)
    existing_keys = set(store.list_keys())
    p = Path(target).expanduser()

    added: list[PaperRecord] = []

    if p.is_file():
        suffix = p.suffix.lower()
        if suffix == ".bib":
            added = parse_bibtex_records(p.read_text(encoding="utf-8-sig"), existing_keys=existing_keys)
        elif suffix == ".ris":
            added = parse_ris_records(p.read_text(encoding="utf-8-sig"), existing_keys=existing_keys)
        elif suffix == ".pdf":
            pdf_bytes = p.read_bytes()
            stub, doi, arxiv_id = extract_pdf_stub_metadata(pdf_bytes, p.name, existing_keys=existing_keys)

            async def _enrich() -> PaperRecord:
                async with PoliteHttpClient(cfg) as client:
                    if doi:
                        try:
                            return await resolve_identifier(doi, client, existing_keys=existing_keys)
                        except Exception:
                            pass
                    if arxiv_id:
                        try:
                            return await resolve_identifier(f"arXiv:{arxiv_id}", client, existing_keys=existing_keys)
                        except Exception:
                            pass
                return stub

            rec = asyncio.run(_enrich())
            report = validate_pdf_bytes(
                pdf_bytes, rec.title, cfg.pdf_validation, allow_single_page=allow_single_page
            )
            if not report.valid and not skip_validation:
                console.print(f"[red]PDF failed validation:[/red] {'; '.join(report.reasons)}")
                console.print("Re-run with --skip-validation if you want to attach it anyway.")
                raise typer.Exit(code=1)

            digest, _bpath, _new = blobs.put_bytes(pdf_bytes, ext=".pdf")
            rec.files.append(
                FileEntry(
                    sha256=digest,
                    original_name=p.name,
                    size_bytes=len(pdf_bytes),
                    pages=report.pages or None,
                    word_count=report.word_count or None,
                    title_match_score=report.title_match_score,
                    validated=report.valid,
                    added_at=today_iso(),
                )
            )
            rec.access.status = "retrieved-pdf"
            rec.access.checked_at = today_iso()
            rec.access.source = "user"
            added = [rec]
        else:
            console.print(f"[red]Unsupported file extension:[/red] {suffix}")
            raise typer.Exit(code=1)
    elif detect_identifier(target):
        async def _resolve() -> PaperRecord:
            async with PoliteHttpClient(cfg) as client:
                return await resolve_identifier(target, client, existing_keys=existing_keys)

        try:
            added = [asyncio.run(_resolve())]
        except Exception as exc:
            console.print(f"[red]Resolution failed:[/red] {exc}")
            raise typer.Exit(code=1) from exc
    else:
        console.print(f"[red]Unrecognized target:[/red] '{target}' is neither an existing file nor a DOI/PMID/arXiv ID.")
        raise typer.Exit(code=1)

    for rec in added:
        if tag:
            rec.tags = list(dict.fromkeys([*rec.tags, *tag]))
        if area:
            rec.custom.areas = list(dict.fromkeys([*rec.custom.areas, *area]))
        if label:
            rec.custom.label = label  # type: ignore[assignment]
            rec.set_provenance(["custom.label"], "user")
        store.save(rec)
        index.upsert(rec, store.read_note(rec.cite_key))
        console.print(f"[green]Added[/green] [bold]{rec.cite_key}[/bold] — {rec.title}")


@app.command()
def attach(
    cite_key: str = typer.Argument(..., help="Target record cite_key"),
    pdf_path: Path = typer.Argument(..., help="Path to local PDF file"),
    lib: Optional[Path] = typer.Option(None, "--lib", help="Path to CiteVault library"),
    allow_single_page: bool = typer.Option(False, "--allow-single-page"),
    skip_validation: bool = typer.Option(False, "--skip-validation"),
) -> None:
    """Validate and attach a PDF to an existing record using its SHA-256 content hash."""
    cfg, store, blobs, index = _ctx(lib)
    rec = store.load(cite_key)
    if rec is None:
        console.print(f"[red]Record not found:[/red] {cite_key}")
        raise typer.Exit(code=1)
    if not pdf_path.is_file():
        console.print(f"[red]File not found:[/red] {pdf_path}")
        raise typer.Exit(code=1)

    data = pdf_path.read_bytes()
    report = validate_pdf_bytes(
        data, rec.title, cfg.pdf_validation, allow_single_page=allow_single_page
    )
    if not report.valid and not skip_validation:
        console.print(f"[red]PDF failed validation:[/red] {'; '.join(report.reasons)}")
        raise typer.Exit(code=1)

    digest, bpath, created = blobs.put_bytes(data, ext=pdf_path.suffix or ".pdf")
    if not any(f.sha256 == digest for f in rec.files):
        rec.files.append(
            FileEntry(
                sha256=digest,
                original_name=pdf_path.name,
                size_bytes=len(data),
                pages=report.pages or None,
                word_count=report.word_count or None,
                title_match_score=report.title_match_score,
                validated=report.valid,
                added_at=today_iso(),
            )
        )
    rec.access.status = "retrieved-pdf"
    rec.access.checked_at = today_iso()
    rec.access.source = "user"
    store.save(rec)
    index.upsert(rec, store.read_note(rec.cite_key))
    status_word = "Stored new blob" if created else "Linked existing blob"
    console.print(f"[green]{status_word}[/green] sha256={digest[:12]}… ({bpath.name}) → [bold]{cite_key}[/bold]")


@app.command()
def oa(
    cite_key: Optional[str] = typer.Argument(None, help="Record cite_key (or pass --all)"),
    all_records: bool = typer.Option(False, "--all", help="Run OA resolver on all records without a retrieved PDF"),
    download: bool = typer.Option(True, "--download/--no-download", help="Download and validate OA PDFs"),
    allow_single_page: bool = typer.Option(False, "--allow-single-page"),
    lib: Optional[Path] = typer.Option(None, "--lib"),
) -> None:
    """Resolve open-access copies (Unpaywall, Europe PMC, OpenAlex, S2, Crossref, PMC) and validate PDFs."""
    cfg, store, blobs, index = _ctx(lib)
    if cite_key:
        rec = store.load(cite_key)
        if not rec:
            console.print(f"[red]Record not found:[/red] {cite_key}")
            raise typer.Exit(code=1)
        targets = [rec]
    elif all_records:
        targets = [r for r in store.load_all() if r.access.status != "retrieved-pdf"]
    else:
        console.print("[red]Provide a cite_key or --all[/red]")
        raise typer.Exit(code=1)

    async def _run() -> None:
        async with PoliteHttpClient(cfg) as client:
            for rec in targets:
                outcome = await resolve_and_fetch_oa(
                    rec,
                    client,
                    cfg,
                    blobs,
                    download=download,
                    allow_single_page=allow_single_page,
                )
                store.save(rec)
                index.upsert(rec, store.read_note(rec.cite_key))
                console.print(
                    f"[bold]{rec.cite_key}[/bold]: [cyan]{outcome.status}[/cyan]"
                    + (f" ({outcome.source})" if outcome.source else "")
                )

    asyncio.run(_run())


@app.command()
def verify(
    cite_key: Optional[str] = typer.Argument(None, help="Record cite_key (or pass --all)"),
    all_records: bool = typer.Option(False, "--all", help="Verify all records against Crossref"),
    lib: Optional[Path] = typer.Option(None, "--lib"),
) -> None:
    """Verify DOIs against Crossref, discover version/preprint DOIs, and check retractions."""
    cfg, store, _blobs, index = _ctx(lib)
    if cite_key:
        rec = store.load(cite_key)
        if not rec:
            console.print(f"[red]Record not found:[/red] {cite_key}")
            raise typer.Exit(code=1)
        targets = [rec]
    elif all_records:
        targets = store.load_all()
    else:
        console.print("[red]Provide a cite_key or --all[/red]")
        raise typer.Exit(code=1)

    async def _run() -> None:
        async with PoliteHttpClient(cfg) as client:
            for rec in targets:
                notes = await verify_record(rec, client)
                store.save(rec)
                index.upsert(rec, store.read_note(rec.cite_key))
                console.print(f"[bold]{rec.cite_key}[/bold]: {'; '.join(notes)}")

    asyncio.run(_run())


@app.command()
def lint(
    lib: Optional[Path] = typer.Option(None, "--lib"),
    offline: bool = typer.Option(False, "--offline", help="Skip live Crossref DOI checks"),
    strict: bool = typer.Option(False, "--strict", help="Treat unverified LLM fields as errors"),
    fmt: str = typer.Option("table", "--format", help="Output format: table | json | github"),
) -> None:
    """Lint the bibliography for CI (broken DOIs, duplicates, retractions, unverified fields)."""
    cfg, store, _blobs, _index = _ctx(lib)

    async def _run():
        if offline:
            return await lint_library(store, None, check_online=False, strict=strict)
        async with PoliteHttpClient(cfg) as client:
            return await lint_library(store, client, check_online=True, strict=strict)

    report = asyncio.run(_run())

    if fmt == "json":
        payload = {
            "checked_records": report.checked_records,
            "errors": report.error_count,
            "warnings": report.warning_count,
            "issues": [i.__dict__ for i in report.issues],
        }
        console.print_json(json.dumps(payload))
    elif fmt == "github":
        for i in report.issues:
            level = "error" if i.severity == "error" else "warning"
            console.print(f"::{level} file=records/{i.cite_key}.yaml,title={i.code}::{i.message}")
    else:
        if not report.issues:
            console.print(f"[green]Lint passed[/green] ({report.checked_records} records, 0 issues)")
        else:
            table = Table(title=f"Bibliography Lint ({report.checked_records} records)")
            table.add_column("Severity")
            table.add_column("Code")
            table.add_column("Cite Key")
            table.add_column("Message")
            for i in report.issues:
                sev = f"[red]{i.severity}[/red]" if i.severity == "error" else f"[yellow]{i.severity}[/yellow]"
                table.add_row(sev, i.code, i.cite_key, i.message)
            console.print(table)

    if not report.ok:
        raise typer.Exit(code=1)


@app.command()
def search(
    query: Optional[str] = typer.Argument(None, help="Full-text search query"),
    tag: Optional[str] = typer.Option(None, "--tag", "-t"),
    area: Optional[str] = typer.Option(None, "--area", "-a"),
    label: Optional[str] = typer.Option(None, "--label"),
    status: Optional[str] = typer.Option(None, "--status"),
    access: Optional[str] = typer.Option(None, "--access"),
    must_read: bool = typer.Option(False, "--must-read"),
    unverified: bool = typer.Option(False, "--unverified", help="Only show records with unverified LLM fields"),
    lib: Optional[Path] = typer.Option(None, "--lib"),
) -> None:
    """Search the library using the rebuildable SQLite FTS5 index."""
    _cfg, store, _blobs, index = _ctx(lib)
    results = index.search(
        store,
        q=query,
        tag=tag,
        area=area,
        label=label,
        reading_status=status,
        access_status=access,
        must_read=True if must_read else None,
        unverified_only=unverified,
    )
    table = Table(title=f"Matches ({len(results)})")
    table.add_column("Cite Key", style="bold")
    table.add_column("Year")
    table.add_column("Label")
    table.add_column("Access")
    table.add_column("Title")
    for r in results:
        table.add_row(
            r.cite_key,
            str(r.year or ""),
            r.custom.label or "",
            r.access.status,
            r.title,
        )
    console.print(table)


@app.command()
def show(
    cite_key: str = typer.Argument(...),
    lib: Optional[Path] = typer.Option(None, "--lib"),
) -> None:
    """Print the plain-text YAML record for a paper."""
    _cfg, store, _blobs, _index = _ctx(lib)
    path = store.record_path(cite_key)
    if not path.is_file():
        console.print(f"[red]Record not found:[/red] {cite_key}")
        raise typer.Exit(code=1)
    console.print(path.read_text(encoding="utf-8"))


@app.command()
def compare(
    area: Optional[str] = typer.Option(None, "--area", "-a"),
    label: Optional[str] = typer.Option(None, "--label"),
    fmt: str = typer.Option("table", "--format", help="Output format: table | md | csv"),
    out: Optional[Path] = typer.Option(None, "--out", "-o"),
    lib: Optional[Path] = typer.Option(None, "--lib"),
) -> None:
    """Build a structured comparison table from typed custom fields (configurable in citevault.toml)."""
    cfg, store, _blobs, index = _ctx(lib)
    records = index.search(store, area=area, label=label)
    cols = cfg.compare_columns

    if fmt == "md":
        text = export_comparison_markdown(records, columns=cols)
        if out:
            out.write_text(text, encoding="utf-8")
            console.print(f"[green]Wrote[/green] {out}")
        else:
            typer.echo(text, nl=False)
    elif fmt == "csv":
        text = export_comparison_csv(records, columns=cols)
        if out:
            out.write_text(text, encoding="utf-8")
            console.print(f"[green]Wrote[/green] {out}")
        else:
            typer.echo(text, nl=False)
    else:
        rows = build_comparison_rows(records, columns=cols)
        table = Table(title=f"Comparison Table ({len(rows)} papers)")
        for col in cols:
            table.add_column(col.label)
        for row in rows:
            table.add_row(*[row.get(col.key, "") for col in cols])
        console.print(table)


@app.command()
def export(
    fmt: str = typer.Option("bibtex", "--format", "-f", help="bibtex | ris | csl-json"),
    tag: Optional[str] = typer.Option(None, "--tag", "-t"),
    area: Optional[str] = typer.Option(None, "--area", "-a"),
    out: Optional[Path] = typer.Option(None, "--out", "-o"),
    lib: Optional[Path] = typer.Option(None, "--lib"),
) -> None:
    """Export records to BibTeX, RIS, or CSL-JSON."""
    _cfg, store, _blobs, index = _ctx(lib)
    records = index.search(store, tag=tag, area=area)

    if fmt == "bibtex":
        text = export_bibtex(records)
    elif fmt == "ris":
        text = export_ris(records)
    elif fmt == "csl-json":
        text = export_csl_json(records)
    else:
        console.print(f"[red]Unsupported format:[/red] {fmt}")
        raise typer.Exit(code=1)

    if out:
        out.write_text(text, encoding="utf-8")
        console.print(f"[green]Exported {len(records)} records to[/green] {out}")
    else:
        typer.echo(text, nl=False)


@files_app.command("export")
def files_export(
    out: Path = typer.Option(..., "--out", "-o", help="Destination folder for human-named PDFs"),
    template: Optional[str] = typer.Option(None, "--template", help="Filename template, e.g. '{year}_{author}_{topic}'"),
    symlink: bool = typer.Option(False, "--symlink", help="Create symlinks instead of copying"),
    overwrite: bool = typer.Option(False, "--overwrite", help="Overwrite existing files in destination"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview planned filenames without writing"),
    lib: Optional[Path] = typer.Option(None, "--lib"),
) -> None:
    """Export human-named copies or symlinks from the SHA-256 blob store (never renames blobs)."""
    _cfg, store, blobs, _index = _ctx(lib)
    plans = blobs.plan_named_export(store.load_all(), out_dir=out, template=template)

    if dry_run:
        for p in plans:
            console.print(f"[dim]DRY-RUN[/dim] {p.sha256[:12]}… → {p.dest_path}")
        console.print(f"Planned {len(plans)} file(s).")
        return

    written = blobs.execute_named_export(plans, symlink=symlink, overwrite=overwrite)
    console.print(f"[green]Exported {written} file(s) to[/green] {out}")


@app.command()
def reindex(
    lib: Optional[Path] = typer.Option(None, "--lib"),
) -> None:
    """Rebuild the disposable SQLite FTS5 index from records/*.yaml and notes/*.md."""
    _cfg, store, _blobs, index = _ctx(lib)
    count = index.rebuild(store)
    console.print(f"[green]Rebuilt index for {count} record(s)[/green] at {index.cfg.index_db_path}")


@app.command()
def ui(
    lib: Optional[Path] = typer.Option(None, "--lib", help="Path to CiteVault library"),
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8420, "--port", "-p"),
    open_browser: bool = typer.Option(False, "--open", help="Open CiteVault in your default browser"),
) -> None:
    """Launch the local CiteVault Web UI backed by this YAML + SHA-256 library."""
    import os
    import threading
    import time
    import webbrowser
    import uvicorn

    from citevault.launcher import find_free_port

    cfg = load_config(lib)
    if not (cfg.library_path / "records").is_dir():
        init_library(cfg.library_path)
    os.environ["CITEVAULT_LIB"] = str(cfg.library_path)
    chosen_port = find_free_port(host, start=port)
    url = f"http://{host}:{chosen_port}"
    console.print(f"[green]Serving CiteVault Web UI[/green] at {url}")
    console.print(f"  Library: {cfg.library_path}")
    if open_browser:
        threading.Thread(
            target=lambda: (time.sleep(0.9), webbrowser.open(url)),
            daemon=True,
        ).start()
    uvicorn.run("citevault.web.app:app", host=host, port=chosen_port)
