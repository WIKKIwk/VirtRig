# VirtRig `v0.7.0-rc.4` Release Verification & Qualification Report

- **Date:** 2026-12-21
- **Candidate Package Version:** `0.7.0rc4` (planned tag `v0.7.0-rc.4` — **NOT tagged or published; awaiting maintainer approval**)
- **Preserved Published Releases:** Stable `v0.6.0` (`Latest`, `pip install virtrig`); Pre-release `v0.7.0-rc.3` (`996af11`)
- **Direct Core Runtime Dependencies:** `3` unchanged (`pydantic`, `PyYAML`, `pymodbus` — `8` total installed packages in a clean core-only environment)

---

## 1. Release Scope (New Since `v0.7.0-rc.3`)

1. **TSC TSPL / TSPL2 Virtual Label Printer (`tspl_printer`, [PR #35](https://github.com/WIKKIwk/VirtRig/pull/35), `d38947e`, closes [#28](https://github.com/WIKKIwk/VirtRig/issues/28) — contributed by [@flaviomartil](https://github.com/flaviomartil)):** Off-loop TSPL/TSPL2 parser & renderer (`PillowTsplBackend`, `TsplPrinterAdapter`, `tspl_parser.py`) supporting `SIZE`, `GAP`, `BLINE`, `DIRECTION`, `REFERENCE`, `CLS`, `TEXT`, `BAR`, `BOX`, binary `BITMAP` (`0`=black/`1`=white MSB-first, `OVERWRITE`/`OR`/`XOR`), `BARCODE`, `QRCODE` (auto + manual), `PRINT m,n`, and `END`.
2. **Unified Printing CLI (`8f2bf84`, `5a42adf`, `a47c2b7`):** `virtrig printing thermal` and `virtrig printing render` supporting `--protocol zpl|escpos|tspl`, media presets & custom mm dimensions, `203`/`300`/`600` DPI and native `dpmm`, PNG/PDF/SVG export, independent `zxing-cpp` barcode decoding (`--decode-barcodes`), `--max-job-bytes`, optional read-only loopback `--inspector` (`.tspl` raw download), reproducible samples (`examples/printing/cli_samples/`), and graceful core-only errors.
3. **Independent Printing Interoperability & Golden Visual Regression (`64a6c2e`, `docs/audits/PRINTING_INTEROPERABILITY_REPORT.md`):** Live loopback TCP interoperability verified against unmodified MIT-licensed `simple-zpl2==0.3.0`, `python-escpos==3.1`, and Rust `tspl2==0.3.0` (`0` OSV advisories, isolated outside VirtRig runtime dependencies), plus deterministic font-free golden PNG regression (`max_mae=0.0`), fragmented-stream parity, malformed/unsupported diagnostics, concurrency/limits, and lifecycle cleanup (`tests/test_printing_interoperability.py`).

---

## 2. Automated Verification Matrix

| Gate | Command / Environment | Result |
| :--- | :--- | :---: |
| **Full `pytest` (macOS `arm64`, Python 3.12)** | `uv run --no-sync pytest -q` | **`454 passed, 5 skipped`** (`34.26s`) |
| **Unified Printing CLI Suite** | `tests/test_printing_cli.py` | **`23/23 passed`** (`2.02s`) |
| **Printing Interop & Golden Regression** | `tests/test_printing_interoperability.py` | **`8/8 passed`** (`0.47s`) |
| **Live Independent Printing Clients** | `scripts/app_compat/printing_clients/run_interop.py` (`simple-zpl2==0.3.0`, `python-escpos==3.1`, Rust `tspl2==0.3.0`) | **`3/3 PASS`** + Inspector + cleanup |
| **Ruff Lint & Format** | `ruff check . && ruff format --check .` | **PASS** (`364` files, `0` issues) |
| **Strict Mypy (CI & Extended)** | `mypy src tests` (`97` files) & `mypy src tests examples scripts` (`139` files) | **PASS** (`0` issues) |
| **License Audit** | `scripts/audit_licenses.py` | **PASS** (`39` checked, `2` notices, `0` failures) |
| **Security & OSV Audit** | `scripts/audit_security.py` | **PASS** (`0` leaks, `0` OSV advisories across 39 packages & 8 workflow actions) |
| **Strict Docs Build & Link Verification** | `generate_hardware_hub.py --check`, `zensical build --clean --strict`, `verify_docs_site.py` | **PASS** (`76` HTML pages, `4579` internal links, `0` broken, `0` leaks) |
| **3-Protocol Concurrent TCP Stress** | `120 ZPL + 120 TSPL + 120 ESC/POS = 360` real TCP jobs + FIFO `100` eviction | **PASS** (`1.47s`, `244.1 jobs/s`, `FD delta=0`) |

---

## 3. Clean Wheel, Sdist & Upgrade Verification (`0.7.0rc4`)

Verified in six fresh isolated Python `3.12` virtual environments against the local `0.7.0rc4` artifacts:

1. **Core-only wheel (`virtrig-0.7.0rc4-py3-none-any.whl`):** Installed `8` total packages (`0` imaging/barcode deps), `virtrig --version` -> `virtrig 0.7.0rc4`, `virtrig validate` passed, `virtrig printing render --protocol tspl` exited `1` cleanly with install hint and no traceback — **PASS**.
2. **Core-only sdist (`virtrig-0.7.0rc4.tar.gz`):** Built and installed cleanly, `virtrig hardware doctor --json` passed — **PASS**.
3. **Optional `virtrig[printing]==0.7.0rc4`:** Rendered ZPL II, TSPL/TSPL2, and ESC/POS CLI samples with independent `zxing-cpp` barcode decoding (`ZPL-5070-OK`, `TSPL-5070-OK`, `POS-80MM-OK`) — **PASS**.
4. **Combined `virtrig[printing,printing-ipp]==0.7.0rc4`:** Rendered synthetic A4 PDF via `pypdfium2` `render_document_bytes` (`complete`, `1` page) — **PASS**.
5. **Live upgrade `PyPI 0.6.0 -> 0.7.0rc4`:** Clean upgrade verified — **PASS**.
6. **Live upgrade `PyPI 0.7.0rc3 -> 0.7.0rc4`:** Clean upgrade verified — **PASS**.

---

## 4. Third-Party Application Compatibility (`5/5 PASS` on `0.7.0rc4` Wheel)

Executed via `python3 scripts/app_compat/run.py all --virtrig-wheel .../virtrig-0.7.0rc4-py3-none-any.whl`:

| Application | Exact Version Pins | Mode | Tests | Duration | Result |
| :--- | :--- | :--- | :---: | :---: | :---: |
| **Node-RED** | `5.0.10`, `modbus@5.62.1`, `serialport@2.1.1` | Full server (Modbus TCP + MT-SICS PTY) | `1/1` | `8.05s` | **PASS** |
| **Home Assistant Core** | `2026.12.1`, `modbus-connection[tmodbus]==4.12.8` | Headless Core bootstrap (Modbus TCP) | `1/1` | `32.67s` | **PASS** |
| **FUXA Web SCADA** | `v1.3.6-3098`, `modbus-serial@8.0.19` | Full server (Modbus TCP + RTU PTY) | `1/1` | `21.71s` | **PASS** |
| **InfluxData Telegraf** | `v1.41.0` (`inputs.modbus`) | Full Go agent (Modbus TCP + RTU PTY) | `6/6` | `5.78s` | **PASS** |
| **Prometheus Modbus Exporter** | `v0.5.0` (`RichiH/modbus_exporter`) | Full Go HTTP exporter (Modbus TCP) | `3/3` | `2.44s` | **PASS** |

---

## 5. Artifact Checksums (Local Pre-Tag Candidate Build)

*(Final authoritative SHA-256 checksums will be verified against the OIDC Trusted Publishing build after maintainer tag approval.)*

- `virtrig-0.7.0rc4-py3-none-any.whl` (`226,321 B`): `550ba06a58c0a7c70dac1dc8feee91b1ea57897710f0b955d307dc57bb038722`
- `virtrig-0.7.0rc4.tar.gz` *(sdist hash refreshed on final pre-tag commit)*

---

## 6. Release Readiness Decisions

| Target | Verdict | Rationale |
| :--- | :---: | :--- |
| **`v0.7.0-rc.4` Pre-Release** | **GO (awaiting maintainer approval & remote CI `16/16`)** | All local qualification gates (`454` pytest, `6/6` installs/upgrades, `5/5` third-party apps, `3/3` live independent printing clients, `0` OSV CVEs, strict docs) passed. Pending remote cross-platform CI `16/16` (including Docker) and explicit maintainer authorization to tag and publish. |
| **Stable `v0.7.0` (`Latest`)** | **HOLD** | Preserve `v0.6.0` as stable `Latest` until `v0.7.0-rc.4` (introducing TSPL/TSPL2 and unified printing CLI) receives real-world pre-release verification and final stable sign-off. |
