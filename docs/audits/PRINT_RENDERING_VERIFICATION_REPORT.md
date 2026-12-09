# Print Rendering Verification Report

**Verification Date:** 2026-12-09  
**Subsystem:** `virtrig.printing` (optional extra `virtrig[printing]`)  
**Host:** macOS (`arm64`, Apple Silicon), Python `3.12.13`  
**Optional Dependencies Verified:** `pillow==13.0.0` (`MIT-CMU`), `python-barcode==0.16.1` (`MIT`), `segno==1.6.6` (`BSD`), `zxing-cpp==3.2.1` (`Apache-2.0`) — **`0` OSV vulnerabilities**, **`0` new core runtime dependencies**.

---

## 1. Automated Verification Summary

| Verification Area | Scope & Method | Result |
| :--- | :--- | :---: |
| **Physical Media & DPI Math** | 8 standard presets (`30x20`, `40x30`, `50x70`, `100x150`, `receipt_58mm`, `receipt_80mm`, `A4`, `A5`), custom mm, `203`/`300`/`600` DPI, metric `dpmm`, portrait/landscape, margins, `black_mark` | **PASS** (`13 / 13`) |
| **ZPL II Rendering & Barcodes** | Text, alignment (`^FB`), rotation (`N`/`R`/`I`/`B`), boxes/circles (`^GB`/`^GC`), bitmaps (`^GF`), inverted print (`^FR`), UTF-8 (`^CI28`), multi-label, `^PQ` copies, PNG/PDF/SVG, **independent `zxing-cpp` decoding of all 6 symbologies** (Code 128, Code 39, EAN-13, UPC-A, QR Code, Data Matrix) | **PASS** |
| **ESC/POS Rendering & Real-Time Status** | `58 mm` & `80 mm` continuous receipt rolls, alignment/bold/underline/scaling/invert, `GS v 0` bitmaps, `GS k` Code 128, `GS ( k` QR Code, `GS V` cuts, `DLE EOT 1..4` real-time status replies | **PASS** |
| **Diagnostics & Security Bounds** | Unsupported commands -> `PARTIAL` + `UNSUPPORTED_COMMAND`, clipping detection -> `CONTENT_CLIPPED`, blocked filesystem commands (`^DF`/`^XG`), `max_pixels` raster bomb rejection, `max_copies_per_job` clamping, `PrintJobStore` FIFO eviction, path-traversal protection | **PASS** |
| **Real Transports & Fault Recovery** | Live TCP (`127.0.0.1:<ephemeral>`) fragmented writes, POSIX PTY symlink printing + teardown, `MEDIA_OUT`, `COVER_OPEN`, `PAPER_JAM`, interrupted jobs, `connection_refused` outage & recovery, read-only loopback `PrintJobInspectorServer` | **PASS** |
| **Unmodified Open-Source Clients** | Live TCP interop with unmodified **`python-escpos==3.1`** (`Network`, `is_online()`, `paper_status()`, `barcode()`, `qr()`, `cut()`) and **`simple-zpl2==0.3.0`** (`ZPLDocument`, `Code128_Barcode`) | **PASS** |
| **Synthetic ERP & POS Demos + Golden Images** | `50 × 70 mm` ERP product label (`203` & `300` DPI, fault/recovery) + `80 mm` retail POS receipt + deterministic visual regression | **PASS** (`25 / 25` pytest) |

---

## 2. Independent External Client Verification Evidence

Executed in an isolated temporary virtual environment installing `virtrig[printing]` alongside unmodified upstream client packages:

1. **`simple-zpl2==0.3.0` (`MIT`) -> VirtRig `zpl_printer` over real loopback TCP:**
   - Generated `^XA...^XZ` label with text (`"SIMPLE-ZPL2 INTEROP"`) and Code 128 (`"SZPL-2026-01"`).
   - VirtRig rendered `400 × 559 px` PNG (`50 × 70 mm @ 203 DPI`, `RenderCompleteness.COMPLETE`), and independent `zxing-cpp` decoded `Code128: "SZPL-2026-01"`.
2. **`python-escpos==3.1` (`MIT`) -> VirtRig `escpos_printer` over real loopback TCP:**
   - Unmodified `escpos.printer.Network` checked `is_online() == True`, streamed formatted receipt lines, hardware `CODE128` (`"ESC-2026-77"`), native `QR` (`"https://wikkiwk.github.io/VirtRig/"`), and `cut()`.
   - VirtRig rendered `639 × 526 px` PNG (`80 mm @ 203 DPI`, `RenderCompleteness.COMPLETE`), and `zxing-cpp` decoded both barcodes cleanly.
   - Injecting `PrinterStatus.MEDIA_OUT` caused unmodified `python-escpos` to report `is_online() == False` and `paper_status() == 0` via real Epson `DLE EOT` status queries.

---

## 3. Rendering Performance & Memory Measurements (`macOS arm64`)

Measured over warm repeated iterations with Python `tracemalloc` active:

| Documented Workload | Output Dimensions | PNG Size | Median Latency | Throughput | Peak Python Heap (`tracemalloc`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **ZPL II ERP Label (`50 × 70 mm`, `203 DPI`)** | `400 × 559 px` | `10.1 KiB` | `13.20 ms` | `75.8 jobs/s` | `0.39 MiB` |
| **ZPL II ERP Label (`50 × 70 mm`, `300 DPI`)** | `591 × 827 px` | `15.1 KiB` | `19.78 ms` | `50.5 jobs/s` | `0.37 MiB` |
| **ZPL II ERP Label (`50 × 70 mm`, `600 DPI`)** | `1181 × 1654 px` | `32.7 KiB` | `64.73 ms` | `15.4 jobs/s` | `0.39 MiB` |
| **ESC/POS Retail Receipt (`80 mm`, `203 DPI`)** | `639 × 833 px` | `16.7 KiB` | `21.11 ms` | `47.4 jobs/s` | `0.37 MiB` |

---

## 4. Honest Limitations & Boundaries

- **Simulated rendering vs. physical printer firmware:** Built-in Pillow backends use scalable FreeType fonts (`DejaVuSans`/`Menlo`/Pillow default) rather than proprietary Zebra Triumvirate or Epson hardware ROM bitmap glyphs. Exact pixel dimensions, layout alignment, clipping detection, and independent barcode decodability are verified; bit-identical hardware ROM font kerning is explicitly **not** claimed.
- **Verified subsets, not full language coverage:** Only the documented ZPL II and ESC/POS command subsets are rendered. Unsupported commands are explicitly surfaced via `UNSUPPORTED_COMMAND` diagnostics and `RenderCompleteness.PARTIAL`.
- **Out-of-scope technologies for MVP:** TSPL2, EPL2, CPCL, PCL 5/6, PostScript, PDF Direct Printing, and OS-native USB/IPP printer driver enumeration are not implemented natively in this MVP (see local contributor drafts `docs/issues/21`–`23` and external Apache-2.0 IPP providers `ippsample`/`pappl`/`lprint`).
- **Community issue preservation:** Community-reserved [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) (`examples/profiles/zpl_label_printer.yaml`) and [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5) (`virtrig[api]`) remain untouched.
