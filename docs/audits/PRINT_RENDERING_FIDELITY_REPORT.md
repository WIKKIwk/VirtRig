# Print Rendering Fidelity, Developer Experience & `v0.7.0-rc.2` Readiness Report

**Audit Date:** 2026-12-12  
**Baseline Commit:** `e0218df` (Milestone 21 `main`)  
**Published Baselines:** Stable `v0.6.0` | Pre-Release `v0.7.0-rc.1` (`da24ed7`)  
**Test Environment:** macOS (`Darwin 27.3.0 arm64`), Python `3.12.13`, `pillow==13.0.0`, `python-barcode==0.16.1`, `segno==1.6.6`, `zxing-cpp==3.2.1`, `pypdfium2==5.15.2`

---

## 1. Audit Scope: Independently Verified vs. Internal-Only Properties

Prior Milestones 17–21 established functional rendering, stress reliability (`1,000` ZPL + `1,000` ESC/POS + `100` multi-page IPP PDF), security limits, and live CUPS L1/L2/L3 OS integration. However, auditing the test suite revealed that several dimensional properties had only been asserted via VirtRig's own internal metadata (`RenderedPage.width_px`, `element_boxes`) rather than independent pixel-level and PDF-level inspection:

| Rendering Property | Prior Verification (M17–M21) | Milestone 22 Independent Verification |
| :--- | :--- | :--- |
| **Nominal DPI vs. native `dpmm` raster size** | Internal `MediaConfig` unit tests | Independent PNG pixel scan (`PIL.Image.size`) + `pypdfium2` `/MediaBox` measurement |
| **PDF physical page geometry** | Checked `%PDF` header only for thermal exports | Independent `pypdfium2` `get_size()` point-to-mm conversion (`<= 0.01 mm` error at native `dpmm`) |
| **Coordinate origins (`^FO`, `^FT`, `^LH`)** | Tested visually; internal boxes only | Independent raw ink bounding-box scan (`< 128` pixel threshold) — caught `+10 dot` barcode X shift & `+60 dot` `^FT` Y shift |
| **White-erase graphics (`^GB...,W`, `^GC...,W`)** | Untested | Independent center-pixel check — caught silent no-op bug (`FID-2`) and verified fix (`255`) |
| **1D barcode module width & quiet zone** | `zxing-cpp` decode only (no run-width scan) | Independent horizontal/vertical scanline run-width verification (`min_black_bar == module_width`, left quiet zone) |
| **Rotation (`^BCR`, `Orientation.LANDSCAPE`)** | Text rotation only | Independent swapped-dimension pixel check + vertical scanline module check + `zxing-cpp` decode |
| **Text width scaling (`^A` `w != h`) & `^FB` wrap** | Untested width ratio; heuristic char wrap | Independent ink-width ratio (`0.50` for `40,20` vs `40,40`) & pixel-width wrap containment (`<= block_width`) |
| **ESC/POS barcode/QR/bitmap clipping** | Text-line clipping only | Independent overflow checks verifying `clipped=True` + `CONTENT_CLIPPED` diagnostics |
| **Rendering determinism** | Visual MAE=0 self-compare | 3× repeated raw PNG `SHA-256` byte-for-byte identity |

---

## 2. Manufacturer-Specific Printer Compatibility Matrix

> **Honest Compatibility Rule:** Compatibility is never inferred from brand names alone. Each row below separates **(a) documented model hardware specifications** from **(b) verified VirtRig command-subset coverage** and **(c) physical hardware status** (VirtRig does **not** emulate proprietary firmware, hardware ROM kerning tables, or thermal printhead burn curves).

