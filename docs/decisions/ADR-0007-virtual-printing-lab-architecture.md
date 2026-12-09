# ADR-0007: Virtual Printing Lab Architecture (`virtrig.printing`)

**Status:** Accepted  
**Date:** 2026-12-09  
**Context:** Milestone 17 — Virtual Printing Lab  
**Related ADRs:** [ADR-0004 (Control API)](ADR-0004-control-api-architecture.md), [ADR-0005 (Virtual Hardware Providers)](ADR-0005-virtual-hardware-provider-architecture.md)

---

## 1. Context & Problem

Developers building ERP, MES, WMS, POS, logistics, and label-design software need to test printing pipelines without owning physical thermal or office printers. Simply acknowledging bytes on TCP port `9100` does not catch broken ZPL/ESC/POS syntax, 203 vs 300 DPI coordinate drift, clipped barcodes, unreadable QR codes, wrong paper margins, or broken fault-recovery loops.

At the same time, VirtRig must:
1. Keep its core runtime dependency footprint minimal (`pydantic`, `PyYAML`, `pymodbus` only).
2. Remain 100% offline, cross-platform, Apache-2.0 permissive, and safe when ingesting untrusted print streams.
3. Strictly avoid overlapping with community-reserved [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) (`examples/profiles/zpl_label_printer.yaml`, a zero-dependency `generic_tcp` host-status stub) and [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5) (`virtrig[api]` engine control API).

---

## 2. Decision

Introduce an **optional, modular Virtual Printing Lab subsystem** under `src/virtrig/printing/`, enabled via the optional dependency extra `virtrig[printing]`:

```toml
[project.optional-dependencies]
printing = [
    "pillow>=11.0,<14",
    "python-barcode>=0.15,<1",
    "segno>=1.6,<2",
    "zxing-cpp>=2.3,<4",
]
```

### 2.1 Layered Architecture

```
Unmodified Client (TCP :9100 / POSIX PTY / Serial / python-escpos / simple-zpl2)
        │
        ▼
[1] VirtRig Transport Layer (Existing: tcp, pty, serial; framing: raw)
        │
        ▼
[2] Virtual Printer Protocol Adapter (ZplPrinterAdapter / EscPosPrinterAdapter)
        ├── Stateful Printer Machine (ready, printing, paused, media_out, cover_open,
        │   ribbon_out, paper_jam, mark_sensor_error, buffer_full, disconnected)
        ├── VirtRig Fault Engine (delay, drop_response, disconnect, connection_refused)
        └── Job Ingestion Buffer (bounded max_job_bytes, framing into print jobs)
        │
        ▼
[3] Command Parser (ZPL II subset / ESC/POS subset)
        └── Structured ParsedJob IR + Explicit Unsupported-Command Diagnostics
        │
        ▼
[4] Media Configuration Model (mm, DPI/dpmm, margins, orientation, gap/black-mark/roll)
        │
        ▼
[5] Pluggable Rendering Backend (RenderBackend Protocol)
        ├── PillowZplBackend (PNG / PDF / SVG, clipping detection, exact dot geometry)
        ├── PillowEscPosBackend (dynamic continuous roll PNG / PDF, cut markers)
        └── External Backend Extension Point (e.g., BinaryKits.Zpl subprocess adapter)
        │
        ▼
[6] Bounded PrintJobStore (max_jobs, max_total_bytes, safe output path validation)
        │
        ├──► [7] Print Assertion & Visual Regression SDK (PrintAssertions, zxing-cpp decode)
        └──► [8] Optional Read-Only Loopback Print Inspector (127.0.0.1 stdlib HTTP UI)
```

### 2.2 Explicit Non-Overlap With Community-Reserved Tasks

- **Issue #11 (`examples/profiles/zpl_label_printer.yaml`):** Preserved completely untouched. Issue #11 is a beginner-friendly declarative `generic_tcp` YAML profile returning `~HI`/`~HS` responses without rendering. `virtrig.printing` introduces dedicated protocol adapters (`zpl_printer`, `escpos_printer`) and rendering/media/inspection modules.
- **Issue #5 (`virtrig[api]` Control API):** Preserved completely untouched. The optional print inspector (`virtrig.printing.inspector`) is strictly a **read-only**, loopback-only (`127.0.0.1`) print-job viewer scoped exclusively to `PrintJobStore` artifacts (HTML/PNG/JSON views of rendered labels and diagnostics); it exposes zero VirtRig engine/fault/scenario control endpoints.

### 2.3 Security & Resource Bounds (Untrusted Print Input Model)

All incoming print streams are treated as untrusted input:
- **Bounded job ingestion:** `max_job_bytes` (default `2 MiB`) rejects oversized streams cleanly (`buffer_full` / diagnostic event).
- **Bounded media & raster allocation:** `max_width_mm`, `max_height_mm`, and `max_pixels` (default `16_000_000` pixels, ~4000×4000) prevent decompression/allocation bombs (`^LL999999` or runaway ESC/POS feeds).
- **Bounded copies/labels:** `max_copies_per_job` (default `50`) prevents amplification via `^PQ999999`.
- **Bounded job history:** `PrintJobStore` enforces both `max_jobs` (default `100`) and `max_total_bytes` (default `64 MiB`) via FIFO eviction.
- **Safe filesystem boundaries:** Export paths are resolved and verified against the configured output directory (no path traversal); no print command can read or write arbitrary host files (`^XG`/`^DF` host filesystem paths are rejected).
- **Zero shell execution & zero external network access:** Built-in backends invoke pure Python/C-extension libraries in-process without `shell=True` or outbound HTTP requests.

### 2.4 Diagnostic Transparency

Unsupported commands are **never** silently discarded:
- Parsers record structured `RenderDiagnostic(severity, code, command, message, offset)` records.
- Every rendered job carries a `render_completeness` status: `"complete"` (all commands rendered), `"partial"` (one or more unsupported/degraded commands encountered), or `"failed"` (malformed/rejected job or printer fault prevented printing).
- Content extending outside the configured printable area is flagged via explicit `clipped: bool` metadata and warning diagnostics.

---

## 3. Consequences

### Positive
- Core `pip install virtrig` remains ultra-lightweight (3 runtime dependencies, zero breaking changes).
- Developers install `pip install "virtrig[printing]"` (4 permissive prebuilt wheels) and immediately capture, render, visually inspect, barcode-verify, and regression-test ZPL II labels and ESC/POS receipts locally and in CI.
- Pluggable `RenderBackend` allows future TSPL2, EPL2, CPCL, `BinaryKits.Zpl`, and `pypdfium2` backends without rewriting transports, job storage, or test assertions.

### Trade-offs & Limitations
- Built-in Pillow font metrics approximate Zebra/Epson thermal fonts using scalable FreeType fonts rather than proprietary hardware ROM glyphs; pixel-for-pixel physical hardware equivalence is explicitly not claimed.
- Office PDLs (PCL 5/6, PostScript) and IPP Everywhere remain out of scope for built-in Python rendering; IPP workflows should compose VirtRig with Apache-2.0 `ippsample`/`pappl`/`lprint`.
