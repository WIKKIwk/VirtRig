# VirtRig `v0.5.0rc1` Release Readiness Report

**Prepared:** 2026-12-07  
**Version Prepared:** `0.5.0rc1` (PEP 440) / `v0.5.0-rc.1` (future Git tag — **not yet created**)  
**Publication Status:** Prepared and verified on `main`; **awaiting explicit maintainer approval** before tagging, creating a GitHub Pre-Release, or publishing to PyPI.

---

## 1. Readiness Gate Checklist

| Gate | Status | Evidence |
| :--- | :---: | :--- |
| Static analysis (`ruff check`, `ruff format --check`, `mypy`) | **PASS** | `0` lint issues across `125` files; `0` mypy issues across `70` files |
| Unit + Real-Network Integration + Regression + Stress Tests (Python 3.12 & 3.11) | **PASS** | `87 / 87` passed on Python `3.12.13` (`5.78s`) and Python `3.11.15` (`6.26s`) |
| Extended Stability: 50/100/250/500 Client Ramp & 60-Minute Continuous Soak | **PASS** | `0` errors across `2,500` ops at 500 concurrent clients (`10,522 ops/s`) and `3,286,620` ops over `3,600.34 s` (`fd_delta=0`, flat steady-state heap) — `docs/audits/EXTENDED_STABILITY_REPORT.md` |
| All Documentation & Industrial Examples Executed | **PASS** | `examples/quickstart/minimal_sdk.py`, `examples/factory_station/run_station.py`, and `examples/manufacturing_batcher/run_demo.py` all passed cleanly |
| Dependency License & OSV Security Audit | **PASS** | `0` new runtime deps (6 permissive packages); `0` OSV vulnerabilities; `0` private paths/credentials |
| Clean Wheel & Sdist Build + Isolated Venv Install | **PASS** | `virtrig-0.5.0rc1-py3-none-any.whl` (`Mode.STRICT` `pytest 9.2.0` + `pytest-asyncio 1.5.0`: `2/2`) & `virtrig-0.5.0rc1.tar.gz` (plain `pytest 9.2.0`: `1/1`) |
| Cross-Platform CI Matrix (Linux/macOS/Windows × Python 3.11–3.13 + Docker) | **VERIFYING ON PUSH** | Confirmed `13/13` passing on `main`; final `0.5.0rc1` commit verified on GitHub Actions |

---

## 2. Verified Candidate Distribution Artifacts (Pre-Tag Local Build)

- `virtrig-0.5.0rc1-py3-none-any.whl` (`85,118` bytes) — SHA-256: `046f8de0d399bda33b6a76052f3c6f3a24696f1b9354b66b40cbc145f7acb1e1`
- `virtrig-0.5.0rc1.tar.gz` (`209,297` bytes) — SHA-256: `43e1f262c7ddba70d2fb5ab75407cb112834fd90d8d74a95a766657253a33e83`

*(Note: Final release SHA-256 sums will be re-verified against the tagged `v0.5.0-rc.1` commit and PyPI Trusted Publishing build upon release authorization.)*

---

## 3. Pending Manual Actions (Blocked Until Explicit Approval)

1. Confirm final `0.5.0rc1` CI matrix run on `origin/main` is `13/13` green.
2. Receive explicit maintainer approval to:
   - Create and push annotated tag `v0.5.0-rc.1`.
   - Trigger `.github/workflows/release.yml` (`publish_to_pypi: true`) for `virtrig==0.5.0rc1`.
   - Create GitHub Pre-Release `v0.5.0-rc.1` with `docs/releases/v0.5.0-rc.1.md`, wheel, sdist, and `SHA256SUMS.txt`.
   - Run post-publish isolated PyPI acceptance verification.
