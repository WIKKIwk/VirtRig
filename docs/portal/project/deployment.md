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

## 2. Automated Verification Workflow (`.github/workflows/docs.yml`)

Every push and pull request runs `.github/workflows/docs.yml` using least-privilege **`permissions: contents: read`**:
1. Validates `src/virtrig/hardware/catalog.json` via `pytest tests/test_hardware_catalog.py`.
2. Confirms generated Hardware Hub files are in sync (`scripts/generate_hardware_hub.py --check`).
3. Validates all tutorial and example YAML profiles via `virtrig validate`.
4. Runs `uv run zensical build --clean --strict`.
5. Runs `scripts/verify_docs_site.py` to check internal links, static JSON integrity, zero local machine paths, and zero credentials.

---

## 3. Enabling GitHub Pages (Requires Maintainer Approval)

!!! note "Current Deployment Status"
    GitHub Pages is **prepared and verified locally + in CI**, but **not yet enabled** in repository settings pending explicit maintainer approval.

When ready to publish publicly to `https://wikkiwk.github.io/VirtRig/`:

1. In GitHub repository **Settings → Pages → Build and deployment**, set **Source** to **GitHub Actions** (no `gh-pages` branch required).
2. Add the official least-privilege deployment job to `.github/workflows/docs.yml` (scoped strictly to `main` pushes):

```yaml
  deploy:
    if: github.event_name == 'push' && github.ref == 'refs/heads/main'
    needs: verify-docs
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pages: write
      id-token: write
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/configure-pages@v5
      - uses: actions/download-artifact@v4
        with:
          name: virtrig-docs-site
          path: site/
      - uses: actions/upload-pages-artifact@v3
        with:
          path: site/
      - id: deployment
        uses: actions/deploy-pages@v4
```
