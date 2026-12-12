# Draft Issue 21: Add TSC TSPL / TSPL2 Virtual Label Printer Parser and Rendering Backend (`tspl_printer`)

> **Status:** Local draft — publication-ready, awaiting maintainer approval before opening remotely on GitHub.

**Difficulty:** Intermediate  
**Target Expertise:** Python, Thermal Label Printing (TSPL/TSPL2), Pillow, Barcode Testing  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `protocol`, `printing`

---

## Problem Statement

Many warehouse, retail, logistics, and OEM thermal label printers (TSC TE200/TE210/MH241, Xprinter XP-420B/XP-365B, Gprinter, Rongta) use **TSPL / TSPL2** (`SIZE`, `GAP`, `BLINE`, `DIRECTION`, `REFERENCE`, `CLS`, `TEXT`, `BARCODE`, `QRCODE`, `BOX`, `BAR`, `BITMAP`, `PRINT m,n`) rather than Zebra ZPL II.

VirtRig's optional Virtual Printing Lab (`virtrig[printing]`) currently provides offline `zpl_printer` and `escpos_printer` backends, but developers building TSPL2 label generators cannot yet test real TCP/serial TSPL2 output, physical millimeter media sizing, rotation/origin direction, or barcode decodability without physical TSPL hardware.

## Verified Upstream References

- **TSC TSPL/TSPL2 Programming Manual:** Official command reference for `SIZE` (mm/inch), `GAP` / `BLINE`, `DIRECTION n,m`, `REFERENCE x,y`, `CLS`, `TEXT`, `BARCODE`, `QRCODE`, `BOX`, `BAR`, `BITMAP`, `PRINT m,n`, and `<ESC>!?` status query.
- **TSC TE200 / TE210 / TE300 Hardware Specifications:** `8 dots/mm` (`203 dpi`, `0.125 mm/dot`) and `12 dots/mm` (`300 dpi`), `108 mm` max printable width.
- **VirtRig Architecture & Existing Backends:**
  - `docs/decisions/ADR-0007-virtual-printing-lab-architecture.md`
  - `src/virtrig/printing/backends.py` (`RenderBackend` protocol, `PillowZplBackend`, `PillowEscPosBackend`)
  - `src/virtrig/printing/adapters.py` (`_BaseVirtualPrinterAdapter`)
  - `src/virtrig/printing/media.py` (`MediaConfig`, `MediaType.GAP`, `MediaType.BLACK_MARK`, `dpmm=8.0`/`12.0`)
  - `src/virtrig/printing/barcodes.py` (`render_1d_barcode`, `render_qr_code`, `decode_barcodes_from_png`)

## Implementation Boundaries & Non-Goals

- **In scope:** Pure-Python TSPL2 subset parser (`src/virtrig/printing/tspl_parser.py`), `PillowTsplBackend` implementing `RenderBackend`, stateful `TsplPrinterAdapter` (`protocol_name = "tspl_printer"`) registered lazily in `ComponentRegistry`, explicit `UNSUPPORTED_COMMAND` diagnostics, and offline tests.
- **Non-goals:** Do **not** add new mandatory core runtime dependencies (reuse existing `virtrig[printing]` extras: `pillow`, `python-barcode`, `segno`, `zxing-cpp`); do **not** claim physical TSC/Xprinter hardware firmware certification; do **not** implement filesystem/EEPROM download commands (`DOWNLOAD`, `RUN`, `KILL` — reject safely with `SECURITY_BLOCKED_COMMAND`).
- **Community preservation:** Do not modify community-reserved Issue #11 (`examples/profiles/zpl_label_printer.yaml`) or Issue #5 (`virtrig[api]`).

## Reproduction & Verification Workflow

1. Send a synthetic `50 × 70 mm` TSPL2 label over loopback TCP (`127.0.0.1:<ephemeral>`) to `protocol: tspl_printer`:
   ```text
   SIZE 50 mm, 70 mm
   GAP 3 mm, 0 mm
   DIRECTION 1
   CLS
   BOX 12,12,388,548,3
   TEXT 24,24,"3",0,1,1,"SYNTHETIC TSPL2 LABEL"
   BARCODE 28,90,"128",64,1,0,2,2,"TSPL-2026-01"
   QRCODE 28,200,M,4,A,0,"VIRTRIG|TSPL2|OK"
   PRINT 1,1
   ```
2. Capture the rendered job via `PrintJobStore` and verify `400 × 560 px` at `8 dpmm`, `0` clipping, and independent `zxing-cpp` decoding of both Code 128 and QR Code.

## Measurable Acceptance Criteria

1. `src/virtrig/printing/tspl_parser.py` parses the documented TSPL2 subset (`SIZE`, `GAP`, `BLINE`, `DIRECTION`, `REFERENCE`, `CLS`, `TEXT`, `BARCODE`, `QRCODE`, `BOX`, `BAR`, `BITMAP`, `PRINT`) with line-level `UNSUPPORTED_COMMAND` diagnostics and `SECURITY_BLOCKED_COMMAND` rejection for storage/filesystem commands.
2. `PillowTsplBackend` implements `RenderBackend` using exact metric `dpmm` (`8.0`/`12.0`), produces PNG (and optional PDF), enforces `SecurityLimits` (`max_job_bytes`, `max_pixels`, `max_copies_per_job`), and detects `CONTENT_CLIPPED`.
3. `TsplPrinterAdapter` (`protocol_name = "tspl_printer"`) integrates cleanly with `SyncSimulationHarness`, `PrintJobStore`, `PrintAssertions`, `PrintJobInspectorServer`, and stateful printer faults (`MEDIA_OUT`, `COVER_OPEN`, `PAPER_JAM`).
4. Cross-platform tests cover `50×70 mm` and `40×30 mm` labels, independent `zxing-cpp` decoding, rotation (`DIRECTION`), clipping, malformed commands, and security bounds.
5. Zero new core dependencies; existing `zpl_printer`, `escpos_printer`, and `VirtualIppPrinter` suites remain unaffected.

## Testing Instructions

```bash
uv sync --dev --extra printing
uv run pytest tests/test_virtual_printing.py tests/test_printing_fidelity_and_inspector.py -v
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
```

## Security & Privilege Restrictions

- Treat TSPL2 print streams as untrusted input; enforce all `SecurityLimits` caps.
- Block file-storage commands (`DOWNLOAD`, `KILL`, `RUN`, `EOP`) cleanly without touching the host filesystem.
- Zero elevated privileges or external network calls required.
