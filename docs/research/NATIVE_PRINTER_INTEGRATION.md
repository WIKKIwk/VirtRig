# Native Printer Discovery & Operating-System Integration Research

> **Status:** Primary-source research completed for Milestone 21 (`2026-12-11`)  
> **Scope:** Linux CUPS driverless queues (`lpadmin -m everywhere`, `cups-filters` / `pdftopdf`), macOS CUPS & Bonjour/AirPrint, Windows Microsoft IPP Class Driver & Windows Protected Print (WPP), IPP Everywhere (`PWG 5100.14`), Mopria, DNS-SD/mDNS (`Avahi`, `mDNSResponder`), `ippeveprinter`, and `PAPPL` / OpenPrinting Printer Applications.

---

## 1. Objective & Non-Reinvention Principle

Milestone 19 enabled **L1** driverless printing where IPP-aware clients (`ipptool`, `pyipp`, IPP SDKs) submit documents directly to `ipp://localhost:<port>/ipp/print`. Milestone 21 investigates **transparent operating-system integration** so ordinary applications (`lp`, `lpr`, ERP/POS report engines, desktop viewers, office suites) can print through standard OS printer queues and discovery facilities without VirtRig-specific imports or custom printer drivers.

VirtRig reuses established OS printing stacks (Linux CUPS, macOS CUPS, Windows Inbox Microsoft IPP Class Driver) and upstream Apache-2.0 **CUPS `ippeveprinter`** rather than writing custom OS printer drivers or kernel/spooler extensions.

---

## 2. Three-Level Native Printer Capability Maturity Model

Consistent with VirtRig's Virtual Hardware Hub capability taxonomy, OS printing integration is classified into three explicit levels. **L2 or L3 compatibility is never inferred from L1 success.**

| Level | Name | Operational Definition | Security & Privilege Boundary |
| :---: | :--- | :--- | :--- |
| **L1** | **Direct Endpoint** | Unmodified IPP clients connect via explicit URI (`ipp://localhost:<port>/ipp/print`). | 100% unprivileged, loopback-only (`127.0.0.1` + `[::1]`), mDNS disabled (`-r off`). |
| **L2** | **Native OS Printer Registration** | Operating system recognizes the virtual printer as a configured driverless queue (`lpadmin -m everywhere` on Linux/macOS; `Microsoft IPP Class Driver` on Windows), allowing standard OS print APIs and CLI tools (`lp`, `lpr`, print dialogs) to submit jobs without knowing VirtRig exists. | Requires queue-management permission (`lpadmin` group on Linux, `_lpadmin` on macOS, Administrator on Windows). Must **never** mutate existing queues or default printer; temporary queues must be cleanly removed on teardown. |
| **L3** | **Automatic Discovery** | Operating system discovers the virtual printer automatically via DNS-SD / mDNS (`_ipp._tcp`, `_universal._sub._ipp._tcp` via Avahi or Bonjour) without manually entering the URI. | **Disabled by default** (`enable_mdns=False`, `allow_network_discovery=False`). Opt-in only on controlled/disposable networks to prevent leaking test printers onto corporate or public LANs. |

---

## 3. Platform Architecture Analysis

### 3.1 Linux — CUPS Driverless Queues & Avahi

- **Driverless Queue Registration (`lpadmin -m everywhere`):** Modern CUPS (`2.2+`, Ubuntu 24.04 ships CUPS `2.4.7`) dynamically queries `Get-Printer-Attributes` from `ipp://localhost:<port>/ipp/print` and generates an internal PPD automatically without vendor drivers.
- **OS Filter Pipeline Transformations (`cups-filters` / `pdftopdf`):**
  - When a user runs `lp -d <queue> -o media=iso_a4_210x297mm -o print-color-mode=monochrome -n 2 file.pdf`, CUPS runs `pdftopdf` (backed by QPDF) to apply page scaling, rotation, N-up, or copy-handling before streaming `application/pdf` (or `image/pwg-raster` if negotiated) to `ippeveprinter`.
  - Crucially, CUPS may either pass `copies` as an IPP job attribute **or** collate copies inside the PDF stream depending on `copies-supported` advertised by the printer. Independent document verification must inspect both IPP job metadata and rendered page output.
- **Discovery (`avahi-daemon` + `ippfind`):** `ippeveprinter` registers `_ipp._tcp` (and subtype `_print._sub._ipp._tcp`) via `libavahi-client` when `-r` is not `off`. Stopping `ippeveprinter` immediately withdraws the Avahi registration.

### 3.2 macOS — Native CUPS, Bonjour & AirPrint

