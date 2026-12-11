# Native Operating-System Printing Compatibility & Verification Report

> **Milestone:** Milestone 21 — Native Printer Discovery & OS Integration  
> **Verification Date:** `2026-12-11`  
> **Verified CI Run (`16/16` PASS):** [`#48712669512`](https://github.com/WIKKIwk/VirtRig/actions/runs/48712669512) (commit `ce8c7e1`)  
> **Published Baseline:** `v0.6.0` (stable), `v0.7.0-rc.1` (`0.7.0rc1` pre-release)  
> **Development Features Verified on `main`:** `CupsQueueManager`, `detect_os_printing_capabilities()`, `virtrig printing doctor|ipp`, dual opt-in mDNS discovery gate (`enable_mdns` + `allow_network_discovery`), exact floating-point PPD media dimensions (`ce8c7e1`).

---

## 1. Executive Summary

VirtRig's driverless IPP virtual printer (`VirtualIppPrinter` wrapping upstream Apache-2.0 CUPS `ippeveprinter`) was independently verified across **disposable ephemeral Linux (`ubuntu-latest`) and macOS (`macos-latest`) CI environments** using unmodified operating-system printing tools (`lpadmin -m everywhere`, `lpoptions`, `lpstat`, `lp`, `lpr`, `cancel`, `ippfind`, `avahi-daemon`) without modifying maintainer workstations, installing custom/unsigned printer drivers, or weakening OS security.

Key interoperability finding fixed during Milestone 21:
- **macOS CUPS `Validate-Job` `media-col` precision defect (`ce8c7e1`):** Rounding PPD `*PaperDimension` to integer points (`595 × 842 pt` -> `20990 × 29704` hundredths-mm) caused macOS CUPS's `ipp` backend `Validate-Job` to reject exact ISO A4 `media-col` (`21000 × 29700`) with `client-error-attributes-or-values-not-supported`. Emitting exact 2-decimal floating-point PPD points (`595.28 × 841.89 pt` -> `21000 × 29700`, `419.53 × 595.28 pt` -> `14800 × 21000`, `612.00 × 792.00 pt` -> `21590 × 27940`, `612.00 × 1008.00 pt` -> `21590 × 35560`) resolved the rejection completely and made **disposable macOS CUPS L2 pass 100% end-to-end**.

---

## 2. Verified L1 / L2 / L3 Operating-System Compatibility Matrix

Each platform is assigned **only the highest level independently demonstrated**. L2 or L3 is never inferred from L1.

| Platform | Highest Verified Level | L1 (Explicit IPP URI) | L2 (Native OS Queue) | L3 (Automatic Discovery) | Honest Boundaries & Evidence |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Linux (`Ubuntu 24.04` / CUPS `2.4` + Avahi)** | **L3** *(disposable CI)* | **Verified Live** (`ipptool`, `pyipp`, `virtrig printing ipp`) | **Verified Live** (`lpadmin -m everywhere`, `lpoptions -l`, `lp`, `lpr`, `lpstat`, `cancel`, `lpadmin -x`, CI [`#48712669512`](https://github.com/WIKKIwk/VirtRig/actions/runs/48712669512)) | **Verified Live** *(opt-in disposable CI: `avahi-daemon` + `ippfind` discovery & clean withdrawal)* | Requires `cups`, `cups-bsd` (for `lpr`), `cups-client`, `cups-ipp-utils`, `avahi-daemon` (for opt-in L3). L3 disabled by default (`-r off`). |
| **macOS (`macos-latest` CUPS)** | **L2** *(disposable CI)* | **Verified Live** (`ipptool`, `pyipp`, `virtrig printing ipp`) | **Verified Live** (`lpadmin -m everywhere`, `lpoptions -l`, `lp`, `lpr`, `lpstat`, `cancel`, `lpadmin -x`, CI [`#48712669512`](https://github.com/WIKKIwk/VirtRig/actions/runs/48712669512)) | **Not Verified Live** *(disabled by default to avoid LAN Bonjour broadcast)* | CLI/CUPS L2 verified on disposable GitHub-hosted macOS runner (`ce8c7e1`). Interactive macOS GUI print dialog workflows and AirPrint certification are **not claimed**. Maintainer workstation queues untouched. |
| **Windows (`10` / `11`)** | **Renderer Only** *(Server N/A; Client L1/L2 Unverified)* | Documented (connect Windows client to Linux/WSL2 IPP URI) | **Unverified Live** *(PowerShell `Add-Printer -DriverName "Microsoft IPP Class Driver"` instructions provided)* | **Unverified Live** | Offline PDF/PWG Raster/ZPL/ESC-POS rendering (`virtrig[printing]` & `virtrig[printing-ipp]`) and `virtrig printing doctor` verified live on Windows CI (`#48712669512`). Native Windows `ippeveprinter` server is **not supported**; live Windows client verification staged in Draft 24. |

---

## 3. End-to-End OS Printing Pipeline Verification (`tests/test_native_os_printing.py`)

Executed live through unmodified OS CUPS queues on both **Ubuntu Linux** and **macOS** in CI Run [`#48712669512`](https://github.com/WIKKIwk/VirtRig/actions/runs/48712669512):

| Scenario | OS Command / Pipeline | Result (Linux & macOS) | Verified Behavior & OS Pipeline Notes |
| :--- | :--- | :---: | :--- |
| **Driverless Queue Registration** | `lpadmin -p <q> -E -v ipp://localhost:<port>/ipp/print -m everywhere` + `cupsenable`/`cupsaccept` | **PASS** | CUPS dynamically queried `Get-Printer-Attributes` with zero third-party drivers. Refuses overwriting pre-existing queues; never changes default destination. |
| **Capability Detection** | `lpoptions -p <q> -l` & `lpstat -p <q>` | **PASS** | Verified driverless `PageSize` / media options (`A4`, `A5`, `Letter`, `Legal`) and idle enabled queue status. |
| **Multi-Page Invoice (`A4 Portrait + A4 Landscape`)** | `lp -d <q> -o media=iso_a4_210x297mm os_invoice_2page.pdf` | **PASS** | Both pages received through OS filter pipeline (`pdftopdf` on Linux / CoreGraphics on macOS), rendered at 150 DPI, `RenderCompleteness.COMPLETE`, `page_count == 2`. |
| **Embedded Barcode + QR Code + Monochrome + 2 Copies** | `lp -d <q> -n 2 -o media=iso_a4_210x297mm -o print-color-mode=monochrome os_barcode_qr.pdf` | **PASS** | Code 128 (`OS-L2-128`) and QR Code (`VIRTRIG\|OS-L2\|VERIFIED`) independently decoded via `zxing-cpp` **after** passing through the full OS CUPS filter pipeline. |
| **US Letter via `lpr`** | `lpr -P <q> -#1 -o media=na_letter_8.5x11in os_letter.pdf` | **PASS** | Unmodified BSD `lpr` submitted Letter PDF cleanly (`cups-bsd` on Linux, inbox `lpr` on macOS). |
| **Held Job Cancellation** | `lp -d <q> -H hold ...` + `cancel <job_id>` | **PASS** | Held OS print job canceled cleanly via unmodified `cancel`. |
| **Fault Injection & Recovery** | `printer.set_status(PrinterStatus.MEDIA_OUT)` -> `lp` -> `set_status(READY)` -> `lp` | **PASS** | Fault job recorded `RenderCompleteness.FAILED`; recovery job completed cleanly on the same OS queue without re-registration. |
| **Read-Only Inspector Verification** | `PrintJobInspectorServer` (`/jobs.json`) | **PASS** | All `>= 5` OS-submitted jobs visible over loopback `127.0.0.1` with zero Issue #5 Control API overlap. |
| **Clean Queue Removal & Restoration** | `cancel -a <q>` + `lpadmin -x <q>` | **PASS** | Temporary queue removed cleanly; post-test `lpstat -p` and `lpstat -d` asserted identical to pre-test host state. |
| **Controlled L3 mDNS Discovery & Withdrawal** | `enable_mdns=True, allow_network_discovery=True` + `ippfind` | **PASS (Linux CI)** | Service discovered automatically via Avahi/`ippfind` without entering URI; confirmed disappeared after `VirtualIppPrinter.stop()`. |

### Observed OS Pipeline Transformations
1. **PDF Normalization (`pdftopdf` on Linux, `cgpdftopdf` on macOS):** CUPS processes submitted PDFs through its page-management filter before transmitting over IPP, normalizing media boxes, rotation, and copy collation according to the printer's advertised capabilities.
2. **Exact `media-col` Matching on macOS CUPS:** macOS's `ipp` backend validates exact hundredths-of-a-millimeter `media-col` dimensions (`21000 × 29700` for A4) via `Validate-Job`, which required exact 2-decimal floating-point PPD geometry (`ce8c7e1`).
3. **Copy Handling:** Depending on OS CUPS version and `copies-supported`, CUPS may transmit `copies=2` as an IPP attribute or unroll copies in the PDF stream.

---

## 4. Security & Cleanup Audit

- **Default Isolation Preserved:** `VirtualIppPrinter` defaults to `host="localhost"`, `enable_mdns=False`, `allow_network_discovery=False`, `-r off`, `--no-web-forms`, and `isolate_render_process=True`.
- **Dual Opt-In Discovery Guardrail:** `IppPrinterConfig(enable_mdns=True)` without `allow_network_discovery=True` raises a Pydantic `ValidationError`.
- **Queue Safety Guardrails:** `CupsQueueManager` validates strict alphanumeric queue names (`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`), rejects non-loopback or privileged-port URIs, refuses to overwrite any pre-existing queue (`FileExistsError`), never invokes `sudo` or `lpadmin -d`, and asserts full queue cleanup on exit.
- **No Workstation Mutations:** Disposable L2 and L3 tests are gated behind `VIRTRIG_ALLOW_DISPOSABLE_CUPS_L2=1` and `VIRTRIG_ALLOW_DISPOSABLE_MDNS_L3=1` so ordinary `pytest` invocations never touch developer or maintainer OS printers.
- **Sandbox Honesty:** Subprocess isolation (`_render_worker`) remains crash/resource/DoS containment, not a complete OS kernel security sandbox.

---

## 5. Synthetic Sample Output Artifacts

- **Synthetic OS-Pipeline Barcode & QR Invoice PDF:** [`examples/printing/reference_docs/os_invoice_barcode_qr.pdf`](../../examples/printing/reference_docs/os_invoice_barcode_qr.pdf)
- **Verified Rendered Preview (`1241 × 1754 px @ 150 DPI`, Code 128 + QR decoded via `zxing-cpp`):** `docs/portal/assets/printing/ipp_os_invoice_barcode_qr_150dpi.png`
