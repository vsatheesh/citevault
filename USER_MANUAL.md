# CiteVault User Manual

**CiteVault** is a local-first, git-friendly reference manager with both a **CLI + Python library** and a **local 3-pane Web UI** backed by the exact same plain-text YAML records (`records/*.yaml`), Markdown notes (`notes/*.md`), and SHA-256 content-addressed PDF store (`files/sha256/`).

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
| **Local App (Recommended)** | `make serve` | `http://127.0.0.1:8420` | Builds and serves the unified Web UI on one port |
| **Any Library Folder** | `citevault ui --lib ~/my-reading-list` | `http://127.0.0.1:8420` | Open the Web UI directly on any git-tracked library folder |
| **Development Mode** | `make dev` | `http://127.0.0.1:5173` | Live hot-reloading while modifying the code |
| **Custom Port** | `PORT=9000 make serve` | `http://127.0.0.1:9000` | If port `8420` is already occupied |

---

## 2. Workspace Overview

CiteVault uses a 3-pane academic workspace:

![CiteVault 3-Pane Workspace](docs/screenshots/workspace-overview.png)

1. **Left Sidebar**
   - **Library Views**: *All References*, *Must Read*, *Unread*, *Unverified (LLM)*, and *Needs PDF*.
   - **Areas**: Many-to-many research areas (e.g., `phosphate starvation`, `gwas`, `workflow-management`).
   - **Labels**: Typed paper roles (`Foundational`, `Method`, `Benchmark`, `Review`, `Tool`, `Pipeline`).
   - **Tags**: Free-form tags for cross-cutting themes.
   - **Theme Toggle** (top-right sun/moon icon): Follows your OS light/dark preference by default; click to override or return to system mode.
2. **Center Workspace (List & Compare Views)**
   - **Search Bar (`⌘K` / `Ctrl+K`)**: Instant full-text search across titles, authors, journals, abstracts, notes, DOIs, cite keys, tags, and areas.
   - **List / Compare Switcher**: Toggle between the compact reference list and the interactive **Comparison Table** built from typed `custom:` fields.
   - **Filter & Sort Bar**: Filter by Label or Reading Status, and sort by Year, Cite Key, Title, or Author.
   - **Batch Actions**: Check multiple items to add an area, apply a tag, mark them as Read, export them, or delete them in one step.
3. **Right Inspector Pane** (appears when you click a paper)
   - **Info**: Edit metadata and typed custom fields, run **Verify DOI** (Crossref + retraction check) or **Find OA PDF**, mark LLM fields as **Verified**, and open external DOI links.
   - **PDF**: Attach validated PDFs by SHA-256, view inline, open in a new tab, download, or unlink.
   - **Cite**: Live formatted citations (APA 7th, Nature, IEEE, Chicago, MLA 9th), in-text citations, LaTeX `\cite{key}`, and BibTeX with 1-click copy.
   - **Notes**: Edits `notes/<cite_key>.md` directly in Markdown (git-tracked and FTS5-indexed).

---

## 3. Adding & Importing References

Click **+ Add Reference** in the top toolbar to open the import dialog.

![Add References Modal](docs/screenshots/import-modal.png)

### A. By Identifier — Single-Click DOI / PMID / arXiv + Auto OA PDF
1. Select the **DOI / PMID / arXiv** tab.
2. Paste one or more identifiers (one per line or comma-separated):
   - DOI: `10.1038/s41467-025-63406-1` or `https://doi.org/10.1038/nature14539`
   - PubMed: `PMID:34035898` or `34035898`
   - arXiv: `1706.03762`, `arXiv:1706.03762v7`, or `https://arxiv.org/abs/1706.03762`
3. Optionally enter comma-separated **Areas** and **Tags**.
4. Leave **"Automatically download & validate Open-Access PDF when available"** checked (default).
5. Click **Add & Fetch PDF** — in one click, CiteVault resolves metadata, writes `records/<cite_key>.yaml`, and automatically downloads, validates, and attaches the Open-Access PDF (via arXiv, Unpaywall, OpenAlex, Europe PMC, Crossref, or Semantic Scholar).
   - Prefer to inspect a batch before saving? Click **Preview First** instead, review any **Duplicate** badges, and then click **Import**.

