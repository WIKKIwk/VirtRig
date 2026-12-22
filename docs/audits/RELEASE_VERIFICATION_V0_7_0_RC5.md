# VirtRig `v0.7.0-rc.5` Release Candidate Qualification Report

- **Date:** 2026-12-22
- **Candidate Version:** `0.7.0rc5` (Git tag `v0.7.0-rc.5` **NOT** created; **NOT** published)
- **Baseline Published Releases Preserved:** Stable `v0.6.0` (`Latest`), Pre-Release `v0.7.0-rc.4` (`9d17237`)
- **Decision for `v0.7.0-rc.5`:** **HOLD** — All functional, performance, 1-hour soak, packaging, and interoperability gates **PASSED**, but a freshly published upstream OSV advisory (**`GHSA-rr9w-vmjp-9cg9` / `CVE-2026-137940`** on optional `pillow==13.0.0`, published `2026-12-22T00:26:04Z`) fails VirtRig's strict zero-advisory security gate (`scripts/audit_security.py`).
- **Decision for Stable `v0.7.0`:** **HOLD** — Same upstream Pillow advisory + requires RC5 publication/soak and explicit maintainer approval.

---

## 1. Candidate Distribution Artifacts & SHA-256 Checksums

Built cleanly via `uv build` (local qualification artifacts; NOT uploaded to PyPI or GitHub Releases):

| Artifact | Size | SHA-256 |
| :--- | ---: | :--- |
| `virtrig-0.7.0rc5-py3-none-any.whl` | `233,729 B` | `14361884c392ce7ef3a7cde69596eb2b7eedbd6cb201399323706c11447c0f7b` |
| `virtrig-0.7.0rc5.tar.gz` | `1,283,483 B` | `f9783740a0884beacf59b9aee4de37c96c3da0f295c0918a7d53b97e83d03e81` |

---

## 2. Clean Isolated Installation & Upgrade Matrix (`6/6 PASS`)

| Scenario | Environment | Result | Evidence |
| :--- | :--- | :---: | :--- |
| Clean Core-Only (`virtrig==0.7.0rc5`) | Fresh `--no-cache` Python 3.12 venv | **PASS** | Exactly `3` direct core deps (`pydantic`, `PyYAML`, `pymodbus`; `8` total pkgs); `virtrig --version` -> `0.7.0rc5`; `validate modbus_energy_meter.yaml` & `init modbus_rtu` + `validate` PASS |
| Clean `virtrig[printing]` | Fresh `--no-cache` Python 3.12 venv | **PASS** | `12` pkgs; `~DG` `:Z64:` + `^XG` `2×2` + Code 128 `RC5-PRINT-OK` independently decoded via `zxing-cpp` |
| Clean `virtrig[printing-ipp]` | Fresh `--no-cache` Python 3.12 venv | **PASS** | `10` pkgs; `render_document_bytes` PDFium A4 `1241×1754` `COMPLETE` |
| Clean `virtrig[printing,printing-ipp]` | Fresh `--no-cache` Python 3.12 venv | **PASS** | `13` pkgs; combined ZPL + PDFium `COMPLETE` |
| Live Upgrade `0.6.0 -> 0.7.0rc5` | PyPI `virtrig==0.6.0` upgraded to local RC5 wheel | **PASS** | Clean replacement -> `virtrig 0.7.0rc5` |
| Live Upgrade `0.7.0rc4 -> 0.7.0rc5` | PyPI `virtrig==0.7.0rc4` upgraded to local RC5 wheel | **PASS** | Clean replacement -> `virtrig 0.7.0rc5` |

---

## 3. Automated Test, Interoperability, Reliability & Audit Matrix

