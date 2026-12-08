# ADR-0006: Documentation Portal & Hardware Hub Architecture

- **Status:** Accepted (2026-12-08)
- **Deciders:** VirtRig Maintainers
- **Related Research:** [`docs/research/DOCUMENTATION_PLATFORM_COMPARISON.md`](../research/DOCUMENTATION_PLATFORM_COMPARISON.md)

---

## Context

VirtRig has accumulated rich technical documentation, 35 audited virtual hardware provider entries in `src/virtrig/hardware/catalog.json` (schema `2.0`), three verified practical tutorials, and cross-platform interoperability evidence. However, browsing raw Markdown files on GitHub makes it difficult for a first-time developer to:
1. Search across protocols, transports, and hardware providers.
2. Filter the 35 hardware providers by category, OS, verification status, capability level (`L1`/`L2`/`L3`), and privileges.
3. Distinguish current stable `v0.5.0` features from `v0.6.0-rc.1` pre-release and research-only capabilities without wading through internal milestone audit reports.

We need a static documentation portal deployable to GitHub Pages under `/VirtRig/` that keeps VirtRig's core dependencies untouched, avoids duplicating `catalog.json`, and stays easy for external contributors to edit.

---

## Decision

1. **Static Site Generator — Zensical (`zensical>=0.1.5,<1`, MIT):**
   - Selected over `mkdocs-material` (transitioning to Zensical with `mkdocs` 1.6.1 last updated Oct 2025), `sphinx 9.2.0` (requires Python `>= 3.13` and `.rst`-first ergonomics), and `VitePress`/`Docusaurus` (require a separate Node.js/npm toolchain).
   - Configured via a single root `zensical.toml` with `docs_dir = "docs/portal"`, `site_dir = "site"`, and `site_url = "https://wikkiwk.github.io/VirtRig/"`.
   - Installed strictly inside `[dependency-groups] docs` in `pyproject.toml` so `pip install virtrig` adds **zero** new runtime dependencies.

2. **Curated Portal Root (`docs/portal/`) Separated from Internal Audits:**
   - Primary onboarding documentation lives under `docs/portal/` rather than dumping internal milestone audits (`docs/audits/`, `docs/research/`, `docs/issues/`) directly into top-level navigation.
   - Internal research/audit reports remain linked transparently on GitHub as primary evidence where relevant.

3. **Single Source of Truth for the Hardware Hub (`scripts/generate_hardware_hub.py`):**
   - Reads `src/virtrig/hardware/catalog.json` directly through `virtrig.hardware.load_hardware_catalog()` (enforcing Pydantic schema `2.0` validation).
   - Deterministically generates:
     - `docs/portal/hardware-hub/index.md` (overview + interactive static filter table),
     - 8 category pages (`docs/portal/hardware-hub/categories/<category>.md`),
     - 35 individual provider detail pages (`docs/portal/hardware-hub/providers/<id>.md`),
     - `docs/portal/assets/hardware-catalog.json` (compact static dataset powering lightweight, dependency-free client-side filtering by category, OS, verification status, capability level, privilege tier, and keyword).
   - Zero manual duplication of provider metadata.

4. **Version Separation Without Unnecessary Infrastructure:**
   - Clearly separates **Stable (`v0.5.0`)**, **Pre-Release (`v0.6.0-rc.1`)**, and **Development (`main`)** via explicit version notices, install tabs, and per-recipe/per-transport release badges.
   - Defers multi-branch snapshot tooling (e.g., `mike`) until VirtRig maintains multiple concurrent stable minor versions.

5. **Least-Privilege GitHub Pages Preparation (`.github/workflows/docs.yml`):**
   - Runs automated verification on every push/PR (`contents: read` only): validates `catalog.json`, checks generated Hardware Hub freshness, validates tutorial/example configs, builds with `zensical build --clean --strict`, and runs an automated HTML internal-link, base-path, and secret/local-path leak validator (`scripts/verify_docs_site.py`).
   - GitHub Pages deployment remains **disabled by default** (documented with exact least-privilege `pages: write` / `id-token: write` deployment job template) until the maintainer explicitly enables GitHub Pages in repository settings.

---

## Consequences

- **Positive:** Sub-second static builds (`< 1 s`), zero Node.js toolchain, full-text static search + client-side multi-facet Hardware Hub filter, strict link checking, guaranteed synchronization between `catalog.json` and portal pages, and zero runtime dependency bloat.
- **Trade-offs:** `zensical` is at `0.1.x` (active rapid evolution); we pin `<1` in the `docs` dependency group and test strict builds in CI on every PR. Because `zensical.toml` uses standard Markdown and Material-compatible extensions, switching back to `mkdocs-material` if ever needed remains low-cost.
