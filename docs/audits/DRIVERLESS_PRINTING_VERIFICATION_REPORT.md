# Driverless Virtual Network Printing (IPP) — Verification, Security & Performance Report

> **Milestone:** Milestone 19 — Driverless Virtual Network Printing  
> **Verification Date:** `2026-12-11`  
> **Primary Test Host:** macOS `27.3` (`Darwin 27.3.0 arm64`, Apple Silicon), Python `3.12.13` (`uv`)  
> **Upstream Provider Verified:** Apple/OpenPrinting CUPS `v2.3.4` (`/usr/bin/ippeveprinter`, `/usr/bin/ipptool`)  
> **Optional Python Extra (`virtrig[printing-ipp]`):** `pillow==13.0.0`, `pypdfium2==5.15.2` (zero core dependency changes; `0` OSV advisories)  
> **Independent Python IPP Client Verified:** `pyipp==0.17.2` (`MIT`, `0` OSV advisories)

---

## 1. Executive Summary

VirtRig's Virtual Printing Lab has been extended with an **optional, loopback-only driverless IPP virtual printer** (`VirtualIppPrinter`) wrapping upstream Apache-2.0 **CUPS `ippeveprinter`** plus a **process-isolated physical document renderer** (`render_document_bytes`, powered by Google PDFium `pypdfium2` and `Pillow`) integrated directly into `PrintJobStore`, `PrintAssertions`, and the read-only `PrintJobInspectorServer`.

All `11 / 11` pytest test cases in `tests/test_ipp_virtual_printing.py` passed across **3 consecutive repeated runs (`33 / 33` test passes, `0` flakes, `0` orphan `ippeveprinter` processes)**, along with live verification against official CUPS `ipptool` suites (`get-printer-attributes.test`, `create-job.test`) and the independent `pyipp` Python IPP client.

VirtRig explicitly **does not** claim PWG IPP Everywhere™ certification, OS-native printer driver installation, or native Windows `ippeveprinter` hosting.

---

## 2. Operating-System & Client Compatibility Matrix

Capability levels follow VirtRig's L1 / L2 / L3 classification:
- **L1 (Explicit URI):** Client connects directly to `ipp://localhost:<port>/ipp/print` (unprivileged, loopback-only, `-r off`).
- **L2 (Standard OS Registration):** User manually registers the loopback URI in host CUPS (`lpadmin -m everywhere`) or Windows Settings (Inbox Microsoft IPP Class Driver). **Never mutated automatically by VirtRig.**
- **L3 (Automatic Discovery):** LAN mDNS / DNS-SD (`_ipp._tcp`, `_universal._sub._ipp._tcp`). **Disabled by default** (`enable_mdns=False` -> `-r off`).

| Platform / Client | Version / Package | Level | Status | Actual Verification Evidence & Boundaries |
| :--- | :--- | :---: | :--- | :--- |
| **macOS CUPS `ipptool`** | `CUPS v2.3.4` (`/usr/bin/ipptool`) | **L1** | **Verified Live** | Official `get-printer-attributes.test` (`rc=0`), `create-job.test` (`rc=0`), `Print-Job`, `Create-Job` + `Send-Document`, `Cancel-Job`, `Get-Job-Attributes`, `MEDIA_OUT` fault + recovery, `set_unavailable()` outage + recovery. |
| **Python `pyipp` Client** | `pyipp==0.17.2` (`MIT`) | **L1** | **Verified Live** | Unmodified async IPP client queried `VirtualIppPrinter.uri`, retrieved `printer-state='idle'`, `printer-uri-supported`, and live `printer-state-reasons`. |
| **macOS CUPS `ippeveprinter`** | `CUPS v2.3.4` (`/usr/bin/ippeveprinter`) | **L1** | **Verified Live** | `lsof -nP -a -p <pid> -iTCP` verified strict loopback binding (`127.0.0.1:<port>` + `[::1]:<port>` only); generated PPD avoids CUPS 2.3.4 default `na_5x7_5x7iniso_a5_148x210mm` comma defect. |
| **Linux CUPS (`cups-ipp-utils`)** | `CUPS 2.4.x` (`ubuntu-latest`) | **L1** | **Supported / CI-Ready** | `detect_ippeveprinter()` locates `/usr/sbin/ippeveprinter` and `/usr/bin/ipptool`; `PdfDocumentRenderer` and cross-platform tests run natively in GitHub Actions Linux CI (live `ippeveprinter` requires `cups-ipp-utils` installed). |
| **Linux / macOS `lpadmin` Queue** | Standard OS CUPS spooler | **L2** | **Documented (Opt-In)** | User may run `lpadmin -p virtrig-ipp -E -v ipp://localhost:<port>/ipp/print -m everywhere` manually; intentionally not executed automatically to preserve host print queues. |
| **Windows 10 / 11** | Inbox Microsoft IPP Class Driver / WPP | **L1 / L2 (Client)** / **Not Supported (Server)** | **Partial (Honest Boundary)** | `render_document_bytes()` (`pypdfium2` + `Pillow`), `MediaConfig` presets (`A4`, `A5`, `Letter`, `Legal`, custom), PPD generation, and `PrintAssertions` run natively on Windows CI. Native Windows `ippeveprinter` server binary does not exist; Windows users run the IPP server via WSL2 or Linux container. |
| **mDNS / DNS-SD Auto-Discovery** | Bonjour / Avahi (`_ipp._tcp`) | **L3** | **Disabled by Default** | Explicitly suppressed (`-r off`) unless user opts in (`enable_mdns=True`) on an isolated lab network; not tested on shared LANs. |