| Manufacturer & Model | Documented Command Languages | Native Resolution (DPI & `dpmm`) | Max Printable Width | Supported Media Types | Coordinate / Orientation Behavior | Verified VirtRig Subset Support | Physical Hardware Compatibility |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Zebra ZD421** *(Desktop)* | ZPL II, EPL2, XML, ZBI, PDF Direct | `203 dpi` (`8 dots/mm`) or `300 dpi` (`12 dots/mm`) | `104 mm` (`831/832 dots` @ 8 dpmm); `108 mm` (300 dpi non-cartridge) | Gap, black-mark, continuous, fanfold | Upper-left origin `^FOx,y` + `^LHx,y`; baseline `^FTx,y`; `^PW`/`^LL` in native dots; `N`/`R`/`I`/`B` field rotations | **ZPL II subset verified** (`zpl_printer` w/ `dpmm=8.0` or `12.0`); EPL2/ZBI out of scope (Draft 23) | Not tested against physical ZD421; synthetic geometry & barcodes verified offline |
| **Zebra ZT411** *(Industrial)* | Resident ZPL, ZPL II, EPL, XML-Enabled | `203 dpi` (`8 dots/mm`), `300 dpi` (`12 dots/mm`), `600 dpi` (`24 dots/mm`) | `104 mm` (`4.09 in`) across 203/300/600 dpi | Gap, notch, black-mark, continuous, thermal transfer & direct | Dot-addressed ZPL II (`^FO`/`^FT`/`^PW`/`^LL`/`^PQ`); 24 dpmm requires `MediaConfig(dpmm=24.0)` | **ZPL II subset verified** at `8`, `12`, and `24 dpmm` (bounded by `max_pixels`) | Not tested against physical ZT411 |
| **Epson TM-T88VII** *(POS Receipt)* | Epson ESC/POS (canonical reference) | `180 × 180 dpi` (`~7.087 dots/mm`) | `72.2 mm` (`512 dots` on 80 mm) / `50.8 mm` (`360 dots` on 58 mm) | Continuous thermal receipt roll (`80 mm` / `58 mm`) | Streamed line/raster flow (`ESC a` align, `GS L`/`GS W` margins, `GS V` auto-cutter, `DLE EOT 1..4` real-time status) | **ESC/POS subset verified** (`escpos_printer` w/ custom `dpi=180` or `203`; `DLE EOT 1..4` verified with `python-escpos==3.1`) | Not tested against physical TM-T88VII |
| **Epson TM-T20III** *(POS Receipt)* | Epson ESC/POS | `203 × 203 dpi` (`~7.992 dots/mm`) | `72 mm` (`576 dots` on 80 mm) / `52.5 mm` (`420 dots` on 58 mm) | Continuous thermal receipt roll (`80 mm` / `58 mm`) | Standard ESC/POS line/raster flow; `576` dots printable width matches `MediaConfig.preset("receipt_80mm", dpi=203)` (`575 px`) | **ESC/POS subset verified** (`receipt_80mm` & `receipt_58mm` presets) | Not tested against physical TM-T20III |
| **TSC TE200 / TE210** *(TE300 @ 300 dpi)* | TSPL-EZD (TSPL2 native + EPL/ZPL/DPL emulations) | `203 dpi` (`8 dots/mm`, `0.125 mm` dot); TE300: `300 dpi` (`12 dots/mm`) | `108 mm` (`4.25 in`, `864 dots` @ 8 dpmm) | Gap, black-mark, continuous, fanfold | Native TSPL2 uses `SIZE` in mm/in + dot coordinates with `DIRECTION`/`REFERENCE`; ZPL emulation accepts ZPL II subset | **ZPL-emulation workloads only** via `zpl_printer` (`dpmm=8.0`/`12.0`); native **TSPL2 reserved in Draft 21** | Not tested against physical TSC hardware |
| **Xprinter XP-420B** *(Label)* | TSPL, ZPL, EPL, DPL | `203 dpi` (`8 dots/mm`) | `108 mm` (`4.25 in`) | Gap, black-mark, continuous | TSPL primary; ZPL emulation subset shares `8 dpmm` dot coordinates | **ZPL-emulation subset only**; native TSPL reserved in Draft 21 | Not tested against physical XP-420B |
| **Xprinter XP-80T / XP-Q80I** *(Receipt)* | ESC/POS | `203 dpi` (`8 dots/mm`) | `72 mm` (`576 dots` / `512 dots` selectable on 80 mm roll) | Continuous thermal receipt roll (`79.5 ± 0.5 mm`) | ESC/POS byte stream (`ESC a`, `GS k`, `GS ( k`, `GS V`, `DLE EOT`) | **ESC/POS subset verified** (`escpos_printer`, `receipt_80mm`) | Not tested against physical XP-80T/XP-Q80I |
| **Godex G500** *(G530 @ 300 dpi)* | EZPL (native), GEPL, GZPL (ZPL emulation), GDPL auto-switch | `203 dpi` (`8 dots/mm`); G530: `300 dpi` (`12 dots/mm`) | `108 mm` (`4.25 in`) | Gap, black-mark, continuous | Native EZPL differs from ZPL II; GZPL mode uses ZPL II dot coordinates | **GZPL (ZPL-mode) subset only**; native EZPL unsupported | Not tested against physical Godex hardware |
| **Brother TD-4420DN** *(Desktop Label)* | Brother Raster (PTCBP), ESC/P, ZPL II emulation, CPCL emulation, b-PAC | `203 × 203 dpi` (`8 dots/mm`) | `104.1 mm` (`4.09 in` print width on up to `118 mm` media) | Gap, black-mark, continuous | Native Brother Raster is proprietary; ZPL II emulation mode accepts standard ZPL II coordinates | **ZPL II emulation subset only**; native Brother Raster & ESC/P unsupported | Not tested against physical Brother TD-4420DN |

