# Release Qualification & Post-Publication Verification (`v0.7.0-rc.1`)

> **Decision:** **GO — Published & Independently Verified**  
> **Release Candidate:** `v0.7.0-rc.1` (`virtrig==0.7.0rc1`, pre-release; `v0.6.0` preserved as `Latest` stable)  
> **Tag Commit:** `da24ed7`  
> **Verification Date:** `2026-12-11`  
> **PyPI Pre-Release URL:** <https://pypi.org/project/virtrig/0.7.0rc1/>  
> **GitHub Pre-Release URL:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.1>  
> **Live Documentation Portal:** <https://wikkiwk.github.io/VirtRig/>

---

## 1. Release Gate Summary (Pre-Tag Qualification)

| Release Gate | Result | Exact Evidence |
| :--- | :---: | :--- |
| **Cross-Platform CI Matrix (`da24ed7`)** | **PASS (`16/16`)** | Run [`#48709873009`](https://github.com/WIKKIwk/VirtRig/actions/runs/48709873009) — Ubuntu/macOS/Windows × Python `3.11`/`3.12`/`3.13`, plus **3-OS Optional Printing & IPP Extras** (`ubuntu-latest` with `cups-ipp-utils`, `macos-latest` with inbox `ippeveprinter`, `windows-latest` native document/thermal rendering), Lint & Typecheck, Dependency & License Audit, Build & Clean Install Check, Docker Build & Smoke Test. |
| **Documentation Portal Verification & Deployment** | **PASS (`2/2`)** | Run [`#48709872829`](https://github.com/WIKKIwk/VirtRig/actions/runs/48709872829) — `76` HTML pages (`75` unique meta descriptions), `4,575` internal links (`0` broken), `89` assets (`0` leaks), deployed to GitHub Pages. |
| **Ruff & Mypy (Core + Full + Isolated External Scripts)** | **PASS** | `ruff check .` (`0` errors), `ruff format --check .` (`322` files), `mypy src tests` (`83` files), `mypy src tests examples scripts` (`117` files), isolated `mypy --strict scripts/interop/serial/python_pyserial/client.py` & `scripts/app_compat/homeassistant/ha_driver.py` (`0` errors). |
| **Full Printing Stress & Reliability Qualification** | **PASS** | [`PRINTING_RELIABILITY_REPORT.md`](PRINTING_RELIABILITY_REPORT.md) — `1,000` ZPL (`307.52 jobs/s`, `p99=3.45 ms`), `1,000` ESC/POS (`245.21 jobs/s`, `p99=4.46 ms`), `100` multi-page IPP PDF (`200` pages, `4.41 jobs/s`, `p99=279.89 ms`, `0` spool leftovers), `80` mixed concurrent jobs, `15` start/stop/recovery cycles (`fd_delta=0`, `0` orphans). |
| **Printing Security Audit & Remediations** | **PASS** | [`PRINTING_SECURITY_AUDIT.md`](PRINTING_SECURITY_AUDIT.md) — Remediated `SEC-P1` through `SEC-P6` plus thermal `on_disconnect` races (`1420fd7`, `6274213`), `0` private paths/credentials, `0` OSV CVEs across core & optional wheels. |
| **Backward Compatibility & Third-Party App Suites (`0.7.0rc1` wheel)** | **PASS (`3/3`)** | Verified `v0.6.0 -> 0.7.0rc1` upgrade, all existing YAML profiles, and unmodified **Node-RED `5.0.10`** (`7.89s`), **Home Assistant Core `2026.12.1`** (`31.95s`), and **FUXA `v1.3.6-3098`** (`21.53s`) via `python3 scripts/app_compat/run.py all --virtrig-wheel ...`. |
| **Packaging & Core Dependency Integrity** | **PASS** | Wheel (`180,454 B`) & sdist (`864,972 B`) contain `py.typed`, `hardware/catalog.json`, `LICENSE`, `NOTICE`; core `Requires-Dist` strictly `3` packages (`pydantic`, `pymodbus`, `pyyaml`); `0` caches/leaks. |

---

## 2. OIDC Publication & Verified Artifact Checksums

- **PyPI OIDC Trusted Publishing Run:** [`#48710185997`](https://github.com/WIKKIwk/VirtRig/actions/runs/48710185997) (`workflow_dispatch`, `publish_to_pypi=true`, **`2 / 2` `success`**)
- **Tag Push Verification Run:** [`#48710187042`](https://github.com/WIKKIwk/VirtRig/actions/runs/48710187042) (`verify-and-build`: `success`; `publish-pypi`: `skipped` by guardrail)
- **GitHub Pre-Release (`prerelease=true`, `make_latest=false`):** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.1> (GitHub `Latest` release confirmed still **`v0.6.0`**)

| Artifact | Size | Verified SHA-256 (`OIDC == PyPI == GitHub Release == SHA256SUMS.txt`) |
| :--- | :---: | :--- |
| `virtrig-0.7.0rc1-py3-none-any.whl` | `180,454 B` | `f1714578c5b6da21f9b7996dc10a49459155f7372c151c6eacad95bdeee73a30` |
| `virtrig-0.7.0rc1.tar.gz` | `864,972 B` | `d1b291b1db8974044987aff6f16f4e969cc1f146844476a11150eac48ff32872` |

---

## 3. Independent Post-Publication Acceptance (Fresh Isolated Environments from Live PyPI)

Executed in completely clean, isolated temporary virtual environments installing solely from live PyPI (`files.pythonhosted.org`, zero local source imports):

| # | Acceptance Check | Result | Measured Output |
| :---: | :--- | :---: | :--- |
| 1 | Default `pip install virtrig` (without `--pre`) resolves to stable `0.6.0` | **PASS** | `virtrig 0.6.0` |
| 2 | Live upgrade `virtrig==0.6.0` -> `virtrig==0.7.0rc1` | **PASS** | `virtrig 0.7.0rc1` |
| 3 | Core-only `virtrig==0.7.0rc1` from PyPI `site-packages` | **PASS** | `3` direct deps (`pydantic<3,>=2.7`, `pymodbus<4,>=3.7`, `pyyaml<7,>=6.0`) |
| 4 | `virtrig[printing]==0.7.0rc1` live ZPL & ESC/POS TCP + `zxing-cpp` barcode decode + `MEDIA_OUT` recovery | **PASS** | ZPL `(400, 559)` Code 128 `PYPI-070RC1` decoded; `MEDIA_OUT` rejected -> `READY` recovered; ESC/POS `(639, 106)` `cut_performed=True` |
| 5 | `virtrig[printing-ipp]==0.7.0rc1` live 2-page IPP PDF (`VirtualIppPrinter` + `ipptool` + `PrintAssertions`) | **PASS** | `pages=2`, `p1=(1241, 1754)` portrait, `p2=(1754, 1241)` landscape, text verified |
| 6 | Byte-identical SHA-256 (`PyPI == GitHub Release == SHA256SUMS.txt`) | **PASS** | Exact match for both `.whl` and `.tar.gz` |
| 7 | Live public Documentation Portal HTTPS verification | **PASS** | HTTP `200` on `installation/`, `virtual-printing-lab/`, and `release-notes/` containing verified `0.7.0rc1` commands |