---

## 3. Physical Document Rendering Accuracy

All synthetic reference PDFs were generated with exact PDF `/MediaBox` dimensions (`mm * 72 / 25.4`), independently verified via `pypdfium2.PdfDocument[i].get_size()`, and rasterized inside an isolated worker subprocess (`isolate_process=True`):

| Paper Preset / Test Case | Configured Size (mm) | PDF MediaBox (pt) | Rendered Pixels (`150 DPI`) | Rendered Pixels (`300 DPI`) | Color / Mode | Text Extraction |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **A4 Portrait** (`iso_a4_210x297mm`) | `210.0 × 297.0` | `595.28 × 841.89` | `1241 × 1754` | `2481 × 3508` | `RGB` & `L` | Verified |
| **A4 Landscape** | `297.0 × 210.0` | `841.89 × 595.28` | `1754 × 1241` | `3508 × 2481` | `RGB` | Verified |
| **A5 Portrait** (`iso_a5_148x210mm`) | `148.0 × 210.0` | `419.53 × 595.28` | `874 × 1241` | `1748 × 2480` | `RGB` & `L` | Verified |
| **US Letter** (`na_letter_8.5x11in`) | `215.9 × 279.4` | `612.00 × 792.00` | `1275 × 1650` | `2550 × 3300` | `RGB` | Verified |
| **US Legal** (`na_legal_8.5x14in`) | `215.9 × 355.6` | `612.00 × 1008.00` | `1275 × 2100` | `2550 × 4200` | `RGB` | Verified |
| **Custom Sheet** (`120 × 180 mm`) | `120.0 × 180.0` | `340.16 × 510.24` | `709 × 1063` | `1417 × 2126` | `RGB` | Verified |
| **PWG Raster (`image/pwg-raster`)** | `100 × 60 px @ 150 DPI` | `RaS2` 1,796-B header | `100 × 60` | — | `RGB` (`sRGB 8`) | N/A (raster) |

- **Same-host visual determinism:** `compare_png_images()` on repeated renders returned **`MAE = 0.0`**, **`diff_pixel_ratio = 0.0`**.
- **Color vs. Monochrome fidelity:** Verified non-gray chromatic pixels in `RGB` banners and exact 8-bit grayscale (`mode == "L"`) output when `print-color-mode = monochrome` is requested over IPP.
- **Physical firmware disclaimer:** Rendered previews validate PDFium document geometry, content, orientation, and color mode; they do not emulate proprietary hardware printer RIP firmware or mechanical paper-feed tolerances.

---

## 4. Independent Interoperability Test Results

Executed live against `VirtualIppPrinter` (`ippeveprinter`, CUPS `2.3.4`) over loopback `ipp://localhost:<ephemeral>/ipp/print`:

| Scenario | Client | Result | Verified Behavior |
| :--- | :--- | :---: | :--- |
| **Capability Discovery (`Get-Printer-Attributes`)** | CUPS `ipptool` (`get-printer-attributes.test` + custom assertions) & `pyipp 0.17.2` | **PASS** | `rc=0`, zero duplicate attributes; exposes `A4`, `A5`, `Letter`, `Legal`, custom media, color/monochrome, duplex, `application/pdf`, `image/pwg-raster`. |
| **Multi-Page Document Submission (`Print-Job`)** | CUPS `ipptool` | **PASS** | 2-page and 3-page synthetic PDFs captured in `PrintJobStore`, exact pixel dimensions & per-page text extracted. |
| **Two-Step Submission (`Create-Job` + `Send-Document`)** | CUPS `ipptool` (`create-job.test` + A5 landscape monochrome test) | **PASS** | `rc=0`; `media=iso_a5_148x210mm`, `orientation-requested=landscape (4)`, `print-color-mode=monochrome`, `copies=2` applied accurately. |
| **PWG Raster Submission (`image/pwg-raster`)** | CUPS `ipptool` | **PASS** | `RaS2` PackBits raster decoded via `pwg_raster` backend with natural `100 × 60` orientation preserved. |
| **Job Cancellation (`Cancel-Job`)** | CUPS `ipptool` | **PASS** | `Create-Job` -> `Cancel-Job` -> `Get-Job-Attributes` verified `job-state == canceled (7)` and `job-state-reasons == job-canceled-by-user`. |
| **Simulated Printer Fault & Recovery (`MEDIA_OUT` -> `READY`)** | CUPS `ipptool` | **PASS** | Fault job aborted (`PRINTER_FAULT` recorded in `PrintJobStore`); `set_status(PrinterStatus.READY)` recovered cleanly on same port and completed next job. |
| **Printer Outage & Reconnection (`set_unavailable`)** | `socket` + CUPS `ipptool` | **PASS** | `set_unavailable(True)` produced real TCP `ConnectionRefusedError` and `ipptool` failure; `set_unavailable(False)` restored exact same port & URI. |
| **Read-Only Inspector Integration** | `urllib` (no proxy) -> `PrintJobInspectorServer` | **PASS** | `/jobs.json`, `/jobs/<id>/page/0.png`, and `/jobs/<id>/raw` served cleanly over `127.0.0.1` with zero Issue #5 overlap. |
| **Repeated Reliability & Cleanup** | `pytest` (`3 × 11` tests) + `pgrep` | **PASS** | `33 / 33` passes (`6.8s`–`9.5s` per run), `0` flakes, `0` orphan `ippeveprinter` processes, private `0o700` temp dirs removed. |

