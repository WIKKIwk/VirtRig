# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, CI root-cause fixes, package build & clean-install verification, security/license audits, and release readiness.
>
> **Last updated:** 2026-12-05

---

## 1. Current Milestone: Milestone 3 — Public Release Readiness (`v0.3.0rc1`) — Complete (Pending Maintainer Approval to Push/Publish)

| # | Deliverable | Status | Location |
| :--- | :--- | :--- | :--- |
| 1 | GitHub Actions CI log audit & Windows Python 3.11/3.12 root-cause fix | Done | `src/virtrig/clock.py`, `tests/test_audit_regressions.py` |
| 2 | Canonical Apache-2.0 `LICENSE` text (`apache.org` exact match) | Done | `LICENSE`, `NOTICE`, `pyproject.toml` |
| 3 | Repository discoverability metadata (Description + 12 Topics) | Prepared (awaiting approval) | `docs/GITHUB_METADATA.md` |
| 4 | Built-in `pytest11` plugin & `SyncSimulationHarness` | Done | `src/virtrig/testing/pytest_plugin.py`, `sync_harness.py`, `tests/test_pytest_plugin.py` |
| 5 | Ready-to-run YAML device profiles & minimal SDK quickstart | Done | `examples/profiles/`, `examples/quickstart/minimal_sdk.py` |
| 6 | Docker support (non-root `python:3.12-slim`) | Done (build not locally executed; no Docker daemon) | `Dockerfile`, `.dockerignore` |
| 7 | Redesigned public `README.md` (`Real protocols. Virtual devices.`) | Done | `README.md` |
| 8 | Community guides (adapter tutorial, profile guide, opportunities, security, issue templates) | Done | `CONTRIBUTING.md`, `SECURITY.md`, `docs/TUTORIAL_FIRST_ADAPTER.md`, `docs/CONTRIBUTING_PROFILES.md`, `docs/CONTRIBUTION_OPPORTUNITIES.md`, `.github/ISSUE_TEMPLATE/` |
| 9 | Release engineering (SemVer `0.3.0rc1`, PyPI Trusted Publishing OIDC workflow, release notes, build guide) | Done | `.github/workflows/release.yml`, `docs/RELEASING.md`, `docs/releases/v0.3.0-rc.1.md`, `CHANGELOG.md` |
| 10 | Wheel & sdist build + clean virtual environment install verification | Done | `dist/virtrig-0.3.0rc1-py3-none-any.whl`, `dist/virtrig-0.3.0rc1.tar.gz` |
| 11 | Secret/private-path scan & OSV dependency vulnerability audit | Done | `scripts/audit_security.py`, `scripts/audit_licenses.py` |

---

## 2. CI & License Audit — Confirmed Root Causes & Fixes

1. **GitHub Actions CI failure (Run `47490064868` on `4236a31`):**
   - *Observed:* 9 of 11 jobs passed (Ubuntu Python 3.11/3.12/3.13, macOS Python 3.11/3.12/3.13, Windows Python 3.13, Lint & Typecheck, Dependency & License Audit). Only `Test (windows-latest / Python 3.11)` and `Test (windows-latest / Python 3.12)` failed on `test_fault_malformed_partial_and_state_change` (`assert (199.687 - 199.687) >= 0.025`).
   - *Root cause:* On Windows with Python <= 3.12, `time.monotonic()` uses `GetTickCount64` (`15.625 ms` resolution), which causes `asyncio`'s event loop to treat `asyncio.sleep(0.015)` (`<= _clock_resolution`) as already expired (`0.000 ms` actual sleep).
   - *Fix:* Switched `SystemClock.now()` to high-resolution `time.perf_counter()` and added a coarse-timer guard inside `SystemClock.sleep()` so sub-tick sleeps never return in `0 ms`. Updated timing assertions to `time.perf_counter()` and added regression test `test_regression_system_clock_guards_against_coarse_os_timer_resolution`.