### B. By PDF Upload
1. Select the **PDF Upload** tab.
2. Drag and drop one or more `.pdf` files (or click to browse).
3. Optionally enter **Areas** and **Tags** (or check *Skip PDF validation gate* for short/scanned PDFs).
4. Click **Upload & Import**.
   - CiteVault scans the first pages for a **DOI** or **arXiv ID** to auto-fetch full metadata (falling back to embedded PDF metadata if none is found).
   - The PDF is validated and stored by SHA-256 hash in `files/sha256/`.

### C. By BibTeX (`.bib`) or RIS (`.ris`)
1. Select the **BibTeX / RIS** tab.
2. Either drag-and-drop a `.bib` or `.ris` file, or paste raw BibTeX/RIS text and click **Parse Text**.
3. Preview the parsed entries (duplicates are flagged automatically), optionally enter **Areas** and **Tags**, choose whether to auto-download OA PDFs, and click **Import**.

### D. Manual Entry
1. Select the **Manual Entry** tab.
2. Fill in Title, Authors (`Last, First; Last, First`), Type, Year, Journal/Venue, DOI/URL, Areas, and Tags.
3. Click **Save YAML Record**.

> **Cite Keys**: CiteVault automatically generates clean, unique cite keys (e.g., `ge2025cis`, appending `a`, `b`, ... on collision).

---

## 4. Organizing, Comparing & Searching Your Library

### Areas, Labels & Tags
- Use **Areas** for multi-topic grouping (a paper can belong to multiple areas), **Labels** for paper role (`Foundational`, `Method`, `Benchmark`, `Review`, `Tool`, `Pipeline`), and **Tags** for fine-grained keywords.
- Click any Area, Label, or Tag in the sidebar to filter immediately.

### Interactive Comparison Table

![Interactive Comparison Table View](docs/screenshots/compare-view.png)

- Click **Compare** in the top toolbar to view your filtered papers as a structured table built from each record's `custom:` fields (`Year`, `Label`, `Language / Workflow`, `Plant Support`, `Data Types`, `Containers`, `Models`, `Access`, `Abstract Checked`).
- Click any row to edit its fields in the Inspector, or use **Copy Markdown** / **Download CSV** to export the table directly into your manuscript.

### Full-Text Search
- Press **`⌘K`** (macOS) or **`Ctrl+K`** (Windows/Linux) to jump to the search bar.
- Search matches words and prefixes across titles, authors, journals, cite keys, abstracts, DOIs, tags, areas, contributions, and Markdown notes via the rebuildable SQLite FTS5 index.

---

## 5. Working with PDFs & Notes

### Attaching, Validating & Viewing PDFs
1. Select a reference and click the **PDF** tab in the right Inspector pane.
2. Drag and drop a `.pdf` file (or click the dropzone) to validate and attach it by SHA-256.
   - If a PDF is rejected by the validation gate (e.g. a 1-page figure or short scanned file), you can choose to attach it anyway.
3. Attached PDFs display their SHA-256 prefix, size, page count, and word count, with quick actions:
   - **Click the filename** to preview it inline in the embedded PDF viewer.
   - **External link icon** to open full-screen in a new browser tab.
   - **Download icon** to save a copy.
   - **Trash icon** to unlink the PDF from the record.
- You can also click **Find OA PDF** in the **Info** tab at any time to run the Open-Access resolver on an existing paper.

### Reading Notes
- Open the **Notes** tab in the Inspector to write notes in Markdown.
- Notes are saved directly to `notes/<cite_key>.md` (git-tracked and immediately searchable).

---

## 6. Citing & Exporting

### Single Reference Quick Copy

![Cite Inspector Panel](docs/screenshots/cite-inspector.png)

1. Select a reference and open the **Cite** tab in the Inspector.
2. Pick a style (**APA 7th**, **Nature**, **IEEE**, **Chicago (Author-Date)**, or **MLA 9th**). All styles render 100% offline.
3. Click **Copy** next to Bibliography Entry, In-Text Citation, LaTeX `\cite{key}`, or BibTeX.

