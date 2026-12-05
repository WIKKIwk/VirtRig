# Releasing VirtRig

## 1. Versioning Policy

VirtRig adheres to [Semantic Versioning 2.0.0](https://semver.org/) and [PEP 440](https://peps.python.org/pep-0440/):
- Pre-1.0 releases use `0.MINOR.PATCH` (breaking API changes bump `MINOR`).
- Release candidates map SemVer tags (`v0.3.0-rc.1`) to PEP 440 package versions (`0.3.0rc1`) in `pyproject.toml` and `src/virtrig/__init__.py`.

---

## 2. Reproducible Local Build & Verification

```bash
# 1. Clean previous artifacts
rm -rf dist/

# 2. Run full verification suite
uv sync --dev --python 3.12
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests examples scripts
uv run pytest -v
uv run python scripts/audit_licenses.py
uv run python scripts/audit_security.py

# 3. Build source distribution and wheel
uv build

# 4. Inspect archive contents (verify LICENSE, NOTICE, py.typed, no secrets or caches)
python3 -m zipfile -l dist/virtrig-*.whl
tar -tzf dist/virtrig-*.tar.gz

# 5. Test installation inside a clean temporary virtual environment
uv venv /tmp/virtrig-clean-test --python 3.12
uv pip install --python /tmp/virtrig-clean-test/bin/python dist/virtrig-*.whl
/tmp/virtrig-clean-test/bin/virtrig plugins --json
/tmp/virtrig-clean-test/bin/virtrig validate examples/profiles/modbus_tcp.yaml
rm -rf /tmp/virtrig-clean-test
```

---

## 3. PyPI Trusted Publishing Setup (One-Time, Maintainer Action)

VirtRig uses **PyPI OIDC Trusted Publishing** via [`.github/workflows/release.yml`](../.github/workflows/release.yml) so no long-lived PyPI API tokens are stored in GitHub Secrets.

1. Sign in to `https://pypi.org/manage/account/publishing/` -> **Add a new pending publisher**:
   - **PyPI Project Name:** `virtrig`
   - **Owner:** `WIKKIwk`
   - **Repository name:** `VirtRig`
   - **Workflow name:** `release.yml`
   - **Environment name:** `pypi`
2. In GitHub Repository Settings -> **Environments** -> create environment `pypi` (optionally add required reviewers).
3. Once CI is green on `main`, create and push a signed/annotated tag:
   ```bash
   git tag -a v0.3.0-rc.1 -m "VirtRig v0.3.0-rc.1"
   git push origin v0.3.0-rc.1
   ```
4. Create the GitHub Release using [`docs/releases/v0.3.0-rc.1.md`](releases/v0.3.0-rc.1.md) (mark as pre-release for `-rc.*` tags).
5. **PyPI Publication (explicit approval gate):** In GitHub Actions -> **Release & Publish (PyPI Trusted Publishing)** -> **Run workflow** -> select the release tag and set `publish_to_pypi: true`. Tag pushes alone run `verify-and-build` without publishing to PyPI automatically.
