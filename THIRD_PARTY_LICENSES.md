# Third-Party Licenses & Attribution

CiteVault's own source code is licensed under the [MIT License](LICENSE).
CiteVault bundles and depends on the following third-party open-source works:

---

## Citation Style Language (CSL) Styles & Locales

- **Upstream Repositories:**
  - Styles: <https://github.com/citation-style-language/styles>
  - Locales: <https://github.com/citation-style-language/locales>
- **License:** Creative Commons Attribution-ShareAlike 3.0 Unported (**CC BY-SA 3.0**)
- **License Text:** <https://creativecommons.org/licenses/by-sa/3.0/>
- **Modification Status:** The official CSL style files and locale files bundled inside the frontend distribution (via `@citation-js/plugin-csl`, e.g., APA and English locale definitions) are **unmodified** copies from the upstream Citation Style Language repositories.
- *(Note: The compact inline CSL templates for `nature`, `ieee`, `chicago`, and `mla` in `frontend/src/lib/citations.ts` were authored directly for CiteVault and are covered by CiteVault's MIT License.)*

---

## Core Open-Source Dependencies

### Python
- **FastAPI**, **Typer**, **Pydantic**, **Rich**, **PyYAML**, **bibtexparser**, **rispy**: MIT License
- **Uvicorn**, **HTTPX**, **pypdf**: BSD-3-Clause License
- **python-multipart**: Apache-2.0 License

### JavaScript / Frontend
- **React**, **React DOM**, **TanStack Query**, **@citation-js/core**, **@citation-js/plugin-csl**, **Vite**: MIT License
- **Lucide Icons**: ISC License