---

## 5. Security Verification & Performance Benchmarks

### Security Audit Checklist

| Control | Verification Result |
| :--- | :--- |
| **Loopback-only binding (`-n localhost`)** | Verified via `lsof -nP -a -p <pid> -iTCP`: listens strictly on `127.0.0.1:<port>` and `[::1]:<port>` (zero `*:*` or LAN interfaces). `IppPrinterConfig(host="0.0.0.0")` rejected by Pydantic validation. |
| **No automatic LAN mDNS exposure** | `enable_mdns=False` by default passes `-r off` and `--no-web-forms` to `ippeveprinter`. |
| **Unprivileged ports & safe naming** | `port < 1024` rejected; `printer_name` strictly validated against `^[A-Za-z0-9._ -]{1,64}$`; hook paths quoted with `shlex.quote`. |
| **Process-isolated untrusted PDF rendering** | Default `isolate_process=True` runs PDFium inside `python -m virtrig.printing._render_worker` with wall-clock `timeout=max_render_seconds`, stripped proxy env vars, and POSIX `RLIMIT_CPU`. Malformed PDFs return `PDF_LOAD_ERROR` without affecting the parent process. |
| **Size, page, and pixel caps** | Verified unit & integration rejection of `max_job_bytes` (`MAX_JOB_BYTES_EXCEEDED`), `max_pages_per_job` (`PARTIAL` + `PAGE_LIMIT_EXCEEDED`), and `max_pixels` (`MAX_PIXELS_EXCEEDED`). |
| **No PostScript / arbitrary code execution** | `application/postscript` rejected safely (`UNSUPPORTED_FORMAT`); Ghostscript is never invoked. |
| **Private temporary storage & path safety** | Per-printer spool/inbox directories created with mode `0o700`, envelope reader verifies `spool_path.parent == spool_dir.resolve()`, and `stop()` removes the directory cleanly. |
| **Dependency vulnerabilities & licenses** | `pypdfium2==5.15.2` (`Apache-2.0`/`BSD-3-Clause`, `0` OSV CVEs), `pillow==13.0.0` (`MIT-CMU`, `0` OSV CVEs); VirtRig core runtime deps unchanged (`3` packages). |

### Rendering Performance & Memory Benchmark

Measured on Apple Silicon (`arm64`, Python `3.12.13`) using the synthetic 3-page A4 ERP dispatch packet (`examples/printing/reference_docs/erp_dispatch_packet_3page.pdf`, 2× A4 portrait + 1× A4 landscape):

| Workload | Resolution | Execution Mode | Median Duration | Output Size / Peak Python Heap |
| :--- | :---: | :--- | :---: | :--- |
| 3-page A4 PDF | `150 DPI` | In-process (`pypdfium2`) | **`44.7 ms`** (`~14.9 ms/page`) | `1241 × 1754 px` / `13.47 MiB` peak Python heap |
| 3-page A4 PDF | `300 DPI` | In-process (`pypdfium2`) | **`201.5 ms`** (`~67.2 ms/page`) | `2481 × 3508 px` per page |
| 3-page A4 PDF | `150 DPI` | **Isolated subprocess** (default for IPP) | **`397.2 ms`** | Includes child process launch, PDFium load, 3-page PNG render, & IPC teardown |

---

## 6. Synthetic Reference Artifacts

- **Synthetic 3-Page Reference PDF:** [`examples/printing/reference_docs/erp_dispatch_packet_3page.pdf`](../../examples/printing/reference_docs/erp_dispatch_packet_3page.pdf)
- **Runnable IPP Workflow Script:** [`examples/printing/ipp_document_workflow.py`](../../examples/printing/ipp_document_workflow.py)
- **Portal Preview PNGs:**
  - `docs/portal/assets/printing/ipp_a4_invoice_page1_150dpi.png` (`1241 × 1754 px`, color RGB)
  - `docs/portal/assets/printing/ipp_a4_landscape_qa_page3_150dpi.png` (`1754 × 1241 px`, landscape RGB)
  - `docs/portal/assets/printing/ipp_a4_invoice_mono_150dpi.png` (`1241 × 1754 px`, monochrome `L`)
