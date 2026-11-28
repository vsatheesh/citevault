# CiteVault

A local-first, single-user reference management web application built with **FastAPI + SQLite (FTS5)** and **React + TypeScript**.

See the full **[User Manual](USER_MANUAL.md)** for detailed instructions on importing papers, uploading/viewing PDFs, organizing collections and tags, and exporting citations.

## Features
- **Smart Import**: Add papers by **DOI** (Crossref + OpenAlex fallback), **PMID** (PubMed E-utilities), or **arXiv ID** (arXiv Atom API), by drag-and-drop/pasting **BibTeX (`.bib`)** or **RIS (`.ris`)**, or via manual entry, with automatic duplicate detection.
- **Organization & Instant Search**: Nested collections, color-coded tags, favorites, read status (`unread`, `reading`, `read`), batch actions, and sub-millisecond full-text search across titles, authors, abstracts, notes, DOIs, and tags via SQLite FTS5 (`⌘K` / `Ctrl+K`).
- **Citation Export**: Export selected items, current view, or your entire library to **BibTeX**, **RIS**, **CSL-JSON**, or offline formatted bibliographies (**APA 7th, Nature, IEEE, Chicago, MLA 9th**).
- **Portable Local Storage**: Everything lives in `./data/library.db` (configurable via `CITEVAULT_DATA_DIR` or `CITEVAULT_DB_PATH`).

## Quick Start

```bash
# Install backend and frontend dependencies
make setup

# Run in development mode (backend :8420 + frontend :5173)
make dev

# Or build and serve as a single local app on http://127.0.0.1:8420
make serve

# Override the port if needed
PORT=9000 make serve

# Run all backend & frontend tests
make test
```