**Primary Official Documentation References:**
- Zebra ZPL II Programming Guide (`^FO`, `^FT`, `^GB`, `^BC`, quiet zone 10× X-dimension rules) & Zebra ZD421 / ZT411 Technical Specification Sheets (`zebra.com`).
- Seiko Epson ESC/POS Technical Reference Guides for TM-T88VII (`180 dpi`, `512/360 dots`) and TM-T20III (`203 dpi`, `576/420 dots`) (`epson.com`).
- TSC TE200/TE210/TE300 Series User & TSPL/TSPL2 Programming Manuals (`8 dots/mm = 0.125 mm/dot`, `12 dots/mm`, `108 mm` print width).
- Godex G500/G530 Specifications (`8/12 dots/mm`, `108 mm`, EZPL/GZPL), Brother TD-4420DN Specifications (`203 dpi`, `104.1 mm`, Raster/ZPL II emulation), and Xprinter XP-420B & XP-80T/XP-Q80I Technical Manuals (`203 dpi`, `576 dots` / `108 mm`).

---

## 3. Nominal DPI vs. Native `dpmm` Mathematics & Measured Fidelity Fixes (`FID-1`–`FID-6`)

### 3.1 Nominal DPI vs. Native Metric `dpmm` Drift
Thermal printheads from Zebra, TSC, Godex, and Xprinter have physical heating elements pitched at exact metric densities (`8`, `12`, `24 dots/mm`), which correspond to **`203.2`**, **`304.8`**, and **`609.6 DPI`** rather than integer `203`/`300`/`600 DPI`. On a `100 × 150 mm` shipping label:

| Resolution Mode | Effective `dots/mm` | `100 × 150 mm` Raster | Delta vs. Native `dpmm` |
| :--- | :---: | :---: | :---: |
| Nominal `dpi=203` | `7.9921` | `799 × 1199 px` | `-1 × -1 dot` (`-0.13 × -0.13 mm`) |
| Native `dpmm=8.0` (`203.2 DPI`) | `8.0000` | `800 × 1200 px` | `0 × 0 dots` (exact) |
| Nominal `dpi=300` | `11.8110` | `1181 × 1772 px` | **`-19 × -28 dots` (`-1.58 × -2.33 mm`)** |
| Native `dpmm=12.0` (`304.8 DPI`) | `12.0000` | `1200 × 1800 px` | `0 × 0 dots` (exact) |
| Nominal `dpi=600` | `23.6220` | `2362 × 3543 px` | **`-38 × -57 dots` (`-1.58 × -2.38 mm`)** |
| Native `dpmm=24.0` (`609.6 DPI`) | `24.0000` | `2400 × 3600 px` | `0 × 0 dots` (exact) |

Developers targeting exact metric printhead widths should configure `MediaConfig.preset("100x150", dpmm=8.0)` or `dpmm=12.0`.

### 3.2 Independently Measured Defects & Verified Fixes

All measurements below were collected via independent raw-PNG pixel scanning (`< 128` ink bbox and scanline run widths) and `pypdfium2` `/MediaBox` extraction (`tests/test_printing_fidelity_and_inspector.py`):

