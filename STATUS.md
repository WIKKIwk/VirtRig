# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, CI verification results, release candidate status, and remaining manual actions.
>
> **Last updated:** 2026-12-05

---

## 1. Current Milestone: `v0.3.0-rc.1` Public Release Candidate — Launched on GitHub

| # | Deliverable | Status | Reference |
| :--- | :--- | :--- | :--- |
| 1 | GitHub Actions CI matrix (Ubuntu/macOS/Windows × Python 3.11/3.12/3.13) | **13/13 Passing** | CI Run `47501664674` |
| 2 | Docker build & live TCP container smoke test | **Passing** | CI Job `Docker Build & Container Smoke Test` |
| 3 | GitHub License detection | **Verified `Apache-2.0`** | `spdx_id: Apache-2.0` via GitHub API |
| 4 | GitHub repository description & 12 topics | **Applied** | `https://github.com/WIKKIwk/VirtRig` |
| 5 | Wheel & sdist build, checksums, and clean venv install | **Verified** | `virtrig-0.3.0rc1-py3-none-any.whl`, `virtrig-0.3.0rc1.tar.gz`, `SHA256SUMS.txt` |
| 6 | PyPI package name (`virtrig`) availability recheck | **Available (HTTP 404)** | Not published yet (awaiting explicit approval) |
| 7 | Git tag `v0.3.0-rc.1` & GitHub Pre-Release | **Published** | `https://github.com/WIKKIwk/VirtRig/releases/tag/v0.3.0-rc.1` |
| 8 | PyPI Trusted Publishing OIDC workflow | **Prepared (Manual Gate)** | `.github/workflows/release.yml`, `docs/RELEASING.md` |

---

## 2. Verified CI Matrix Results (GitHub Actions Run `47501664674`)

All **13/13** jobs completed with `conclusion=success`:
- `Lint & Typecheck` (`ruff check`, `ruff format --check`, `mypy`): **success**
- `Dependency & License Audit` (`audit_licenses.py`, `audit_security.py` OSV scan): **success**
- `Build & Clean Install Check` (`uv build` + clean venv wheel install + CLI checks): **success**
- `Docker Build & Container Smoke Test` (`docker build` + CLI + real TCP `PING`/`READ?` against running container): **success**
- `Test (ubuntu-latest / Python 3.11, 3.12, 3.13)`: **success** (55/55)
- `Test (macos-latest / Python 3.11, 3.12, 3.13)`: **success** (55/55)
- `Test (windows-latest / Python 3.11, 3.12, 3.13)`: **success** (55/55 — confirmed fix for Windows Python 3.11/3.12 coarse `time.monotonic()` root cause)

---

## 3. Security, License & Packaging Verification

- **GitHub License API:** `Apache License 2.0` (`spdx_id: Apache-2.0`), exact byte-for-byte match with `https://www.apache.org/licenses/LICENSE-2.0.txt`.
- **Runtime Dependency License Audit:** All 6 dependencies (`pydantic`, `pydantic-core`, `annotated-types`, `typing-extensions`, `PyYAML`, `pymodbus`) use Apache-2.0-compatible permissive licenses (MIT / BSD / PSF-2.0).
- **Security Audit:** `0` private paths/credentials in tracked files; `0` known vulnerabilities across all 6 runtime dependencies via OSV (`api.osv.dev`).
- **Distribution Verification:** Both `virtrig-0.3.0rc1-py3-none-any.whl` and `virtrig-0.3.0rc1.tar.gz` verified in isolated virtualenvs (including plain `pytest 9.2.0` without `pytest-asyncio`).

---

## 4. Remaining Limitations & Manual Actions for PyPI

### Remaining Limitations
- TCP transport only in `v0.3.0-rc.1` (Serial/PTY, UDP, TLS, OPC UA, Modbus RTU/ASCII, MT-SICS Level 2/3 planned/out of scope).

### Manual Actions Before Final PyPI Publication (Pending Maintainer Approval)
1. Configure a pending Trusted Publisher on `https://pypi.org/manage/account/publishing/`:
   - Project name: `virtrig` | Owner: `WIKKIwk` | Repo: `VirtRig` | Workflow: `release.yml` | Environment: `pypi`.
2. Create GitHub Environment `pypi` in `https://github.com/WIKKIwk/VirtRig/settings/environments`.
3. Once approved, run GitHub Actions workflow **Release & Publish (PyPI Trusted Publishing)** on tag `v0.3.0-rc.1` with `publish_to_pypi: true`.
