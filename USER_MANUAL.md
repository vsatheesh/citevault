# CiteVault User Manual

**CiteVault** is a local-first reference management web application. All of your references, collections, tags, notes, and attached PDFs stay on your machine inside a single portable `./data/` directory.

---

## 1. Getting Started

### Prerequisites
- **Python 3.11+** and [`uv`](https://docs.astral.sh/uv/)
- **Node.js 20+** and `npm`

### First-Time Setup
From the project root directory:

```bash
make setup
```

### Launching CiteVault

| Mode | Command | URL | When to use |
| :--- | :--- | :--- | :--- |
| **Local App (Recommended)** | `make serve` | `http://127.0.0.1:8420` | Everyday use — builds and serves everything on one port |
| **Development Mode** | `make dev` | `http://127.0.0.1:5173` | Live hot-reloading while modifying the code |
| **Custom Port** | `PORT=9000 make serve` | `http://127.0.0.1:9000` | If port `8420` is already occupied |

---

## 2. Workspace Overview

CiteVault uses a 3-pane academic workspace:

![CiteVault 3-Pane Workspace](docs/screenshots/workspace-overview.png)

1. **Left Sidebar**
   - **Library Views**: *All References*, *Favorites*, *Unread*, and *Recently Added*.
   - **Collections**: Hierarchical folders for grouping papers by project, chapter, or topic.
   - **Tags**: Color-coded labels for cross-cutting themes.
   - **Theme Toggle** (top-right sun/moon icon): Follows your OS light/dark preference by default; click to override or return to system mode.
2. **Center Reference List**
   - **Search Bar (`⌘K` / `Ctrl+K`)**: Instant full-text search across titles, authors, journals, abstracts, notes, DOIs, cite keys, tags, and attached PDF text.
   - **Filter & Sort Bar**: Filter by item type or read status, and sort by Date Added, Year, Title, Author, Journal, or Search Relevance.
   - **Batch Actions**: Check multiple items to add them to a collection, apply a tag, mark them as Read, export them, or delete them in one step.
3. **Right Inspector Pane** (appears when you click a reference)
   - **Info**: View and edit metadata, open external DOI/arXiv/PubMed links, assign collections and tags, and update read status.
   - **PDF**: Attach, view inline, open in a new tab, download, or remove PDF files.
   - **Cite**: Live formatted citations (APA 7th, Nature, IEEE, Chicago, MLA 9th), in-text citations, LaTeX `\cite{key}`, and BibTeX with 1-click copy.
   - **Notes**: Markdown reading notes that are automatically full-text indexed.

---

## 3. Adding & Importing References

Click **+ Add Reference** in the top toolbar to open the import dialog.

![Add References Modal](docs/screenshots/import-modal.png)

### A. By Identifier (DOI, PMID, or arXiv ID)
1. Select the **DOI / PMID / arXiv** tab.
2. Paste one or more identifiers (one per line or comma-separated). Supported formats include:
   - DOI: `10.1038/nature14539` or `https://doi.org/10.1038/nature14539`
   - PubMed: `PMID:26017442` or `26017442`
   - arXiv: `1706.03762`, `arXiv:1706.03762v7`, or `https://arxiv.org/abs/1706.03762`
3. Click **Fetch Metadata** to preview the resolved entries.
4. Optionally choose a target **Collection** and **Tags**, review any **Duplicate** warnings, and click **Import**.

### B. By PDF Upload
1. Select the **PDF Upload** tab.
2. Drag and drop one or more `.pdf` files (or click to browse).
3. Optionally select a **Collection** and comma-separated **Tags**.
4. Click **Upload & Import**.
   - CiteVault scans the first pages of each PDF for a **DOI** or **arXiv ID** and automatically fetches complete metadata from Crossref/OpenAlex/arXiv.
   - If no identifier is found, CiteVault falls back to the PDF's embedded title/author metadata (or filename).
   - The PDF is saved locally in `./data/pdfs/` and its text is indexed for full-text search.

### C. By BibTeX (`.bib`) or RIS (`.ris`)
1. Select the **BibTeX / RIS** tab.
2. Either drag-and-drop a `.bib` or `.ris` file, or paste raw BibTeX/RIS text and click **Parse Text**.
3. Preview the parsed entries (duplicates are automatically flagged), choose an optional collection/tags, and click **Import**.

### D. Manual Entry
1. Select the **Manual Entry** tab.
2. Fill in the Title, Authors (semicolon-separated as `Last, First`, e.g., `Vaswani, Ashish; Shazeer, Noam`), Item Type, Year, Journal/Venue, DOI/URL, Collection, and Tags.
3. Click **Save Reference**.

> **Cite Keys**: CiteVault automatically generates clean, unique cite keys (e.g., `vaswani2017attention`, appending `a`, `b`, ... on collision). You can customize any cite key in the **Info** tab of the Inspector.

---

## 4. Organizing & Searching Your Library

### Collections (Nested Folders)
- Click the **New Collection** icon (`Folder+`) in the sidebar to create a top-level collection.
- Hover over an existing collection and click **`+`** to create a nested sub-collection, or the **Trash** icon to delete it (deleting a collection never deletes the references inside).
- Clicking a parent collection displays references in that collection **and** all of its sub-collections.

### Tags
- Add tags to a paper from the **Info** tab in the Inspector, during import, or via the **Batch Action** bar.
- Click any tag pill in the sidebar to filter by that tag; click it again to clear the filter.
- Right-click a tag pill in the sidebar to delete it globally.

### Full-Text Search
- Press **`⌘K`** (macOS) or **`Ctrl+K`** (Windows/Linux) to jump to the search bar.
- Search matches words and prefixes across:
  - Titles, Authors, Journals, and Cite Keys
  - Abstracts and DOIs
  - Tags and your Markdown Notes
  - Extracted text inside attached PDFs

---

## 5. Working with PDFs & Notes

### Attaching & Viewing PDFs
1. Select a reference and click the **PDF** tab in the right Inspector pane.
2. Drag and drop a `.pdf` file (or click the dropzone) to attach it.
3. Attached PDFs appear with quick actions:
   - **Click the filename** to preview it inline in the embedded PDF viewer.
   - **External link icon** to open the PDF full-screen in a new browser tab.
   - **Download icon** to save a copy to your computer.
   - **Trash icon** to remove the attachment (also removes the file from `./data/pdfs/`).
- References with attached PDFs display a **`PDF`** badge in the main list.

### Reading Notes
- Open the **Notes** tab in the Inspector to jot down summaries, methods, or quotes in Markdown.
- Notes save automatically when you click out of the editor (or click **Save Notes**) and are immediately searchable via the main search bar.

---

## 6. Citing & Exporting

### Single Reference Quick Copy

![Cite Inspector Panel](docs/screenshots/cite-inspector.png)

1. Select a reference and open the **Cite** tab in the Inspector.
2. Pick a style (**APA 7th**, **Nature**, **IEEE**, **Chicago (Author-Date)**, or **MLA 9th**). All styles render 100% offline.
3. Click **Copy** next to:
   - **Bibliography Entry**
   - **In-Text Citation** (e.g., `(LeCun et al., 2015)`)
   - **LaTeX Command** (e.g., `\cite{lecun2015deep}`)
   - **BibTeX Entry**

### Bulk Export

![Export Citations Modal](docs/screenshots/export-modal.png)

1. Click **Export** in the top toolbar (or check specific papers and click **Export Selected**).
2. Choose the **Scope**: *Selected*, *Current View*, or *Entire Library*.
3. Choose the **Format**:
   - **BibTeX (`.bib`)** — for LaTeX / Overleaf
   - **RIS (`.ris`)** — for Zotero, EndNote, Mendeley, etc.
   - **CSL-JSON (`.json`)** — standard structured citation JSON
   - **Formatted Bibliography (`.txt`)** — formatted in APA, Nature, IEEE, Chicago, or MLA
4. Click **Copy** or **Download File**.

---

## 7. Data Storage, Backup & Configuration

All local data lives in the `./data/` directory by default:

```text
data/
├── library.db    # SQLite database (metadata, collections, tags, notes, FTS5 index)
└── pdfs/         # Stored PDF attachments
```

### Backing Up Your Library
Copy or sync the `./data/` folder to any backup drive or cloud folder. To restore, place the `data/` folder back into the project directory (or point `CITEVAULT_DATA_DIR` to it).

### Environment Variables
| Variable | Default | Description |
| :--- | :--- | :--- |
| `PORT` | `8420` | Port used by `make serve` / `make dev` |
| `CITEVAULT_DATA_DIR` | `./data` | Custom directory for `library.db` and `pdfs/` |
| `CITEVAULT_DB_PATH` | `<data_dir>/library.db` | Explicit path to the SQLite database file |
| `CITEVAULT_PDFS_DIR` | `<data_dir>/pdfs` | Explicit path to the PDF storage directory |

---

## 8. CLI Workflow, Git-Tracked YAML & Comparison Tables

In addition to the local Web App, CiteVault ships with a **git-friendly CLI & Python library** (`citevault`) designed for reproducible literature reviews, Nextflow pipelines, and CI checks.

### Installing & Initializing a Library (Any Folder)
```bash
# Install `citevault` globally from this repo (once)
uv tool install -e .

# Initialize a git-ready library in any folder of choice
citevault init ~/my-reading-list
cd ~/my-reading-list

# Set your contact email for Crossref / Unpaywall / OpenAlex polite pools
# (or put `contact_email = "you@institution.edu"` in ~/.config/citevault/config.toml)
export CITEVAULT_EMAIL="you@institution.edu"
```

When run inside a library folder (or with `--lib /path/to/folder` or `CITEVAULT_LIB`), CiteVault manages:
```text
my-reading-list/
├── .gitignore            # tracks records/ & notes/; ignores files/ & .citevault/
├── citevault.toml        # filename template & PDF validation thresholds
├── records/              # one plain-text YAML file per paper (git-tracked)
├── notes/                # Markdown notes linked by cite_key (git-tracked)
├── files/sha256/         # content-addressed PDFs (sync via Syncthing/rclone)
└── .citevault/           # disposable SQLite FTS5 index & HTTP cache
```

### Everyday CLI Commands
| Command | What it does |
| :--- | :--- |
| `citevault add <DOI\|PMID\|arXiv\|FILE>` | Add by DOI, PMID, arXiv ID, `.bib`, `.ris`, or local `.pdf` (supports `--tag`, `--area`, `--label`) |
| `citevault attach <cite_key> <file.pdf>` | Validate a PDF (page count, word count, title match) and store it by SHA-256 |
| `citevault verify --all` | Verify DOIs against Crossref, discover version/preprint DOIs, and flag retractions/corrections |
| `citevault oa --all` | Check Unpaywall, Europe PMC, OpenAlex, Semantic Scholar, Crossref, and PMC (including version DOIs), validate downloads, and record `access.status` |
| `citevault lint --strict` | CI bibliography lint — exits non-zero on broken DOIs, duplicates, retracted papers, or unverified LLM fields (`--format table\|json\|github`) |
| `citevault search "query" --area gwas` | Instant FTS5 search + filters (`--tag`, `--area`, `--label`, `--status`, `--access`, `--must-read`, `--unverified`) |
| `citevault compare --format md` | Generate a comparison table (`table`, `md`, or `csv`) from typed `custom:` fields |
| `citevault export --format bibtex\|ris\|csl-json` | Export bibliography for LaTeX, Pandoc, Word, or Markdown |
| `citevault files export --out ./pdfs --dry-run` | Export human-named copies/symlinks (`{year}_{author}_{topic}.pdf`) without renaming SHA-256 blobs |
| `citevault reindex` | Rebuild `.citevault/index.db` from `records/*.yaml` and `notes/*.md` |

### Provenance & Verification Tracking
Every record in `records/<cite_key>.yaml` tracks where fields came from (`_provenance`) and whether summaries or LLM-assisted notes have been checked against the abstract (`verification`):

```yaml
_provenance:
  title: {source: crossref, date: "2026-11-27"}
  doi: {source: crossref, date: "2026-11-27"}
  custom.label: {source: user, date: "2026-11-27"}

verification:
  contribution:
    source: llm
    date: "2026-11-27"
    checked_against_abstract: false
```

Use `citevault search --unverified` to list papers that still need human verification, or `citevault lint --strict` to enforce verification in CI.

### How Comparison Tables Are Generated (`citevault compare`)
Comparison tables are generated **deterministically in Python** (no LLM calls at export time) directly from the typed `custom:` fields in each paper's `records/<cite_key>.yaml`:

```yaml
custom:
  areas: [workflow-management]
  label: Tool                         # Foundational | Method | Benchmark | Review | Tool | Pipeline
  language_or_workflow: Python / Snakemake
  plant_support: yes
  data_type: [multi-omics]
  containers: [docker, singularity, conda]
  models: []
  reading_status: read                # unread | skimmed | reading | read
  contribution: "Defines reproducible DAG-based bioinformatics workflows."
```

Running `citevault compare --format md` (or `--format csv` / `--format table`, optionally filtered by `--area` or `--label`) reads those YAML records and outputs a Markdown, CSV, or terminal table:

```bash
citevault compare --area workflow-management --format md --out comparison.md
```

| Cite Key | Year | Label | Language / Workflow | Plant Support | Input / Data Types | Containers | Models | Access | Abstract Checked |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `molder2021sustainable` | 2021 | Tool | Python / Snakemake | yes | multi-omics | docker, singularity, conda | | retrieved-pdf | NO |

---

## 9. Troubleshooting

- **`address already in use` on startup**: Run with a different port, e.g., `PORT=9000 make serve`.
- **DOI / PMID / arXiv lookup fails**: Verify your internet connection; external APIs (Crossref, OpenAlex, PubMed, arXiv) are only contacted during identifier lookup or PDF DOI enrichment. Everything else works 100% offline.
- **Running the test suites**:
  ```bash
  # CLI & Python library tests
  .venv/bin/pytest -v

  # Web app backend tests
  cd backend && .venv/bin/pytest -v

  # Web app frontend tests & typecheck
  cd frontend && npm run test -- --run && npx tsc --noEmit
  ```