| ID | Component | Measured Error Before Fix | Root Cause | Fix Implemented | Measured Result After Fix |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`FID-1`** | `media.py`, `backends.py` | PDF `/MediaBox` drift `+0.099 × +0.148 mm` (`8 dpmm`) and `-0.066 × -0.098 mm` (`12 dpmm`) on `100×150 mm` | `_encode_pdf`/`_encode_png` used integer `effective_dpi` (`203`/`305`) instead of exact `dpmm * 25.4` (`203.2`/`304.8`) | Added `MediaConfig.effective_dpi_exact` and passed float resolution to PNG/PDF encoders | **`+0.0000 × -0.0000 mm`** error at `8` & `12 dpmm` |
| **`FID-2`** | `backends.py` | ZPL `^GB...,W` white-erase box center pixel = `0` (black; silent no-op) | `_composite_bw` used `ImageChops.darker(dst, 255) == dst` | Added `erase_white=True` mask path painting `255` onto canvas for `^GB`/`^GC` with `color="W"` | Center pixel = **`255` (pure white)**; outer border preserved (`0`) |
| **`FID-3`** | `barcodes.py`, `zpl_parser.py`, `backends.py` | ZPL `^FO30,100 ^BY2 ^BCN,60,N` X error = **`+10 dots`** (`x=40`); `^FT30,160` Y error = **`+60 dots`** (`y=160..220`) | `render_1d_barcode` prepended `quiet_zone_px=10` white margin inside patch; `ZplBarcodeElement` dropped `is_baseline` | Passed `quiet_zone_px=0` for ZPL 1D barcodes (canvas supplies quiet zone) and propagated `is_baseline` for `^FT` | **`0 dot`** X error (`x=30`), **`0 dot`** Y error (`y=100..160`), `min_bar=2px`, `zxing-cpp` verified |
| **`FID-4`** | `backends.py` | `^FB200,4,0,C` wide `'W'×18` rendered `345 px` wide (**`+145 px` overflow** outside `200 px` block) | Heuristic `avg_char = font_height * 0.55` char-count wrapping | Implemented `_wrap_text_to_pixels()` using actual `ImageDraw.textbbox` glyph widths | **`184 px <= 200 px`** (`0 px` overflow), stays within `(20..220)` |
| **`FID-5`** | `backends.py` | `^A0N,40,20` vs `^A0N,40,40` rendered identical `166 px` width (`ratio = 1.00`) | Parsed `elem.font_width` was never applied to text patch | Applied horizontal scaling (`scale_x = font_width / font_height`, bounded `0.25..4.0`) | `83 px` vs `166 px` (**exact `0.50` ratio**) |
| **`FID-6`** | `backends.py` | ESC/POS wide barcode lacked `CONTENT_CLIPPED` diagnostic; oversized QR (`532 px` on `464 px` roll) & bitmaps had `clipped=False` | Missing `printable_w` diagnostic checks on ESC/POS barcode/QR/bitmap items | Added `clipped_any = True` + `CONTENT_CLIPPED` diagnostics for ESC/POS 1D, QR, and `GS v 0` | **`clipped=True` + `CONTENT_CLIPPED`** on all 3 |
| **`DX-3`** | `adapters.py` | `protocol_options={"media_preset": "50x70", "orientation": "landscape"}` silently ignored `orientation` | `_resolve_media()` omitted `orientation` when calling `MediaConfig.preset()` | Forwarded `orientation` option cleanly to `MediaConfig.preset()` | Landscape `50×70` renders exact `560 × 400 px` @ `8 dpmm` |

> **Honest Residual Differences vs. Physical Hardware:**
> - **2D Barcode Quiet Zone Padding:** `segno` (`border_modules=2`) and `zxing-cpp` Data Matrix (`quiet_zone_px=8`) still include an internal white quiet border around 2D symbols (`+8` dots on QR @ scale 4, `+13` dots on Data Matrix @ scale 5) to guarantee reliable optical/decoder scanning even when placed tightly against borders.
> - **Font Metrics:** Built-in `PillowZplBackend` uses FreeType TrueType fonts (`DejaVuSans` / Arial / Pillow default), not proprietary Zebra Triumvirate / CG Triumvirate Bold Condensed ROM outlines. Character spacing and ascender bearings differ slightly from hardware ROM glyphs; independent cross-renderer comparison with `BinaryKits.Zpl` remains reserved for external contributors in Draft 22.

---

## 4. Synthetic Industrial Label Suite Verification

All workloads use 100% synthetic data (`tests/test_printing_fidelity_and_inspector.py::TestSyntheticIndustrialLabelWorkloads`) and independently decode every barcode with `zxing-cpp==3.2.1`:

