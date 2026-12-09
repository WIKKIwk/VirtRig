# Add TSC TSPL / TSPL2 virtual label printer parser and rendering backend (`tspl_printer`)

**Difficulty:** Intermediate  
**Target Expertise:** Python, Thermal Label Printing (TSPL/TSPL2), Pillow, Barcode Testing  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `protocol`, `printing`

---

## Actual Developer Problem
Many warehouse, retail, and OEM thermal label printers (TSC, Xprinter label models, Gprinter, Rongta) use **TSPL / TSPL2** (`SIZE`, `GAP`, `BLINE`, `CLS`, `TEXT`, `BARCODE`, `QRCODE`, `BOX`, `BAR`, `BITMAP`, `PRINT m,n`) instead of ZPL II. Developers writing ERP/WMS label generators for TSPL printers currently lack a local offline virtual printer that renders physical-dimension PNGs and verifies barcode decodability in CI.

## Relevant Files and Architecture
- `src/virtrig/printing/backends.py` — `RenderBackend` protocol (`PillowZplBackend`, `PillowEscPosBackend`).
- `src/virtrig/printing/adapters.py` — `_BaseVirtualPrinterAdapter` base class.
- `src/virtrig/printing/media.py` — `MediaConfig` (including `GAP` and `BLACK_MARK` sensing).
- `docs/decisions/ADR-0007-virtual-printing-lab-architecture.md`.

## Acceptance Criteria
1. Add `src/virtrig/printing/tspl_parser.py` parsing the verified TSPL2 subset (`SIZE`, `GAP`, `BLINE`, `DIRECTION`, `REFERENCE`, `CLS`, `TEXT`, `BARCODE`, `QRCODE`, `BOX`, `BAR`, `BITMAP`, `PRINT`) with explicit `UNSUPPORTED_COMMAND` diagnostics.
2. Add `PillowTsplBackend` implementing `RenderBackend` and `TsplPrinterAdapter` (`protocol_name = "tspl_printer"`) registered lazily in `ComponentRegistry`.
3. Add real TCP loopback tests in `tests/test_virtual_printing.py` verifying pixel dimensions, independent `zxing-cpp` barcode decoding, clipping detection, and security bounds (`max_pixels`, `max_copies_per_job`).
4. Zero new mandatory runtime dependencies (uses existing `virtrig[printing]` extras).