### Bulk Export

![Export Citations Modal](docs/screenshots/export-modal.png)

1. Click **Export** in the top toolbar (or check specific papers and click **Export Selected**).
2. Choose the **Scope**: *Selected*, *Current View*, or *Entire Library*.
3. Choose the **Format**:
   - **BibTeX (`.bib`)** — for LaTeX / Overleaf
   - **RIS (`.ris`)** — for Zotero, EndNote, Mendeley, etc.
   - **CSL-JSON (`.json`)** — for Pandoc / Word / Google Docs + CSL
   - **Comparison Table (Markdown `.md` or CSV `.csv`)**
   - **Formatted Bibliography (`.txt`)** — APA, Nature, IEEE, Chicago, or MLA
4. Click **Copy** or **Download File**.

---

## 7. Data Storage, Backup & Configuration

Both the CLI and the Web UI share the exact same library layout (defaults to `./library/` when running `make serve`, or any folder passed via `citevault ui --lib <path>` or `CITEVAULT_LIB`):

```text
library/
├── .gitignore            # tracks records/ & notes/; ignores files/ & .citevault/
├── citevault.toml        # filename template & PDF validation thresholds
├── records/              # one plain-text YAML file per paper (git-tracked)
├── notes/                # Markdown notes linked by cite_key (git-tracked)
├── files/sha256/         # content-addressed PDFs (sync via Syncthing / rclone)
└── .citevault/           # disposable SQLite FTS5 index & HTTP cache
```

### Environment Variables
| Variable | Default | Description |
| :--- | :--- | :--- |
| `PORT` | `8420` | Port used by `make serve` / `make dev` |
| `CITEVAULT_LIB` | `./library` (or cwd) | Path to the CiteVault library directory |
| `CITEVAULT_EMAIL` | *(none)* | Contact email for Crossref / Unpaywall / OpenAlex polite pools (also configurable in `~/.config/citevault/config.toml`) |
| `S2_API_KEY` | *(none)* | Optional Semantic Scholar API key |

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
| `citevault mcp --lib ~/my-reading-list` | Start the Model Context Protocol (MCP) server over stdio for AI assistants |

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

## 9. Copyright, Open Access & Licensing

- **Legitimate Open-Access routes only:** CiteVault only queries public scholarly APIs (Unpaywall, Europe PMC, OpenAlex, Semantic Scholar, Crossref, PMC, arXiv) and never bypasses paywalls or publisher bot protection. Paywalled or blocked papers are recorded as `free-not-downloaded` (with the official URL) or `no-open-copy-found` so you can download them yourself via institutional/library access and attach them locally.
- **Never commit PDFs to git:** `citevault init` automatically ignores `files/` and `.citevault/` in `.gitignore`, so only plain-text metadata (`records/*.yaml`) and your own Markdown notes (`notes/*.md`) are tracked in git.
- **Publisher abstracts in public repos:** Bibliographic facts (title, authors, year, journal, DOI, tags, your own notes) are safe to share publicly, whereas publisher abstracts may carry copyright restrictions. Use `--no-abstract` with `citevault add` or `citevault export --format csl-json --no-abstract` when maintaining or exporting a **public** reading-list repository.
- **Licenses & Attribution:** CiteVault is MIT-licensed ([LICENSE](LICENSE)). Unmodified Citation Style Language (CSL) styles and locales bundled via `@citation-js/plugin-csl` are licensed under **CC BY-SA 3.0** and attributed in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) (both files are also included inside the Windows installer).

---

## 10. Troubleshooting

- **`address already in use` on startup**: Run with a different port, e.g., `PORT=9000 make serve`.
- **DOI / PMID / arXiv lookup fails**: Verify your internet connection; external APIs (Crossref, OpenAlex, PubMed, arXiv) are only contacted during identifier lookup or PDF DOI enrichment. Everything else works 100% offline.
- **Running the test suites**:
  ```bash
  make test
  ```