| Synthetic Workload | Media & Resolution | Elements Verified | Independent `zxing-cpp` Decodes | Result |
| :--- | :---: | :--- | :--- | :---: |
| **Product Label** | `50 × 70 mm` @ `8 dpmm` (`400 × 560 px`) | Inverted banner, `16×8` `^GF` monochrome logo, SKU, batch, production date, weight, Code 128, QR, PDF export | `Code128: B2026-0912`, `QRCode: SYN\|SKU:SYN-VALVE-042\|...` | **PASS** (`0` warnings, `0` clipping) |
| **Inventory Label** | `40 × 30 mm` @ `8 dpmm` (`320 × 240 px`) | Border, bin ID, quantity/weight, EAN-13, Data Matrix (`docs/portal/assets/printing/industrial_40x30_inventory_8dpmm.png`) | `EAN13: 5901234123457`, `DataMatrix: SYN-BIN-A14` | **PASS** (`0` warnings, `0` clipping) |
| **Shipping Label** | `100 × 150 mm` @ `8 dpmm` (`800 × 1200 px`) | Multi-line `^FB` address, `^GF` logo, batch/weight, `^BY3` Code 128, QR, Data Matrix, `^PQ3` (`3` copies) (`industrial_100x150_shipping_8dpmm.png`) | `Code128: SHP20268841`, `QRCode: SYN-SHIP\|...`, `DataMatrix: SHP-2026-8841-DOCK4B` | **PASS** (`copies=3`, `0` clipping) |
| **Rotated Landscape Label** | `70 × 50 mm` (`Orientation.LANDSCAPE`, `560 × 400 px`) | Live TCP `zpl_printer` w/ `orientation="landscape"` + 90°-rotated `^BCR` barcode | `Code128: ROT-90` | **PASS** (`0` px tolerance) |
| **Tight Boundary vs. Invalid Layouts** | `40 × 30 mm` (`2 mm` margins -> `288 × 208` printable) | Exact `288×208` fits cleanly; `290×208` triggers `CONTENT_CLIPPED`; non-numeric EAN-13 triggers `BARCODE_RENDER_ERROR` + `PARTIAL` | Verified explicit error/warning separation | **PASS** |

---

## 5. Print Job Inspector Usability & Security Audit (`src/virtrig/printing/inspector.py`)

Auditing the prior flat-HTML `PrintJobInspectorServer` as a first-time developer uncovered concrete usability bottlenecks (hardcoded `420 px` max image width with no zoom, dumping all pages of a multi-page PDF vertically at once, no printer filter, no inline command preview, no PDF/SVG/JSON export links, and unstyled error states).

