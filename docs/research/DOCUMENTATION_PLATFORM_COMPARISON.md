# Documentation Platform Research & Comparison

**Date:** 2026-12-08 (UTC)  
**Purpose:** Evaluate established static documentation platforms for the **VirtRig Hardware Hub & Documentation Portal** (Milestone 13) using live upstream repository, PyPI, and CLI verification.

---

## 1. Candidate Evaluation Matrix (Verified 2026-12-08)

| Criterion | **Zensical (`0.1.5`)** | **MkDocs (`1.6.1`) + Material (`9.8.2`)** | **Sphinx (`9.2.0`) + Furo (`2025.12.19`)** | **VitePress (`2.0.0-alpha`)** | **Docusaurus (`v3`)** |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Upstream Repo & Maintenance** | [`zensical/zensical`](https://github.com/zensical/zensical) (`6,359` stars, pushed `2026-12-07`, active Material team successor) | [`mkdocs/mkdocs`](https://github.com/mkdocs/mkdocs) (`1.6.1`, last push `2025-10-20`) + [`squidfunk/mkdocs-material`](https://github.com/squidfunk/mkdocs-material) (`9.8.2`, transitioning to Zensical) | [`sphinx-doc/sphinx`](https://github.com/sphinx-doc/sphinx) (`8,115` stars, pushed `2026-12-07`) + [`pradyunsg/furo`](https://github.com/pradyunsg/furo) (`3,646` stars) | [`vuejs/vitepress`](https://github.com/vuejs/vitepress) (`18,561` stars, pushed `2026-12-07`, Vue/Vite) | React-based static docs framework (Meta Open Source) |
| **License Compatibility (Apache-2.0 repo)** | **MIT** (compatible) | **MIT / BSD-2-Clause** (compatible) | **BSD-2-Clause / MIT** (compatible) | **MIT** (compatible) | **MIT** (compatible) |
| **Python Compatibility (`3.11`–`3.13`)** | **`>= 3.11`** (verified on `3.12`) | **`>= 3.11`** | **`sphinx 9.2.0` requires `>= 3.13`** (breaks Python 3.11/3.12 local dev unless pinned to older `8.x`) | Requires **Node.js + npm** toolchain | Requires **Node.js + npm/yarn** toolchain |
| **Static Website Generation** | Pure static HTML/CSS/JS (`site/`), Rust-core build (`~0.2s`) | Pure static HTML/CSS/JS (`site/`), Python build | Pure static HTML/CSS/JS | Static HTML + Vue SPA hydration | Static HTML + React SPA hydration |
| **Full-Text Search** | Built-in client-side static search (`search.json`) | Built-in client-side static search (`search_index.json`) | Built-in JS search (less ergonomic than Material/Zensical) | Built-in MiniSearch | Requires Algolia DocSearch or third-party local plugin |
| **Mobile Responsiveness & Themes** | Modern responsive UI, light/dark/system palette toggle | Mature responsive UI, light/dark toggle | Clean responsive UI (Furo), light/dark toggle | Modern responsive UI, light/dark | Modern responsive UI, light/dark |
| **Code Highlighting & Copy** | Built-in Pygments + copy + annotations + tabs | Built-in Pygments + copy + tabs | Pygments + `sphinx-copybutton` extra | Shiki + copy | Prism + copy |
| **Catalog (`catalog.json`) Integration** | Clean pre-build Python generator writing Markdown + static JSON for client filter | Same pre-build Python generator (or `mkdocs-gen-files` plugin) | Custom Sphinx extension or pre-build RST/MyST generator | Pre-build script or Vue component | Pre-build script or React MDX component |
| **GitHub Pages Base Path (`/VirtRig/`)** | Native `site_url = "https://wikkiwk.github.io/VirtRig/"` + `zensical build --clean --strict` | Native `site_url` + `mkdocs build --strict` | Supported via `html_baseurl` | Supported via `base: '/VirtRig/'` | Supported via `baseUrl: '/VirtRig/'` |
| **Contributor Accessibility** | Plain Markdown + single `uv sync --group docs` | Plain Markdown + single `uv sync --group docs` | reStructuredText default (or extra `myst-parser` config) | Markdown + Node/Vue setup | MDX + Node/React setup |
| **Build Complexity & Extra Dependencies** | **Lowest:** 1 Python optional group (`zensical`), zero Node.js, zero plugins needed | Low: `mkdocs` + `mkdocs-material` (+ optional `mike`) | Medium: Sphinx + Furo + `myst-parser` + `sphinx-copybutton` | High for Python repo: dual Python + Node.js toolchain | Highest: React/Webpack/npm ecosystem |
| **Versioned Docs Strategy** | Clear explicit release separation (`v0.5.0` stable vs `v0.6.0-rc.1` RC vs `main`) today; compatible with `mkdocs.yml` / future multi-version deploys | Supports `mike` (`2.2.0`, `gh-pages` branch versioning) | ReadTheDocs or custom multi-build | Manual versioned folders | Built-in multi-version snapshots (high maintenance overhead) |

---

## 2. Live Verification Findings

1. **Zensical (`0.1.5`) verified locally:** Installed via `uv` in `135 ms` (MIT-licensed Rust binary wheel, Python `>= 3.11`). Verified `zensical build --clean --strict` executes in `~0.2 s`, produces clean static `site/` output with `search.json`, `sitemap.xml`, `404.html`, light/dark/system themes, and honors `site_url = "https://wikkiwk.github.io/VirtRig/"` and `docs_dir = "docs/portal"`.
2. **Sphinx `9.2.0` Python constraint:** Live PyPI inspection confirmed `sphinx==9.2.0` declares `requires-python >= 3.13`, which conflicts with VirtRig's supported Python `3.11` and `3.12` local environments unless pinned to legacy `8.x`.
3. **Node.js frameworks (VitePress / Docusaurus):** Adding a `package.json`, lockfile, and `node_modules` tree to a zero-bloat Python repository adds unnecessary CI, security-audit, and contributor-onboarding friction when Python-native static generators deliver identical static search, dark/light themes, and fast loads.
4. **Versioning Pragmatism:** VirtRig currently maintains one published stable line (`v0.5.0`) and one pre-release candidate (`v0.6.0-rc.1`). Multi-branch snapshot tooling (such as `mike` pushing to a `gh-pages` branch) introduces unnecessary deployment complexity before multiple parallel minor releases exist. Explicit version banners, side-by-side install guidance, and per-feature availability tags (`v0.5.0` vs. `v0.6.0-rc.1` vs. `main`) give developers immediate clarity with zero extra infrastructure.

---

## 3. Recommendation

Adopt **Zensical (`zensical>=0.1.5,<1`, MIT)** configured via root `zensical.toml`, installed strictly in a separate PEP 735 `[dependency-groups] docs` group (zero changes to `[project.dependencies]`), paired with a deterministic stdlib Python generator (`scripts/generate_hardware_hub.py`) that transforms `src/virtrig/hardware/catalog.json` into structured Hardware Hub pages and a static JSON dataset for client-side multi-facet filtering. See [`ADR-0006`](../decisions/ADR-0006-documentation-portal-architecture.md).
