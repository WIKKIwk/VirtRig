# ADR-0008: Driverless Virtual Network Printing via Upstream IPP (`ippeveprinter` + Process-Isolated PDFium Rendering)

**Status:** Accepted  
**Date:** 2026-12-11  
**Context:** Milestone 19 — Driverless Virtual Network Printing  
**Related ADRs:** [ADR-0004 (Control API)](ADR-0004-control-api-architecture.md), [ADR-0005 (Virtual Hardware Providers)](ADR-0005-virtual-hardware-provider-architecture.md), [ADR-0007 (Virtual Printing Lab)](ADR-0007-virtual-printing-lab-architecture.md)

---

## 1. Context & Problem

Milestone 17 ([ADR-0007](ADR-0007-virtual-printing-lab-architecture.md)) established VirtRig's Virtual Printing Lab for industrial thermal label and receipt printers (**ZPL II** and **Epson ESC/POS**) over raw TCP and POSIX serial transports.

Developers building ERP, document-generation, billing, healthcare, and office automation workflows also need to test **driverless network printing** over the **Internet Printing Protocol (IPP)** — including capability discovery (`Get-Printer-Attributes`), paper-size selection (`A4`, `A5`, `Letter`, `Legal`, custom), portrait/landscape orientation, color vs. monochrome modes, multi-page PDF documents, job cancellation (`Cancel-Job`), and printer outage/fault recovery — without owning physical office printers or mutating host OS printer queues.

We must achieve this while:
1. **Not reinventing a custom IPP server stack** when Apache-2.0 upstream implementations exist.
2. **Keeping VirtRig core runtime dependencies unchanged** (`pydantic`, `PyYAML`, `pymodbus` only).
3. **Treating every submitted document as untrusted input** with process isolation, hard timeouts, and loopback-only defaults.
4. **Preserving all community-reserved issues and staged drafts** ([Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5), [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11), and local drafts `docs/issues/21`–`23`).

---

## 2. Decision

Extend `src/virtrig/printing/` with an **optional, isolated IPP Virtual Printer & Physical Document Rendering subsystem**, backed by two proven Apache-2.0-compatible upstream technologies:

1. **Upstream IPP Server Provider — CUPS `ippeveprinter` (Apache-2.0):**
   - Managed as a tightly controlled child process by `VirtualIppPrinter` (`src/virtrig/printing/ipp.py`).
   - Always launched with **security-hardened defaults**:
     - `-n localhost` (strictly loopback `127.0.0.1` + `[::1]`, zero LAN interfaces),
     - `-r off` (DNS-SD / mDNS advertisement disabled by default),
     - `--no-web-forms` (disables interactive HTTP status forms),
     - `-p <ephemeral_or_configured_unprivileged_port>`,
     - `-d <private_0700_spool_dir>`,
     - `-P <generated_ppd>` + `-F application/pdf` (cleanly advertises configured paper sizes `A4`, `A5`, `Letter`, `Legal`, custom dimensions, duplex, color/monochrome, and resolutions without triggering the upstream CUPS `2.3.4` default-media comma bug),
     - `-c <virtrig_hook_script>` (lightweight isolated hook that records IPP job metadata atomically into a private `0700` inbox and reports simulated faults via `ippeveprinter`'s `STATE:` / `ERROR:` protocol).
   - No custom IPP wire parser or HTTP IPP server is implemented inside VirtRig.

2. **Optional Document Rendering Extra — `virtrig[printing-ipp]`:**
   ```toml
   [project.optional-dependencies]
   printing-ipp = [
       "pillow>=11.0,<14",
       "pypdfium2>=5.0,<6",
   ]
   ```
   - `pypdfium2` (`Apache-2.0` / `BSD-3-Clause`, 22 prebuilt cross-platform wheels, `0` OSV vulnerabilities) renders `application/pdf` pages offline with exact PDF `MediaBox` physical dimensions (`1 pt = 25.4 / 72 mm`) and extracts embedded text.
   - `Pillow` (`MIT-CMU`) handles `image/jpeg`, `image/png`, `text/plain`, and color/grayscale (`monochrome`) conversion.
   - A small deterministic **PWG Raster (`image/pwg-raster`, PWG 5102.4)** parser/decoder handles `RaS2` headers and PackBits RLE scanlines safely without external binaries.
   - `application/postscript` is **explicitly rejected** with an `UNSUPPORTED_FORMAT` diagnostic (never executed via Ghostscript).

3. **Process-Isolated Document Rendering (`src/virtrig/printing/document_renderer.py`):**
   - Incoming IPP documents are rendered inside a **dedicated isolated child worker process** (`python -m virtrig.printing._render_worker`) enforcing:
     - `max_job_bytes` pre-check before opening any document,
     - `max_pages_per_job` truncation/rejection with explicit diagnostic,
     - `max_pixels` per-page raster ceiling,
     - hard wall-clock `timeout=limits.max_render_seconds` (process killed cleanly on expiry),
     - stripped proxy environment variables and POSIX `RLIMIT_CPU` bounds.
   - The resulting `PrintJob` (with rendered PNG pages, original raw document bytes, IPP metadata diagnostics, physical page dimensions in mm, extracted texts, and completeness status) is stored directly into the existing **`PrintJobStore`**!

4. **Shared Media Model, Assertions, and Read-Only Inspector Reuse:**
   - Extend `MediaConfig.preset(...)` with `letter` (`215.9 × 279.4 mm`) and `legal` (`215.9 × 355.6 mm`) alongside existing `a4`, `a5`, thermal label/receipt presets, and custom sizes.
   - Reuse existing `PrintJobStore`, `PrintAssertions`, `compare_png_images`, and loopback read-only `PrintJobInspectorServer` (exposing zero engine/fault control APIs — preserving Issue #5).
   - Decouple `compare_png_images` in `testing.py` from barcode-only extras so `virtrig[printing-ipp]` works independently of `virtrig[printing]`.

---

## 3. Architecture Diagram

```
Unmodified IPP Client (ipptool / pyipp / Linux CUPS / macOS / Windows IPP Class Driver)
        │  IPP/2.0 over HTTP (ipp://localhost:<port>/ipp/print)
        ▼
[1] Upstream CUPS ippeveprinter (Apache-2.0 subprocess)
    ├── -n localhost (127.0.0.1 + [::1] only)
    ├── -r off (mDNS disabled by default)
    ├── --no-web-forms
    ├── -P <generated.ppd> (A4, A5, Letter, Legal, Custom, Color, Duplex)
    └── -c <virtrig_ipp_hook> (reads fault file -> STATE:/ERROR:, writes job JSON)
        │
        ▼  Private 0700 spool + inbox directory
[2] VirtualIppPrinter Supervisor (src/virtrig/printing/ipp.py)
    ├── Fault / Outage Control: set_unavailable() / set_status() / recover()
    └── Dispatches spooled document -> Isolated Render Worker Subprocess
        │
        ▼  Subprocess boundary (timeout, RLIMIT_CPU, max_job_bytes, max_pages, max_pixels)
[3] Document Renderer (src/virtrig/printing/document_renderer.py)
    ├── application/pdf        -> pypdfium2 (MediaBox mm, DPI PNG, text extraction)
    ├── image/jpeg, image/png  -> Pillow (orientation, monochrome, DPI metadata)
    ├── image/pwg-raster       -> PWG 5102.4 RaS2 header + PackBits decoder
    ├── text/plain             -> Pillow paginated sheet renderer
    └── application/postscript -> Rejected safely (UNSUPPORTED_FORMAT, no Ghostscript)
        │
        ▼
[4] Existing PrintJobStore (bounded FIFO jobs & bytes, safe export_job)
        ├──► Existing PrintAssertions (dimensions, text, page count, visual regression)
        └──► Existing PrintJobInspectorServer (read-only loopback preview UI)
```

---

## 4. Consequences

### Positive
- **Zero custom IPP protocol maintenance:** Inherits RFC 8010/8011 and PWG 5100.14 semantics from upstream CUPS `ippeveprinter`, including `Get-Printer-Attributes`, `Validate-Job`, `Create-Job`, `Send-Document`, `Print-Job`, `Cancel-Job`, `Get-Job-Attributes`, and `Get-Jobs`.
- **Zero core dependency bloat:** Core `pip install virtrig` keeps exactly 3 runtime dependencies (`pydantic`, `PyYAML`, `pymodbus`).
- **True process isolation for untrusted PDFs:** A malformed or pathological PDF cannot crash or hang the parent test runner.
- **Unified developer experience:** Thermal printers (ZPL/ESC/POS) and driverless office printers (IPP/PDF) share the exact same `MediaConfig`, `PrintJob`, `PrintJobStore`, `PrintAssertions`, and read-only `PrintJobInspectorServer`.

### Trade-offs & Explicit Boundaries
- **Platform dependency for `ippeveprinter`:** `ippeveprinter` is preinstalled on macOS and available via `cups-ipp-utils` on Debian/Ubuntu Linux, but is **not** available natively on Windows. `VirtualIppPrinter.check_provider()` reports clear, actionable platform diagnostics, while `PdfDocumentRenderer`, `MediaConfig`, and PPD/PWG helpers remain 100% cross-platform (Linux, macOS, Windows).
- **No PWG IPP Everywhere™ certification claimed:** VirtRig is a developer testing harness, not a certified hardware product.
- **No automatic host OS queue mutation (L2) or mDNS broadcast (L3):** Both remain strictly opt-in user responsibilities.
- **No physical printer firmware fidelity:** PDFium raster previews verify document geometry, content, color mode, and orientation, not vendor-specific printer RIP firmware quirks.
