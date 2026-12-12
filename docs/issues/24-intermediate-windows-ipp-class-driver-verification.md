# Draft Issue 24: Verify Windows 10/11 Microsoft IPP Class Driver & WPP Compatibility with Linux/WSL2-Hosted VirtRig IPP

> **Status:** Local draft — publication-ready, awaiting maintainer approval before opening remotely on GitHub.

**Difficulty:** Intermediate  
**Target Expertise:** Windows 10/11 Printing, PowerShell, WSL2 / Docker, IPP  
**Recommended GitHub Labels:** `help wanted`, `testing`, `documentation`, `windows`, `printing`

---

## Problem Statement

VirtRig's `VirtualIppPrinter` wraps upstream Apache-2.0 POSIX CUPS `ippeveprinter` and is verified live at **L1/L2 on Linux and macOS** (plus **L3 on Linux** via Avahi in CI `#48712669512`). Because `ippeveprinter` is POSIX-native, Windows 10/11 developers rely on the inbox **Microsoft IPP Class Driver** (and Windows 11 24H2 **Windows Protected Print / WPP**) to connect to a VirtRig `VirtualIppPrinter` hosted in WSL2 or a local Linux container.

Today, that Windows L1/L2 client path is documented only as an unverified recipe (`docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md`). Windows developers need independently verified, reproducible evidence covering registration, capability detection, actual app printing, fault/recovery behavior, and clean removal—without installing unsigned drivers or disabling OS security protections.

## Verified Upstream References

- **Microsoft Learn — IPP Class Driver & Windows Protected Print (WPP):** <https://learn.microsoft.com/en-us/windows-hardware/drivers/print/ipp-inbox-class-driver>
- **PWG IPP Everywhere (`PWG 5100.14`):** <https://ftp.pwg.org/pub/pwg/candidates/cs-ippeve11-20200515-5100.14.pdf>
- **VirtRig Relevant Files:**
  - `src/virtrig/printing/ipp.py` (`VirtualIppPrinter`, `IppPrinterConfig`)
  - `src/virtrig/printing/os_integration.py` (`format_os_registration_instructions()`)
  - `docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md`
  - `docs/portal/hardware-hub/virtual-printing-lab.md`

## Implementation Boundaries & Non-Goals

- **In scope:** Reproducible verification on Windows 10/11 (standard and, if available, Windows 11 24H2 WPP) printing to a WSL2- or local Linux-container-hosted `VirtualIppPrinter`, recording exact Windows build numbers, PowerShell commands, captured outputs, OS pipeline transformations (PDF vs. PWG Raster), and updating documentation with verified evidence.
- **Non-goals:** Do **not** claim native Windows `ippeveprinter` server support; do **not** bundle or install unsigned kernel drivers; do **not** weaken Secure Boot, HVCI, Windows Defender, or Windows Firewall.

## Reproduction & Verification Workflow

1. Inside WSL2 (Ubuntu) or a local Linux container, install `cups-ipp-utils` and `virtrig[printing-ipp]` and start `virtrig printing ipp --name "VirtRig-WinTest" --media a4 --inspector`.
2. From Windows PowerShell (inbox Microsoft IPP Class Driver only):
   ```powershell
   Add-Printer -Name "VirtRig_IPP" -DriverName "Microsoft IPP Class Driver" -PortName "http://localhost:<port>/ipp/print"
   Get-PrinterProperty -PrinterName "VirtRig_IPP"
   ```
3. Submit synthetic multi-page PDF / text jobs from unmodified Windows apps (e.g., PowerShell `Out-Printer`, Notepad, or Edge Print dialog) and inspect rendered PNGs + `zxing-cpp` barcode decodes in VirtRig's Print Job Inspector.
4. Inject `PrinterStatus.MEDIA_OUT`, verify Windows queue error reporting, restore `READY`, confirm recovery, and cleanly remove the queue:
   ```powershell
   Remove-Printer -Name "VirtRig_IPP"
   ```

## Measurable Acceptance Criteria

1. Document exact Windows OS version/build, WSL2/container version, CUPS `ippeveprinter` version, and exact PowerShell registration/cleanup commands.
2. Record actual results (PASS, FAIL, or concrete blocker) for: capability detection (`A4`/`Letter`/Color/Duplex), document submission (multi-page PDF & plain text), document wire format chosen by Windows (PDF vs. PWG Raster), job status/cancellation, `MEDIA_OUT` fault/recovery, and clean `Remove-Printer` restoration.
3. Verify behavior under Windows 11 24H2 WPP if available (or state explicitly if untested).
4. Update `docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md` and `docs/portal/hardware-hub/virtual-printing-lab.md` cleanly, passing strict docs build verification.

## Testing Instructions

```bash
uv sync --dev --extra printing --extra printing-ipp --group docs
uv run pytest tests/test_ipp_virtual_printing.py tests/test_native_os_printing.py -v
uv run zensical build --clean --strict
uv run python scripts/verify_docs_site.py
```

## Security & Privilege Restrictions

- Never install unsigned or test-signed printer drivers.
- Never disable Secure Boot, HVCI, or Windows Firewall globally.
- Keep `VirtualIppPrinter` bound strictly to localhost / host-only WSL2 interfaces (never expose to public LANs).