2. **GitHub License Detection (`Other` / `NOASSERTION`):**
   - *Root cause:* Minor wording substitutions in Sections 1, 4(c), 4(d), and Appendix caused GitHub's `licensee` matcher to reject `LICENSE` as non-canonical.
   - *Fix:* Replaced `LICENSE` with the exact byte-for-byte canonical text from `https://www.apache.org/licenses/LICENSE-2.0.txt` (verified via `diff -u`). GitHub detection will update to `Apache-2.0` once pushed.

---

## 3. Actual Verification Results

### Local Test Suites
- **macOS (`Darwin 27.3.0 arm64`) — Python `3.12.13`:**
  - `uv run pytest -v`: **55 passed, 0 failed**
  - `uv run ruff check .`: Passed (`All checks passed!`)
  - `uv run ruff format --check .`: Passed (all files formatted)
  - `uv run mypy src tests examples scripts`: Passed (`Success: no issues found in 57 source files`)
  - `uv run python scripts/audit_licenses.py`: Passed (all 6 runtime dependencies MIT / BSD / PSF-2.0)
  - `uv run python scripts/audit_security.py`: Passed (`0` private paths/credentials; `0` known OSV vulnerabilities across all 6 runtime dependencies)
- **macOS (`Darwin 27.3.0 arm64`) — Python `3.11.15`:**
  - `pytest`: **55 passed, 0 failed**

### Packaging & Clean Virtualenv Verification
- **PyPI Name Check:** `https://pypi.org/pypi/virtrig/json` -> HTTP `404` (available; **not** published).
- **Artifacts Built:** `dist/virtrig-0.3.0rc1.tar.gz` and `dist/virtrig-0.3.0rc1-py3-none-any.whl` (includes `LICENSE`, `NOTICE`, `py.typed`, `console_scripts`, `pytest11`).
- **Clean Venv Install (`virtrig` wheel only):** Installed cleanly in isolated venv; verified `virtrig plugins --json`, `virtrig validate` on all profiles & scenarios, and `examples/quickstart/minimal_sdk.py` executed from `/tmp`.
- **Plain `pytest` (no `pytest-asyncio`) Install:** Verified `pytest 9.2.0` auto-loads `plugins: virtrig-0.3.0rc1` and passes `virtrig_sync` test without `pytest-asyncio`.

### CI Status Summary
- **Ubuntu Linux (Python 3.11 / 3.12 / 3.13):** Passed on GitHub Actions (`4236a31`).
- **macOS (Python 3.11 / 3.12 / 3.13):** Passed on GitHub Actions (`4236a31`) + locally (`3.11`, `3.12`).
- **Windows (Python 3.13):** Passed on GitHub Actions (`4236a31`).
- **Windows (Python 3.11 / 3.12):** Root cause fixed locally with regression test; awaiting approved push to re-verify on hosted Windows CI runners.

---

## 4. Remaining Limitations & Pending Maintainer Actions

### Remaining Limitations
1. TCP transport only in `v0.3.0rc1` (Serial/PTY, UDP, TLS, OPC UA, Modbus RTU/ASCII, MT-SICS Level 2/3 out of scope).
2. `Dockerfile` created and reviewed, but `docker build` / `docker run` was not executed locally (no Docker daemon installed on this host).
3. Windows Python 3.11/3.12 CI green status and GitHub `Apache-2.0` license badge detection will only refresh remotely after approved commit & push.

### Actions Requiring Maintainer Approval (Not Executed Automatically)
1. Review local changes, commit Milestone 3, and push to `origin main`.
2. Verify GitHub Actions CI turns 100% green across all 12 jobs and GitHub detects `Apache-2.0`.
3. Apply repository Description & 12 Topics from `docs/GITHUB_METADATA.md`.
4. Configure PyPI Trusted Publisher (`virtrig`, `WIKKIwk/VirtRig`, `release.yml`, environment `pypi`) and push tag `v0.3.0-rc.1` / create GitHub pre-release using `docs/releases/v0.3.0-rc.1.md`.
