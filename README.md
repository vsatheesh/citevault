# CiteVault

A local-first reference management tool with both a **git-friendly CLI + Python library** (plain-text YAML records, SHA-256 PDF store, OA resolver, PDF validation, CI bibliography lint) and a **local 3-pane Web App** (FastAPI + SQLite FTS5 + React/TypeScript).

See the full **[User Manual](USER_MANUAL.md)** for detailed instructions on installation, importing papers, uploading/viewing PDFs, organizing collections and tags, and exporting citations.

![CiteVault 3-Pane Workspace](docs/screenshots/workspace-overview.png)

## Features
- **Smart Import**: Add papers by **DOI** (Crossref + OpenAlex fallback), **PMID** (PubMed E-utilities), **arXiv ID**, **PDF Upload** (auto-scans for DOI/arXiv & indexes full text), **BibTeX (`.bib`)**, or **RIS (`.ris`)**, with duplicate detection.
- **Organization & Instant Search**: Nested collections, color-coded tags, favorites, read status (`unread`, `reading`, `read`), batch actions, and instant full-text search via SQLite FTS5 (`⌘K` / `Ctrl+K`).
- **Offline Citation Formatting & Export**: Instant 1-click citations in **APA 7th, Nature, IEEE, Chicago, and MLA 9th**, LaTeX `\cite{key}`, and bulk export to **BibTeX**, **RIS**, and **CSL-JSON**.
- **Git-Friendly CLI (v0 + v1)**: Plain-text YAML records (`records/<cite_key>.yaml`), SHA-256 content-addressed PDF store, polite cached OA resolver chain (Unpaywall, Europe PMC, OpenAlex, Semantic Scholar, Crossref, PMC), PDF validation gate, comparison-table export, and CI bibliography lint (`citevault lint`).

## Screenshots

| Single-Click DOI + Auto OA PDF Import | Interactive Comparison Table |
| :---: | :---: |
| ![Import Modal](docs/screenshots/import-modal.png) | ![Compare View](docs/screenshots/compare-view.png) |

| Live Offline Citations & BibTeX | Bulk Export (BibTeX / RIS / CSL-JSON / Tables) |
| :---: | :---: |
| ![Cite Inspector](docs/screenshots/cite-inspector.png) | ![Export Modal](docs/screenshots/export-modal.png) |

## Quick Start

### Local Web App
```bash
# Install backend and frontend dependencies
make setup

# Build and serve as a single local app on http://127.0.0.1:8420
make serve

# Or run in development mode (backend :8420 + frontend :5173)
make dev

# Override the port if needed
PORT=9000 make serve
```

### CLI Tool (Any Folder)
```bash
# Install the CLI globally from this repo
uv tool install -e .

# Initialize a git-ready library in any folder
citevault init ~/my-references
cd ~/my-references

export CITEVAULT_EMAIL="you@institution.edu"
citevault add 10.12688/f1000research.29032.2 --area workflow --label Tool
citevault verify --all
citevault oa --all
citevault lint --strict
citevault compare --format md
```

### Plain-Text YAML, Provenance & Comparison Tables
Each paper is stored as a human-editable YAML file (`records/<cite_key>.yaml`) tracking field provenance (`crossref`, `user`, `llm`), abstract-verification flags (`checked_against_abstract`), and typed `custom:` fields:

```yaml
custom:
  label: Tool
  language_or_workflow: Python / Snakemake
  plant_support: yes
  containers: [docker, singularity, conda]
verification:
  contribution: {source: llm, date: "2026-11-27", checked_against_abstract: false}
```

Running `citevault compare --format md` (or `csv` / `table`) deterministically builds a comparison table from those YAML records — no LLM calls during export. See **[Section 8 of the User Manual](USER_MANUAL.md#8-cli-workflow-git-tracked-yaml--comparison-tables)** for the full CLI reference and schema details.

### Run Tests
```bash
# CLI & Python library tests
.venv/bin/pytest -v

# Web app backend & frontend tests
cd backend && .venv/bin/pytest -v
cd ../frontend && npm run test -- --run && npx tsc --noEmit
```