**Implemented Improvements (zero new dependencies, zero JS frameworks, strictly read-only & loopback-only):**
- **Multi-printer filter bar** (`?device=<id>`) with per-printer job counts and job-history sidebar with color-coded completeness (`COMPLETE`/`PARTIAL`/`FAILED`), clipping, and ingest-status badges.
- **Zoom controls** (`Fit`, `50%`, `100% (1:1)`, `150%`, `200%`) using `image-rendering: pixelated` at 100%+ for crisp thermal dot & barcode module inspection.
- **Paginated multi-page navigation** (`?page=<idx>`, bounded to 12 page links + Prev/Next + `loading="lazy"`) so large documents load 1 page PNG at a time.
- **Physical geometry banner** displaying media preset, physical mm, native `dots/mm` + DPI, printable dot box, backend name, render duration (`ms`), and `printer_status_at_ingest`.
- **Per-job export endpoints:** PNG download (`?download=1`), PDF (`/jobs/{id}/page/{n}.pdf`), SVG (`/jobs/{id}/page/{n}.svg` served with `Content-Security-Policy: sandbox` + `Content-Disposition: attachment`), JSON metadata (`/jobs/{id}/summary.json`), and raw bytes (`/jobs/{id}/raw`).
- **Bounded inline command preview:** Escaped ZPL/text view or 16-byte hex+ASCII dump capped at `4,096` bytes for large binary PDFs.
- **Security verification (`test_inspector_empty_multi_printer_zoom_pagination_exports_and_xss`):** Preserves `Content-Security-Policy: default-src 'none'; img-src 'self'; style-src 'unsafe-inline'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Cache-Control: no-store`, full `html.escape` against `<script>`/`<img onerror>` injection in `device_id`, ZPL text, and query parameters, and zero engine/fault control endpoints (preserving Issue #5).

---

## 6. First-Time Developer Experience (DX) Audit

Executed in a clean isolated environment (`/tmp/virtrig-dx-rc1`, Python `3.12.13`) following only public documentation (`docs/portal/hardware-hub/virtual-printing-lab.md`):

- **Setup & execution metrics (`virtrig[printing,printing-ipp]==0.7.0rc1`):**
  - Clean install + documented ZPL TCP `pytest` workflow (install → start virtual ZPL printer → send TCP label → verify dimensions & `zxing-cpp` Code 128 → inject `MEDIA_OUT` → recover `READY`): **4 manual steps, `2.16 s` execution time** after cached wheel install (`~8–15 s` cold download).
- **Documented Gaps Identified & Fixed:**
  1. **Incomplete fault/recovery assertion in portal quickstart (`virtual-printing-lab.md`):** The snippet injected `MEDIA_OUT` on the last line without showing the rejected `FAILED` job assertion and recovery back to `READY`. Updated the portal snippet to show the complete fault → assert `FAILED` → reload `READY` → assert `COMPLETE` cycle.
  2. **Published `v0.7.0rc1` vs. unreleased `main` CLI distinction:** Running `virtrig printing doctor` on published `0.7.0rc1` exits with `invalid choice: 'printing'` because `virtrig printing doctor|ipp` landed in Milestone 21 on `main`. Portal documentation now explicitly flags `main`-only commands vs. `0.7.0rc1` capabilities.
  3. **Silent `orientation` drop on `media_preset` (`adapters.py`):** Fixed (`DX-3`) so YAML/SDK users specifying `{"media_preset": "50x70", "orientation": "landscape"}` get rotated dimensions immediately.
  4. **Inspector discoverability:** Added zoom, pagination, printer filters, and inline ZPL preview so developers no longer need to download `.bin` files externally just to inspect ZPL commands.

---

## 7. Release Readiness Assessment: `v0.7.0-rc.2`

### Changes Accumulated on `main` Since `v0.7.0-rc.1` (`da24ed7`)
1. **Milestone 21 (`f154535`..`e0218df`):** Native OS CUPS L2 (`CupsQueueManager`, verified live on Linux & macOS CI) + Linux Avahi L3 (dual opt-in mDNS gate), `virtrig printing doctor|ipp` CLI commands, macOS CUPS `Validate-Job` exact floating-point PPD media fix (`ce8c7e1`).
2. **Milestone 22 (this milestone):** 6 measured rendering fidelity fixes (`FID-1`–`FID-6`), adapter `orientation` forwarding (`DX-3`), upgraded read-only loopback Print Job Inspector, independent geometry & synthetic industrial label regression suite, manufacturer compatibility matrix, and publication-ready contributor backlog (Drafts 20–25).

### Backward Compatibility & Behavioral Notes
- **Core runtime dependencies:** Unchanged (`0` new core packages; optional extras `virtrig[printing]` and `virtrig[printing-ipp]` unchanged).
- **v0.6.0 / v0.7.0-rc.1 compatibility:** All existing CLI commands, SDK APIs, YAML profiles, and 213+ tests remain green.
- **Intentional fidelity correction to highlight in `v0.7.0-rc.2` release notes:** ZPL 1D barcodes (`^BC`/`^B3`/`^BE`/`^BU`) now align their first bar at exact `^FO x,y` (removing the prior `+10 dot` internal left quiet-zone shift) and respect `^FT` baseline positioning; white-erase `^GB`/`^GC` (`W`) now erases black pixels; `^A` horizontal `font_width` scaling and pixel-accurate `^FB` wrapping are now active. Teams comparing pixel-exact golden PNGs generated by `0.7.0rc1` for ZPL labels with 1D barcodes or non-square fonts should review the improved alignment intentionally.

### Remaining Limitations (Acceptable for Pre-Release `rc.2`; Tracked Before `v0.7.0` Final)
- Windows L1/L2 Microsoft IPP Class Driver remains unverified live (staged in Draft 24).
- macOS L3 Bonjour automatic discovery remains disabled/unverified by default (staged in Draft 25).
- Native TSPL2 backend (Draft 21), external `BinaryKits.Zpl` reference renderer (Draft 22), and additional presets/EPL2 (Draft 23) remain preserved for external contributors.
- External contributor PRs `#24`, `#25` (Issue `#4`), and `#26` (Issue `#16`) remain in active contributor review and should not be rushed or overwritten.

### Recommendation

> **Decision: `GO` for `v0.7.0-rc.2` pre-release** *(conditional on green cross-platform CI on this commit and explicit maintainer release authorization; no tag or PyPI upload performed in Milestone 22).*  
> **Decision: `HOLD` on `v0.7.0` final stable** until `v0.7.0-rc.2` receives external testing feedback and active contributor PRs (`#25`, `#26`) conclude cleanly.
