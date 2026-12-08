---
description: "Build, verify, and preview the VirtRig Zensical documentation portal locally and understand its least-privilege GitHub Pages Actions deployment pipeline."
---
# Local Preview & GitHub Pages Deployment

VirtRig builds its static documentation portal using **Zensical** (`zensical.toml`) and generates all Hardware Hub pages automatically from `src/virtrig/hardware/catalog.json`.

---

## 1. Local Build & Live Preview

```bash
# Install dev + docs tools (does not affect runtime package dependencies)
uv sync --dev --group docs

# 1. Regenerate Hardware Hub pages from src/virtrig/hardware/catalog.json
uv run python scripts/generate_hardware_hub.py

# 2. Strict static build (aborts on warnings) -> outputs to ./site/
uv run zensical build --clean --strict

# 3. Run automated internal-link, base-path, and leak verification
uv run python scripts/verify_docs_site.py

# 4. Serve locally with live reload
uv run zensical serve
```

### Testing Under the GitHub Pages Base Path (`/VirtRig/`)

Because GitHub project sites serve under `https://wikkiwk.github.io/VirtRig/`, you can verify subpath asset resolution locally by serving `site/` mounted at `/VirtRig/`:

```bash
mkdir -p /tmp/virtrig-pages-preview
ln -sfn "$(pwd)/site" /tmp/virtrig-pages-preview/VirtRig
python3 -m http.server 8080 --bind 127.0.0.1 --directory /tmp/virtrig-pages-preview
# Open http://127.0.0.1:8080/VirtRig/
```

---

## 2. Automated Verification & GitHub Pages Deployment (`.github/workflows/docs.yml`)

Every push and pull request runs the `verify-docs` job in `.github/workflows/docs.yml` using least-privilege **`permissions: contents: read`**:
1. Validates `src/virtrig/hardware/catalog.json` via `pytest tests/test_hardware_catalog.py tests/test_tutorials.py`.
2. Confirms generated Hardware Hub files are in sync (`scripts/generate_hardware_hub.py --check`).
3. Validates all tutorial, example, and regression YAML profiles via `virtrig validate`.
4. Runs `uv run zensical build --clean --strict`.
5. Runs `scripts/verify_docs_site.py` to check internal links, `/VirtRig/` base-path resolution, static JSON integrity, zero local machine paths, and zero credentials.

---

## 3. GitHub Pages Production Deployment

!!! success "Live Public Portal"
    GitHub Pages is enabled with **GitHub Actions** (`build_type: workflow`) and HTTPS enforced at [https://wikkiwk.github.io/VirtRig/](https://wikkiwk.github.io/VirtRig/).

Only after `verify-docs` passes on `main` pushes (or manual `workflow_dispatch`) does the dedicated `deploy` job run:

- **Least-privilege permissions:** `verify-docs` and pull requests receive only `contents: read`; only the `deploy` job receives `pages: write` and `id-token: write`.
- **Official GitHub Pages actions:** `actions/upload-pages-artifact@v5`, `actions/configure-pages@v6`, and `actions/deploy-pages@v5`.
- **Safe concurrency:** `group: "pages"` with `cancel-in-progress: false` so active production deployments are never interrupted mid-flight.
- **Target environment:** `github-pages` deploying strictly the verified `site/` artifact (no `gh-pages` branch required).
