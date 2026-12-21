# Independent Printing Interoperability & Visual Regression Report

- **Date:** 2026-12-21
- **Scope:** ZPL II (`zpl_printer`), Epson ESC/POS (`escpos_printer`), and TSC TSPL/TSPL2 (`tspl_printer`)
- **Runner:** `scripts/app_compat/printing_clients/run_interop.py`
- **In-Repo Regression Suite:** `tests/test_printing_interoperability.py` + `tests/fixtures/printing_interop/`

> **Important Scope Boundary (Simulated vs. Physical Printers):** Every test below validates **VirtRig's local virtual printer adapters, TCP stream framing, protocol parsers, offline Pillow/PDF/SVG rendering, resource limits, and independent `zxing-cpp` barcode decodability**. Simulated rendering does **not** claim bit-identical pixel output, printhead thermal dynamics, or full manufacturer firmware equivalence with physical Zebra, Epson, or TSC hardware.

---

## 1. Selected Independent Open-Source Printing Clients

All third-party printing client libraries remain strictly isolated inside temporary runner environments (`scripts/app_compat/printing_clients/`); **zero** runtime or optional `[printing]` dependencies were added to `pyproject.toml` or `uv.lock`.

| Protocol | Selected Client | Pinned Version | Ecosystem | License | OSV Advisories | Rejected Alternatives & Reason |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **ZPL II** | `simple-zpl2` | `0.3.0` | PyPI (Python) | **MIT** | `0` | `zpl==0.1.13` (**AGPLv3** — incompatible with Apache-2.0); `crates.io/zpl==0.3.2` (**OSL-3.0**) |
| **Epson ESC/POS** | `python-escpos` | `3.1` | PyPI (Python) | **MIT** | `0` | `brother-ql==0.9.4` (**GPL** — incompatible) |
| **TSC TSPL/TSPL2** | `tspl2` (`aectaan/tspl2`) | `0.3.0` | crates.io (Rust) | **MIT** | `0` | No maintained permissive Python TSPL2 library on PyPI (`pytspl` is unrelated topological signal processing) |

---

## 2. Live End-to-End Interoperability Results (Real Loopback TCP)

Executed via `uv run --extra printing python scripts/app_compat/printing_clients/run_interop.py` over real `127.0.0.1` TCP sockets:

| Client & Protocol | Transport | Output Media & Formats | Independent `zxing-cpp` Decoded Payloads | Completeness & Diagnostics | Result |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **`simple-zpl2==0.3.0`** (`NetworkPrinter` -> `zpl_printer`) | Loopback TCP | `50×70 mm @ 8 dpmm` (`400×560 px`), PNG + PDF + SVG | `Code128`: `SZPL2-LIVE-OK`; `QRCode`: `https://virtrig.invalid/live/zpl` | `complete`, `0` diagnostics | **PASS** |
| **`python-escpos==3.1`** (`Network` -> `escpos_printer`) | Loopback TCP | `80 mm` roll @ `203 DPI` (`639×629 px`), PNG + PDF + `GS v 0` bitmap | `Code128`: `ESC-LIVE-OK`; `QRCode`: `https://virtrig.invalid/live/escpos` | `complete`, `0` diagnostics | **PASS** |
| **Rust `tspl2==0.3.0`** (`gap_offset=0 mm`, `TcpStream` -> `tspl_printer`) | Loopback TCP | `50×70 mm @ 203 DPI` (`400×559 px`), PNG + PDF + SVG | `Code128`: `RUST-TSPL2-OK`; `QRCode`: `https://virtrig.invalid/rust-tspl2` | `complete`, `0` diagnostics + Inspector verified | **PASS** |
| **Rust `tspl2==0.3.0`** (`gap_offset: None`, `TcpStream` -> `tspl_printer`) | Loopback TCP | `50×70 mm @ 203 DPI` (`400×559 px`), PNG + PDF + SVG | `Code128`: `RUST-TSPL2-OK`; `QRCode`: `https://virtrig.invalid/rust-tspl2` | `partial`, explicit `UNSUPPORTED_COMMAND` on single-operand `GAP 3 mm` | **PASS** |

### Real-World Interoperability Finding (`tspl2==0.3.0`)
- When `Tape.gap_offset` is `None`, unmodified Rust `tspl2==0.3.0` emits single-operand `GAP 3 mm` instead of the two-operand `GAP m,n` syntax documented in TSC's official TSPL/TSPL2 programming manual.
- VirtRig's `tspl_parser.py` honestly surfaces an explicit `UNSUPPORTED_COMMAND` warning (`RenderCompleteness.PARTIAL`) while still rendering the complete label and preserving decodable Code 128 and QR payloads. Passing `gap_offset: Some(Size::Metric(0.0))` emits `GAP 3 mm,0 mm` and yields `RenderCompleteness.COMPLETE` with zero warnings.
- Additionally, `tspl2==0.3.0` inserts leading spaces before quoted `TEXT` and `BARCODE` payloads (e.g., `TEXT 31,39,"4",0,1,1, "RUST TSPL2"`), which VirtRig's parser handles cleanly.

---

## 3. Reproducible Regression & Visual Verification (`tests/test_printing_interoperability.py`)

All 8 automated tests pass offline without network access whenever `virtrig[printing]` is installed (`8 passed in 0.56s`):

1. **Single-Shot vs. 7-Byte Fragmented TCP Parity:** Bit-exact PNG identity (`mean_abs_error == 0.0`, `diff_pixel_ratio == 0.0`), PDF `/MediaBox` geometry parity (`< 0.25 mm`), SVG validity (ZPL/TSPL), and `zxing-cpp` barcode/QR decoding across all three captured client fixtures.
2. **Cross-OS Font-Free Golden Visual Regression:** Deterministic vector + binary-bitmap + HRI-free Code 128 + QR golden PNG baselines (`golden_fontfree_zpl_50x70.png`, `golden_fontfree_tspl_50x70.png`) verified at `max_mae=0.0, max_diff_ratio=0.0` over 11-byte fragmented TCP (avoiding cross-platform FreeType anti-aliasing drift).
3. **Orientation & DPI Matrix:** Landscape `50×70 mm` at `203 DPI` (`559×400 px`) and `300 DPI` (`827×591 px`) across both ZPL II and TSPL/TSPL2.
4. **Malformed & Unsupported Commands:** Explicit `PARTIAL`/`FAILED` diagnostics verified on single-operand TSPL `GAP`, unknown ZPL `^ZZ`, deferred ESC/POS `ESC *` mode `1`, and malformed non-ZPL input.
5. **Concurrency, Limits, Abrupt Disconnects & Cleanup:** Simultaneous multi-client TCP burst across all three adapters, mid-job abrupt disconnects, `2048 B` `max_job_bytes` enforcement (`BUFFER_FULL` + operator recovery on ZPL/ESC-POS; immediate buffer reset on TSPL), `max_stored_jobs=6` FIFO eviction, and clean store teardown (`get_printer_store(...) is None`).
