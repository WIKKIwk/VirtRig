# VirtRig Stable `v0.7.0` Release Readiness Assessment

- **Date:** 2026-12-22
- **Current Stable Release:** `v0.6.0` (`pip install virtrig`)
- **Current Published Pre-Release:** `v0.7.0-rc.4` (`9d17237f6357707b754c7e2ee74bd65879c02c50`, PyPI `virtrig==0.7.0rc4`)
- **Prepared Next Candidate (`main` — NOT published):** `0.7.0rc5` (`7bfde5a` + Milestone 35 qualification & 1-hour mixed-protocol soak)
- **Decision for `v0.7.0-rc.5`:** **HOLD** — blocked solely by external upstream OSV advisory [`GHSA-rr9w-vmjp-9cg9`](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) (`CVE-2026-137940`, published `2026-12-22T00:26:04Z`) on optional `pillow==13.0.0` (unused `PIL.ImageMath`; core unaffected; awaiting PyPI release `> 13.0.0` or explicit maintainer waiver).
- **Decision for Stable `v0.7.0`:** **HOLD** — same upstream Pillow advisory + RC5 soak + explicit maintainer release authorization.

> Stable `v0.7.0` is **NOT** tagged or published by this audit.

---

## 1. Backward Compatibility Audit (`v0.6.0` -> `v0.7.0`)

| Area | Verification Evidence | Breaking Changes? |
| :--- | :--- | :---: |
| **Core Runtime Dependencies** | Still exactly **3 direct runtime deps** (`pydantic`, `PyYAML`, `pymodbus` — `8` total installed packages in a clean core-only venv). Zero imaging/barcode packages pulled by `pip install virtrig`. | **None** |
| **Core Protocols & Transports** | `generic_tcp`, `modbus_tcp`, `modbus_rtu`, `mt_sics`, `replay`, `tcp`, `pty`, `serial`, Linux `socketcan` — all existing tests and YAML profiles (including new `modbus_energy_meter.yaml`) pass unmodified (`477 passed, 5 skipped`). | **None** |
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
  3. ZPL `^GFA` RLE (`d214ed6`), `:Z64:`/`:B64:` (CRC-16-CCITT + bounded streaming `zlib.decompressobj().decompress(..., max_length=...)`), and RAM-only FIFO `ZplGraphicStore` (`~DG`/`^XG`, `a631f09`) enforce strict memory, key-name, and pixel-magnification caps while keeping `^DF`/`^XF`/`^ID`/`^IL`/`^IS` blocked.
  4. DNS-SD/mDNS discovery remains disabled by default (`-r off`) and requires dual opt-in.

---

## 3. Known Limitations & Remaining Unsupported Scope

- **Native Windows IPP Server:** Unsupported (`ippeveprinter` is POSIX-native; Windows users have offline thermal ZPL/ESC-POS/TSPL + PDF rendering, or Linux/WSL2-hosted IPP).
- **Simulated vs. Physical Printers:** No claim of physical Zebra/Epson/TSC firmware equivalence or official AirPrint/Mopria/IPP Everywhere certification.
- **Unimplemented Printing Formats:** TSPL `CIRCLE`/`ELLIPSE`/`DIAGONAL`/`DMATRIX`/`DOWNLOAD`, EPL2, CPCL, HP PCL 5/6, and PostScript execution (all report explicit `UNSUPPORTED_COMMAND` or safe rejection, never silent drops).

---

## 4. Final Stable `v0.7.0` Acceptance Checklist

| # | Gate | Current Status | Notes |
| :-: | :--- | :---: | :--- |
| 1 | Cross-platform CI (`16/16`: Linux/macOS/Windows × 3.11–3.13, Printing Extras, Ruff, strict Mypy, Docker, Audits) | **PASS** | Verified on `9d17237` (`#50749538776`) and re-verified on post-RC4 `main` |
| 2 | Docs Portal strict build & deployment (`2/2`, `0` broken links, `0` leaks) | **PASS** | `76` HTML pages, `4579` internal links |
| 3 | Full `pytest` suite including ZPL/ESC-POS/TSPL, `:Z64:`/`:B64:`, `~DG`/`^XG`, status queries, IPP, `^GFA` RLE, CLI, lifecycle, CAN `candump`, `modbus_rtu` init, `modbus_energy_meter` | **PASS** | `479 passed, 5 skipped` + 1-hour soak (`1,508,509` ops, `0` errors) |
| 4 | Zero OSV advisories across all 39 locked Python deps + 8 SHA-pinned Actions | **BLOCKED (External Upstream)** | `0` CVEs in core & 38/39 packages; optional `pillow==13.0.0` hit new `GHSA-rr9w-vmjp-9cg9` (`2026-12-22`, `PIL.ImageMath` unused; awaiting PyPI `> 13.0.0`) |
| 5 | `5/5` unmodified third-party applications + `3/3` live independent printing clients | **PASS** | Re-verified against `0.7.0rc5` wheel (`12/12` app tests + `3/3` printing clients) |
| 6 | Clean wheel/sdist installs & `0.6.0` / `0.7.0rc4` -> `0.7.0rc5` upgrades | **PASS** | `6/6` clean `--no-cache` checks passed |
| 7 | Public `v0.7.0-rc.5` soak window once Pillow OSV gate clears | **HOLD** | Awaiting upstream PyPI Pillow release `> 13.0.0` (or explicit maintainer waiver) |
| 8 | Community inclusion check (`PR #25` `@yousseffaouzi`) | **DONE (Merged)** | Merged in `b3b01db` (closing `#4`, CI `#50792437821` `16/16`); `PR #34` stays Draft/HOLD |
| 9 | Explicit maintainer authorization to tag & publish `v0.7.0-rc.5` / stable `v0.7.0` | **AWAITING APPROVAL** | Required before tagging or flipping PyPI & GitHub `Latest` |

---

## 5. Recommendation

- **`v0.7.0-rc.5`:** **HOLD** — All functional, interoperability, packaging, and 1-hour soak (`1.51M` ops, `0` errors) gates pass, but `scripts/audit_security.py` rightly blocks on newly disclosed `GHSA-rr9w-vmjp-9cg9` (`pillow==13.0.0`, fix merged upstream in `Pillow#10641`, awaiting PyPI release).
- **Stable `v0.7.0`:** **HOLD** — Do not publish until `GHSA-rr9w-vmjp-9cg9` is resolved in `uv.lock`, `v0.7.0-rc.5` completes public soak, and the maintainer grants explicit release approval.
