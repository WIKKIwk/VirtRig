# VirtRig Stable `v0.7.0` Release Readiness Assessment

- **Date:** 2026-12-21
- **Current Stable Release:** `v0.6.0` (`pip install virtrig`)
- **Current Published Pre-Release:** `v0.7.0-rc.4` (`9d17237f6357707b754c7e2ee74bd65879c02c50`, PyPI `virtrig==0.7.0rc4`)
- **Post-RC4 Development (`main`):** Adds bounded Zebra ZPL II `^GFA` RLE decompression (`d214ed6`)
- **Decision for Stable `v0.7.0`:** **CONDITIONAL GO -> HOLD pending (1) brief `v0.7.0-rc.4` public soak / community feedback window, (2) optional PR `#25` Draft resolution, and (3) explicit maintainer release authorization**

> Stable `v0.7.0` is **NOT** tagged or published by this audit.

---

## 1. Backward Compatibility Audit (`v0.6.0` -> `v0.7.0`)

| Area | Verification Evidence | Breaking Changes? |
| :--- | :--- | :---: |
| **Core Runtime Dependencies** | Still exactly **3 direct runtime deps** (`pydantic`, `PyYAML`, `pymodbus` — `8` total installed packages in a clean core-only venv). Zero imaging/barcode packages pulled by `pip install virtrig`. | **None** |
| **Core Protocols & Transports** | `generic_tcp`, `modbus_tcp`, `modbus_rtu`, `mt_sics`, `replay`, `tcp`, `pty`, `serial`, Linux `socketcan` — all existing tests and YAML profiles pass unmodified (`465 passed, 5 skipped`). | **None** |
| **CLI & Python SDK** | `virtrig init|validate|run|scenario|plugins|import-trace|hardware` and `SimulationEngine`/`SimulationHarness`/`SyncSimulationHarness`/`pytest11` fixtures preserve `v0.6.0` flags and exit codes; new `printing` subcommands and `candump` format are purely additive. | **None** |
| **Live Upgrade Path (`0.6.0 -> 0.7.0rc4`)** | Verified live `--no-cache` upgrade from PyPI `0.6.0` -> `0.7.0rc4` (`PASS`). | **None** |
| **5 Unmodified Third-Party Apps** | **Node-RED `5.0.10`**, **Home Assistant Core `2026.12.1`**, **FUXA `v1.3.6-3098`**, **InfluxData Telegraf `v1.41.0`**, and **Prometheus Modbus Exporter `v0.5.0`** all pass (`12/12` tests) against the published `0.7.0rc4` wheel. | **None** |

---

## 2. Dependency, License & Security Risk Audit

- **Locked Dependency Inventory (`uv.lock`):** `39` locked Python packages (core, dev, build, docs, `[printing]`, `[printing-ipp]`) + `8` SHA-pinned GitHub Actions workflows -> **`0` OSV advisories**.
- **License Audit (`scripts/audit_licenses.py`):** `39` checked, `0` failures, `2` standard notices (`pathspec` MPL-2.0 dev/build tooling only; `pypdfium2` BSD-3-Clause/Apache-2.0 + bundled PDFium notices retained).
- **Third-Party Test Clients Isolation:** `simple-zpl2==0.3.0`, `python-escpos==3.1`, and Rust `tspl2==0.3.0` (all MIT, `0` OSV advisories) live strictly in isolated runner environments (`scripts/app_compat/printing_clients/`) and are **not** packaged in `virtrig`.
- **Blocked External Contribution Kept Out (`PR #34`):** `BinaryKits.Zpl` external harness remains **Draft / HOLD** due to vulnerable and Split-Licensed `SixLabors.ImageSharp 3.x`.
- **Explicit Security Boundaries (Documented Honestly):**
  1. PDFium worker subprocess provides crash/resource isolation, **not** an OS kernel sandbox (seccomp/AppArmor/Seatbelt).
  2. `PrintJobInspectorServer` is read-only, loopback-only (`127.0.0.1`), zero-JS, strict CSP (`default-src 'none'`).
  3. ZPL `^GFA` RLE decompression (`d214ed6`) enforces strict output-nibble caps (`min(total_bytes, max_job_bytes, max_pixels // 8)`) against decompression bombs (`GF_DECOMPRESSION_LIMIT`).
  4. DNS-SD/mDNS discovery remains disabled by default (`-r off`) and requires dual opt-in.

---

## 3. Known Limitations & Remaining Unsupported Scope

- **Native Windows IPP Server:** Unsupported (`ippeveprinter` is POSIX-native; Windows users have offline thermal ZPL/ESC-POS/TSPL + PDF rendering, or Linux/WSL2-hosted IPP).
- **Simulated vs. Physical Printers:** No claim of physical Zebra/Epson/TSC firmware equivalence or official AirPrint/Mopria/IPP Everywhere certification.
- **Unimplemented Printing Formats:** ZPL `^GFA` `:Z64:`/`:B64:` compressed blobs, TSPL `CIRCLE`/`ELLIPSE`/`DIAGONAL`/`DMATRIX`/`DOWNLOAD`, EPL2, CPCL, HP PCL 5/6, and PostScript execution (all report explicit `UNSUPPORTED_COMMAND` or safe rejection, never silent drops).

---

## 4. Final Stable `v0.7.0` Acceptance Checklist

| # | Gate | Current Status | Notes |
| :-: | :--- | :---: | :--- |
| 1 | Cross-platform CI (`16/16`: Linux/macOS/Windows × 3.11–3.13, Printing Extras, Ruff, strict Mypy, Docker, Audits) | **PASS** | Verified on `9d17237` (`#50749538776`) and re-verified on post-RC4 `main` |
| 2 | Docs Portal strict build & deployment (`2/2`, `0` broken links, `0` leaks) | **PASS** | `76` HTML pages, `4579` internal links |
| 3 | Full `pytest` suite including ZPL/ESC-POS/TSPL, IPP, `^GFA` RLE, CLI, lifecycle, CAN `candump`, `modbus_rtu` init | **PASS** | `465 passed, 5 skipped` |
| 4 | Zero OSV advisories across all 39 locked Python deps + 8 SHA-pinned Actions | **PASS** | Verified via `scripts/audit_security.py` |
| 5 | `5/5` unmodified third-party applications + `3/3` live independent printing clients | **PASS** | Verified against published `0.7.0rc4` |
| 6 | Clean wheel/sdist installs & `0.6.0 -> 0.7.0rc4` live PyPI upgrade | **PASS** | `6/6` live `--no-cache` checks passed |
| 7 | Public `v0.7.0-rc.4` feedback / soak window (check for regressions or packaging issues) | **OPEN (Non-technical Hold)** | Just published `2026-12-21`; allow feedback window before locking `v0.7.0` |
| 8 | Optional community inclusion check (`PR #25` `@yousseffaouzi` Draft) | **OPEN (Optional)** | Technically qualified (`447` passed); merge if author clears Draft before `v0.7.0`, else ship in `v0.7.1` |
| 9 | Explicit maintainer authorization to bump `0.7.0`, tag `v0.7.0`, and publish stable `Latest` | **AWAITING APPROVAL** | Required before flipping PyPI & GitHub `Latest` from `v0.6.0` to `v0.7.0` |

---

## 5. Recommendation

- **Technical Readiness:** **GO** — zero known code, security, license, or backward-compatibility blockers remain.
- **Publication Action Now:** **HOLD** until maintainer approves cutting stable `v0.7.0` (after a brief `v0.7.0-rc.4` public feedback period and decision on whether to include PR `#25` and post-RC4 `^GFA` RLE `d214ed6` in `v0.7.0`).