| Gate | Command / Scope | Result | Details |
| :--- | :--- | :---: | :--- |
| **Full `pytest`** | `uv run --no-sync pytest -q` (macOS `arm64`, Python 3.12) | **PASS** | **`479 passed, 5 skipped`** (`29.59s`), including Phase 3 audit fixes (`7bfde5a`) |
| **Ruff Lint & Format** | `ruff check .` & `ruff format --check .` | **PASS** | `0` issues across `371` files |
| **Strict Mypy** | `mypy src tests` & `mypy src tests examples scripts` | **PASS** | `0` issues across `101` and `144` source files |
| **5/5 Unmodified Industrial Apps** | `scripts/app_compat/run.py all --virtrig-wheel .../virtrig-0.7.0rc5-py3-none-any.whl` | **PASS** | Node-RED `5.0.10` (`7.69s`), Home Assistant Core `2026.12.1` (`28.98s`), FUXA `v1.3.6-3098` (`21.30s`), Telegraf `v1.41.0` (`6/6`, `4.83s`), Prometheus Modbus Exporter `v0.5.0` (`3/3`, `2.39s`) |
| **3/3 Live Independent Printing Clients** | `scripts/app_compat/printing_clients/run_interop.py` | **PASS** | `simple-zpl2==0.3.0`, `python-escpos==3.1`, Rust `tspl2==0.3.0` + Inspector + cleanup |
| **RC4 vs. RC5 A/B Benchmark** | `scripts/mixed_protocol_soak.py --mode compare --duration 20` | **PASS** | `432.15 -> 464.65 ops/s` (`+7.5%`), peak RSS `79.61 -> 73.09 MB`, `0` errors, `FD/task delta = 0` |
| **1-Hour Mixed-Protocol Soak** | `scripts/mixed_protocol_soak.py --mode soak --duration 3600` | **PASS** | `3,600.639 s`, **`1,508,509` ops**, `0` errors, `23/23` fault/recovery & isolation cycles, peak RSS `66.69 MB`, `FD/task delta = 0` |
| **License Audit** | `scripts/audit_licenses.py` | **PASS** | `39` checked, `2` notices, `0` failures |
| **Docs Portal Strict Build** | `generate_hardware_hub.py --check`, `zensical build --clean --strict`, `verify_docs_site.py` | **PASS** | `76` HTML pages, `4579` internal links, `0` broken, `0` leaks |
| **Docker Smoke Test** | Local Docker daemon unavailable (`DOCKER_AVAILABLE=no`); verified via Ubuntu CI `docker-smoke-test` | **CI-VERIFIED** | Executed on Ubuntu GitHub Actions runner |
| **OSV Security Audit** | `scripts/audit_security.py` | **BLOCKED (External Upstream)** | `0` secret/path leaks; `0` CVEs across 38/39 Python packages & 8/8 Actions; **`1` active advisory on `pillow==13.0.0`: `GHSA-rr9w-vmjp-9cg9` (`CVE-2026-137940`)** |

---

## 4. Upstream Advisory Analysis: `GHSA-rr9w-vmjp-9cg9` (`CVE-2026-137940`)

- **Published:** `2026-12-22T00:26:04Z` (`MODERATE`, `CWE-190`, CVSS 4.0 `AV:L/AC:H/AT:P/PR:N/UI:P/VA:H`)
- **Affected Package:** `pillow <= 13.0.0` (only in optional `virtrig[printing]` and `virtrig[printing-ipp]`; **core `virtrig` does not depend on Pillow**).
- **Technical Root Cause:** Integer overflow (`INT32_MIN / -1` and `INT32_MIN % -1`) in `PIL.ImageMath` C macros (`DIV_I`/`MOD_I`) on crafted signed 32-bit mode-`I` TIFF images causing `SIGFPE`.
- **Reachability in VirtRig:** **Not reachable** — `PIL.ImageMath` is never imported or invoked anywhere in `src/`, `tests/`, or `scripts/`.
- **Upstream Fix Status:** Fixed in [`python-pillow/Pillow#10641`](https://github.com/python-pillow/Pillow/pull/10641) (`f1d7ae17507a9131ee5f7599dd045a6ef4d40e08`), awaiting upstream PyPI release (`> 13.0.0`).
- **Action Taken:** `scripts/audit_security.py` was **NOT** weakened or bypassed. Releasing `v0.7.0-rc.5` is placed on **HOLD** until either:
  1. Upstream Pillow publishes a patched PyPI release (`> 13.0.0`), `uv.lock` is updated, and `scripts/audit_security.py` returns `0` advisories (`16/16` CI), **or**
  2. The maintainer explicitly authorizes a temporary, documented, time-bounded waiver for non-reachable `GHSA-rr9w-vmjp-9cg9` prior to Pillow's next release.