- **Native CUPS Stack:** macOS ships inbox CUPS (`/usr/bin/ippeveprinter`, `/usr/bin/ipptool`, `/usr/bin/ippfind`, `/usr/sbin/lpadmin`, `/usr/bin/lp`, `/usr/bin/lpr`, `/usr/bin/cancel`) and runs `cupsd` via `launchd`.
- **L2 Driverless Queue Registration:** `lpadmin -p <name> -E -v ipp://localhost:<port>/ipp/print -m everywhere` creates a native macOS CUPS queue backed by Apple's `cgpdftopdf` / CoreGraphics filter pipeline, making the queue visible to both CLI (`lp`/`lpr`) and standard macOS print subsystems without third-party drivers.
- **AirPrint vs. IPP Everywhere Distinction:**
  - macOS/iOS AirPrint discovery filters specifically for the **`_universal._sub._ipp._tcp`** DNS-SD subtype and TXT record keys (`txtvers=1`, `qtotal=1`, `rp=ipp/print`, `pdl=application/pdf,image/urf,image/pwg-raster`, `URF=...`, `UUID=...`).
  - `ippeveprinter` supports `-r _print,_universal`, but **protocol compatibility is strictly distinct from official Apple AirPrint™ or PWG IPP Everywhere™ certification**, which VirtRig never claims.
- **mDNS Scope Warning:** On macOS, `ippeveprinter` registers via `mDNSResponder` across active interfaces when `-r` is enabled; therefore VirtRig requires **dual opt-in** (`enable_mdns=True` **and** `allow_network_discovery=True`) and keeps `-r off` by default.

### 3.3 Windows — Microsoft IPP Class Driver & Windows Protected Print (WPP)

- **Server Boundary:** CUPS `ippeveprinter` is a POSIX binary and is **not** available natively on Windows. VirtRig never claims native Windows IPP server hosting. Windows developers run `VirtualIppPrinter` inside WSL2 or a Linux container.
- **Client L1/L2 via Inbox Microsoft IPP Class Driver:**
  - Windows 10 and Windows 11 include the signed inbox **Microsoft IPP Class Driver** (no unsigned driver installation, 100% compatible with Secure Boot and HVCI).
  - Under **Windows 11 24H2 Windows Protected Print (WPP)**, Microsoft disables legacy third-party V3/V4 drivers entirely in favor of the inbox IPP Class Driver.
  - Registration via elevated PowerShell (when connecting to a Linux/WSL2-hosted VirtRig IPP URI):
    ```powershell
    Add-Printer -Name "VirtRig_IPP" `
      -DriverName "Microsoft IPP Class Driver" `
      -PortName "http://<linux-or-wsl-host>:<port>/ipp/print"
    ```
  - Clean removal:
    ```powershell
    Remove-Printer -Name "VirtRig_IPP"
    ```
  - **Mopria & WPP Caveat:** Microsoft's WPP guidance targets Mopria-certified printers and prefers `ipps://` with trusted certificates; direct HTTP IPP registration against a local Linux/WSL2 `ippeveprinter` requires independent live Windows 11 verification (tracked honestly as **Documented / Unverified Live** and staged as a community task in Draft 24).

### 3.4 Upstream Ecosystem Alternatives (`PAPPL` & OpenPrinting Printer Applications)

| Upstream Technology | License | Role in OS Integration | Relationship to VirtRig |
| :--- | :---: | :--- | :--- |
| **CUPS `ippeveprinter`** | Apache-2.0 | Lightweight standalone IPP Everywhere test server | **Used by VirtRig `VirtualIppPrinter`** (zero custom IPP stack). |
| **PWG `ippsample` (`ippserver`)** | Apache-2.0 | Reference PWG IPP System Service | Documented reference alternative for advanced multi-printer IPP System Service simulation. |
| **PAPPL (`michaelrsweet/pappl`)** | Apache-2.0 | Production C framework powering CUPS 3.0 Printer Applications | Recommended upstream path for building native compiled Printer Applications; out of scope to bundle in Python wheels. |
| **LPrint (`michaelrsweet/lprint`)** | Apache-2.0 | PAPPL-based thermal label Printer Application (ZPL/EPL2/TSPL) | Complementary external OS tool; VirtRig provides self-contained Python `virtrig[printing]` for offline rendering & assertions. |

---

## 4. Safe Discovery & Queue Lifecycle Design

To protect developer workstations and corporate networks:
1. **Default behavior:** `host="localhost"`, `enable_mdns=False`, `allow_network_discovery=False` -> `ippeveprinter -n localhost -r off --no-web-forms`.
2. **Dual Opt-In for L3 Discovery:** Enabling mDNS requires both `enable_mdns=True` and `allow_network_discovery=True` plus strict subtype regex validation (`^_[a-z0-9-]{1,31}$`). Shutting down `VirtualIppPrinter` terminates `ippeveprinter`, immediately withdrawing the advertised DNS-SD record.
3. **Safe Temporary L2 Queue Manager (`CupsQueueManager`):**
   - Strictly refuses to overwrite any pre-existing CUPS queue (`FileExistsError`).
   - Never alters the OS default printer (`lpadmin -d` is never invoked).
   - Accepts only loopback IPP URIs on unprivileged ports (`>= 1024`) and alphanumeric queue names (`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`).
   - Cancels pending jobs (`cancel -a`), deletes the temporary queue (`lpadmin -x`), and asserts original queue list and default destination are restored on `__exit__`.
   - Automated tests requiring `lpadmin` or `avahi-daemon` are strictly gated behind explicit environment opt-ins (`VIRTRIG_ALLOW_DISPOSABLE_CUPS_L2=1`, `VIRTRIG_ALLOW_DISPOSABLE_MDNS_L3=1`) so local `pytest` runs never touch host OS print settings.
