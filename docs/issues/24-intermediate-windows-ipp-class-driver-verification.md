# Verify Windows 10/11 Microsoft IPP Class Driver & WPP Compatibility with Linux/WSL2-Hosted VirtRig IPP

**Difficulty:** Intermediate  
**Target Expertise:** Windows 10/11 Printing, PowerShell, WSL2 / Docker, IPP  
**Recommended GitHub Labels:** `help wanted`, `testing`, `documentation`, `windows`, `printing`

---

## Actual Developer Problem
VirtRig's `VirtualIppPrinter` wraps upstream POSIX CUPS `ippeveprinter` (verified live at L1/L2 on Linux and macOS), while Windows users rely on the inbox **Microsoft IPP Class Driver** (and Windows 11 24H2 **Windows Protected Print**). Windows developers need verified, reproducible evidence showing whether unmodified Windows applications (Notepad, Edge PDF viewer, PowerShell `Out-Printer`) can register and print to a WSL2- or Linux-container-hosted VirtRig `VirtualIppPrinter` without installing unsigned drivers or weakening OS security.

## Relevant Files and Architecture
- `src/virtrig/printing/ipp.py` — `VirtualIppPrinter`, `IppPrinterConfig`.
- `src/virtrig/printing/os_integration.py` — `format_os_registration_instructions()`.
- `docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md` — Platform L1/L2/L3 matrix.
- `docs/portal/hardware-hub/virtual-printing-lab.md` — Native OS printing instructions.

## Security Boundaries
- Do **not** install unsigned drivers.
- Do **not** disable Secure Boot, HVCI, Windows Defender, or Windows Firewall globally.
- Keep `VirtualIppPrinter` bound to local/WSL2 host-only interfaces (no public LAN exposure).

## Acceptance Criteria
1. Run `VirtualIppPrinter` inside WSL2 or a local Linux container and test registering its IPP URI on Windows 10/11 using the inbox **Microsoft IPP Class Driver** (`Add-Printer` / Settings UI).
2. Document actual results for: capability detection (A4/Letter/Color/Duplex), document submission (multi-page PDF & text), job status/cancellation, fault recovery, and clean queue removal (`Remove-Printer`).
3. Verify behavior under both standard Windows 11 and (if available) Windows 11 24H2 Windows Protected Print (WPP), recording any blockers honestly.
4. Update `docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md` and `docs/portal/hardware-hub/virtual-printing-lab.md` with exact tested Windows build numbers, commands, and verified outputs.
