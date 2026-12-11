# Driverless Network Printing Ecosystem & Upstream Provider Research

> **Status:** Primary-source research completed for Milestone 19 (`2026-12-11`)  
> **Scope:** Internet Printing Protocol (IPP), IPP Everywhere, CUPS, PWG `ippsample` / `ippeveprinter`, PAPPL, OpenPrinting Printer Applications, PDF & PWG Raster document processing, DNS-SD / mDNS discovery, and OS driverless printing compatibility.

---

## 1. Purpose & Non-Reinvention Principle

Milestone 17 introduced VirtRig's optional **Virtual Printing Lab** (`virtrig[printing]`) for raw-TCP/serial industrial thermal printing (**ZPL II** and **Epson ESC/POS**). Office, ERP, document-management, and cross-platform desktop/mobile printing, however, increasingly relies on **driverless network printing** over **IPP (Internet Printing Protocol)**.

VirtRig must **not** reinvent mature IPP wire parsers, HTTP/1.1 chunked IPP servers, or OS printer drivers when actively maintained, Apache-2.0-licensed upstream reference implementations already exist. This document audits the specifications, upstream projects, document formats, OS compatibility layers, and security boundaries needed to integrate driverless virtual printing cleanly into VirtRig.

---

## 2. Protocol & Format Separation

Driverless network printing separates five distinct layers that must not be conflated:

| Layer | Standard / Technology | Role |
| :--- | :--- | :--- |
| **Discovery** | DNS-SD over mDNS (RFC 6762 / RFC 6763), `_ipp._tcp`, `_ipps._tcp`, `_universal._sub._ipp._tcp` | Optional zero-configuration LAN advertisement (disabled by default in VirtRig for security). |
| **Transport** | HTTP/1.1 or HTTPS over TCP (default port `631`, unprivileged ephemeral loopback port in tests) | Carries IPP request/response framing (`application/ipp`). |
| **Job & Capability Protocol** | **IPP 1.1** (RFC 8010 / RFC 8011), **IPP 2.0/2.1** (PWG 5100.12), **IPP Everywhere** (PWG 5100.14) | Capability discovery (`Get-Printer-Attributes`), job lifecycle (`Validate-Job`, `Create-Job`, `Send-Document`, `Print-Job`, `Cancel-Job`, `Get-Job-Attributes`, `Get-Jobs`), media selection (`media`, `media-col`), and status reporting (`printer-state`, `printer-state-reasons`). |
| **Page / Document Formats** | **PDF** (`application/pdf`), **PWG Raster** (`image/pwg-raster`, PWG 5102.4), **Apple Raster** (`image/urf`), **JPEG** (`image/jpeg`), **PNG** (`image/png`), **Plain Text** (`text/plain`) | Printable page content carried inside `Print-Job` / `Send-Document` payloads. |
| **Rasterization & Verification** | Google **PDFium** (`pypdfium2`), **Pillow**, PWG Raster header/PackBits decoder | Converts received document payloads into exact-DPI physical page bitmaps for visual inspection and automated assertions. |

### Key Technical Notes

1. **IPP Everywhere (PWG 5100.14)** requires supporting IPP 2.0 operations, `image/pwg-raster` (PWG 5102.4), `image/jpeg`, and (for printers with sufficient resources) `application/pdf`, plus standardized `media` / `media-col` keywords (`iso_a4_210x297mm`, `iso_a5_148x210mm`, `na_letter_8.5x11in`, `na_legal_8.5x14in`, `custom_*`).
2. **No Certification Claims:** Wrapping an upstream IPP Everywhere server such as `ippeveprinter` enables realistic developer testing, but VirtRig does **not** claim official PWG IPP Everywhere™ self-certification, Apple AirPrint™ certification, or Mopria™ certification.
3. **PWG Raster (PWG 5102.4)** uses a deterministic big-endian binary format (`RaS2` 4-byte sync word, followed by 1,796-byte page headers containing `HWResolution`, `cupsWidth`, `cupsHeight`, `cupsBitsPerColor`, `cupsBitsPerPixel`, `cupsColorSpace`, and PackBits RLE scanlines). Unlike PostScript, parsing PWG Raster executes zero Turing-complete code.
4. **PostScript (`application/postscript`) Risk:** PostScript is a Turing-complete stack language historically associated with interpreter RCE/DoS CVEs (e.g., Ghostscript sandbox escapes). VirtRig explicitly refuses to execute PostScript payloads without an external sandboxed filter and reports an explicit diagnostic instead.

---

## 3. Upstream Provider Comparison Matrix

Verified against live GitHub and PyPI metadata on `2026-12-11`:

| Provider / Project | Category | License | Maintenance Status (Live) | Platforms | Runtime Dependencies | Document Formats | Security & Isolation | Integration Complexity | Verdict for VirtRig |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **CUPS `ippeveprinter`** (`OpenPrinting/cups` & macOS inbox CUPS) | Upstream IPP Everywhere virtual printer server | **Apache-2.0** (with LLVM exception) | Active (`OpenPrinting/cups`, pushed `2026-12-10`, 1,814 stars); preinstalled on macOS (`/usr/bin/ippeveprinter`, CUPS `2.3.4`), packaged on Debian/Ubuntu (`cups-ipp-utils`, CUPS `2.4.x`) & Fedora (`cups-ipptool`) | **macOS** (inbox), **Linux** (apt/dnf/apk); Windows via WSL2/container only | Native system binary (`libcups`); zero Python core deps | `application/pdf`, `image/pwg-raster`, `image/urf`, `image/jpeg`, `text/plain`, `application/octet-stream` | Supports `-n localhost` (strictly `127.0.0.1` + `[::1]` verified via `lsof`), `-r off` (disables mDNS/DNS-SD), `--no-web-forms`, private `-d` spool dir, and isolated `-c` command hook | **Low** — clean subprocess supervision + generated PPD + JSON hook envelope | **Selected Primary Provider (POSIX)** |
| **PWG `ippsample`** (`istopwg/ippsample` `ippserver`) | Reference IPP Everywhere / System Service implementation | **Apache-2.0** | Active (`pushed 2026-11-26`, 250 stars) | Linux, macOS (source build / Snap / Docker) | Requires C build (`libcups`, Avahi/Bonjour) or container | PDF, PWG Raster, URF, JPEG, PCLm | Rich IPP System Service (`ippserver`), configurable attributes, non-loopback unless restricted | **Medium** — not preinstalled in standard OS repos on macOS/Ubuntu | **Documented Alternative** (strongest upstream reference for full PWG System Service) |
| **PAPPL** (`michaelrsweet/pappl`) | C framework for building Printer Applications | **Apache-2.0** | Active (`pushed 2026-12-04`, 355 stars) | Linux, macOS (C library) | C compiler, `libcups`, `libjpeg`, `libpng`, Avahi/DNS-SD | PDF, PWG Raster, URF, JPEG, PNG, raw | Production-grade Printer Application framework powering CUPS 3.0 ecosystem | **High** — requires compiling & distributing native C binaries per OS | **Documented Production Path** (recommended for native Printer Apps, not a Python extra) |
| **LPrint** (`michaelrsweet/lprint`) | PAPPL-based thermal label Printer Application | **Apache-2.0** | Active (`pushed 2026-12-04`, 362 stars) | Linux, macOS | PAPPL + `libcups` + `libusb` | ZPL, EPL2, TSPL, Brother QL, DYMO, PWG Raster | Production IPP-to-label bridge | **Medium** — external OS/Snap package | **Complementary External Provider** (out of scope to bundle) |
| **OpenPrinting Printer Apps** (`ps-printer-app`, `ghostscript-printer-app`) | PAPPL-based PostScript/Ghostscript Printer Apps | **Apache-2.0** (wrappers) + **AGPL-3.0** (Ghostscript runtime) | Active (`pushed 2026-11/12`) | Linux (Snap / distro) | PAPPL + Ghostscript (`AGPL-3.0`) | PostScript, PDF, PCL | Invokes Ghostscript interpreter (high attack surface if unsandboxed) | **High** + copyleft runtime | **Rejected for Core/Extra** (AGPL Ghostscript & sandbox surface) |
| **CUPS `cupsd` + `lpadmin`** | Full OS print spooler daemon | **Apache-2.0** | Active (system service) | Linux, macOS | Root/admin privileges for host queue mutation | All configured CUPS filters | Mutates host-wide printer configuration; violates unprivileged test isolation | **High / Privileged** | **Not Managed by VirtRig** (user-only L2 registration option) |
| **`pyipp`** (`ctalkington/python-ipp` `0.17.2`) | Async Python IPP client | **MIT** | Active (`pushed 2026-12-11`, PyPI `0.17.2`, 0 OSV vulns) | Linux, macOS, Windows | `aiohttp`, `yarl`, `awesomeversion` | IPP client queries (`Get-Printer-Attributes`, etc.) | Pure client library | **Low** — ideal independent Python IPP client for interop tests | **Selected for Independent Interop Testing** |
| **`h2g2bob/ipp-server`** (`ippserver` `0.2`) | Pure-Python IPP server | **BSD-2-Clause** | Stale on PyPI (`0.2`, `2018-06-09`); repo last pushed `2024-06-11` | Cross-platform Python | Python stdlib / `requests` | Minimal PostScript/PDF stubs | Incomplete IPP 2.0 semantics, unmaintained on PyPI | **Medium** — missing modern IPP Everywhere attributes & job lifecycle | **Rejected** (unmaintained PyPI release; `ippeveprinter` is vastly more compliant) |
| **`pypdfium2`** (`5.15.2`) | Python bindings to Google PDFium | **Apache-2.0 / BSD-3-Clause** | Very active (`2026-11-09`, 22 prebuilt wheels, 0 OSV vulns) | **Linux, macOS, Windows** (`x86_64` & `arm64`) | Prebuilt native PDFium wheel (`~3.5 MiB`), zero external binaries | `application/pdf` rasterization, exact MediaBox dimensions, text extraction | Memory-safe isolation achieved by running rendering inside a bounded worker subprocess with wall-clock timeout | **Low** — clean Python API, 100% offline | **Selected PDF Rendering Engine (`virtrig[printing-ipp]`)** |
| **Ghostscript / Poppler / PyMuPDF** | Alternative PDF/PS renderers | **AGPL-3.0 / GPL-2.0** | Active | Cross-platform | System binaries or AGPL wheels | PDF, PS | Copyleft license incompatibility with VirtRig's Apache-2.0 distribution goals | **Medium** | **Rejected** (license & PostScript attack surface) |

---

## 4. Empirical Findings on Upstream CUPS `ippeveprinter`

Direct testing against macOS inbox CUPS `2.3.4` (`/usr/bin/ippeveprinter` and `/usr/bin/ipptool`) uncovered four important operational behaviors that inform VirtRig's wrapper design:

1. **Strict Loopback Binding (`-n localhost`):**
   - Passing `-n 127.0.0.1` fails on macOS CUPS `2.3.4` (`Unable to create IPv6 listener: Can't assign requested address`) because `ippeveprinter` binds both IPv4 and IPv6 sockets for the resolved hostname.
   - Omitting `-n` binds to the host's LAN hostname (`*.local`), exposing the printer beyond loopback.
   - Passing **`-n localhost`** binds strictly to `127.0.0.1:<port>` and `[::1]:<port>` (verified via `lsof -nP -a -p <pid> -iTCP`) with zero external interface listeners.
2. **Zero mDNS / Web-Form Exposure (`-r off --no-web-forms`):**
   - `-r off` completely suppresses DNS-SD/Bonjour/Avahi advertisements (`_ipp._tcp`), preventing accidental visibility on shared developer LANs.
   - `--no-web-forms` disables the built-in HTML status-mutation web forms.
3. **Media Customization & Upstream CUPS `2.3.4` Default Array Defect:**
   - Default `ippeveprinter` (without `-P`) on macOS CUPS `2.3.4` contains a missing-comma typo in its built-in `media-supported` array (`na_5x7_5x7iniso_a5_148x210mm`), causing `iso_a5_148x210mm` to be fused with `na_5x7_5x7in`.
   - Combining `-a <conf>` with `document-format-supported` emits a duplicate `document-format-supported` attribute, and `-a` cannot be combined with `-f`.
   - Generating a minimal, deterministic **PPD capability descriptor** (`-P <generated.ppd> -F application/pdf -c <hook>`) cleanly configures **exact** `media-supported` (`iso_a4_210x297mm`, `iso_a5_148x210mm`, `na_letter_8.5x11in`, `na_legal_8.5x14in`, plus custom dimensions via `CustomPageSize`), `color-supported: true`, `print-color-mode-supported: auto,color,monochrome`, `sides-supported`, and `document-format-supported` — passing CUPS `get-printer-attributes.test` with **zero duplicate attributes (`rc=0`)**.
4. **Live Fault Reporting (`STATE:` Protocol) & Clean Recovery:**
   - When the `-c` command emits `STATE: +media-empty-warning` (or `cover-open-warning`, `media-jam-warning`) and `ERROR: ...` on `stderr` and exits `1`, `ippeveprinter` marks the job `aborted` (`aborted-by-system`), propagates `job-state-message`, and updates `printer-state-reasons` visible to external IPP clients (`ipptool` and `pyipp`).
   - Because `ippeveprinter` holds dispatch when `media-empty` reasons persist (and `--no-web-forms` disables web resets), VirtRig clears injected printer faults cleanly by performing a fast (`< 50 ms`) controlled restart of the loopback `ippeveprinter` subprocess on the same port while preserving `PrintJobStore` history.

---

## 5. Operating-System Compatibility Capability Model (L1 / L2 / L3)

Consistent with VirtRig's Hardware Hub maturity model, driverless printing compatibility is divided into three explicit capability levels:

| Level | Definition | Security / Privilege Model | Verification Scope |
| :--- | :--- | :--- | :--- |
| **L1 — Explicit Printer URI** | Unmodified IPP clients connect directly to `ipp://localhost:<port>/ipp/print` (e.g., `ipptool`, `pyipp`, HTTP/IPP SDKs, ERP/Java/Go/.NET IPP libraries). | 100% unprivileged, loopback-only (`127.0.0.1` / `[::1]`), `-r off` (no mDNS). | **Verified live** on macOS (`CUPS 2.3.4` `ippeveprinter` + `ipptool` + `pyipp`) and Linux CI (`cups-ipp-utils`). |
| **L2 — Standard OS Printer Registration** | User explicitly registers the loopback IPP URI with the host OS print subsystem (`lpadmin -p <name> -E -v ipp://localhost:<port>/ipp/print -m everywhere` on Linux/macOS, or Windows Settings -> Add manual TCP/IP / IPP printer using the inbox **Microsoft IPP Class Driver**). | Requires explicit user/admin action; **VirtRig never automatically mutates host printer queues or installs drivers**. | **Documented & non-destructive**; not executed automatically in CI/local host to protect user printer settings. |
| **L3 — Automatic Discovery & Enumeration** | OS print dialogs auto-discover the virtual printer via mDNS / DNS-SD (`_ipp._tcp`, `_universal._sub._ipp._tcp` on macOS/Linux Avahi, or WSD/mDNS on Windows). | Requires LAN/loopback mDNS broadcasting (`-r _print,_universal` / Avahi / Bonjour). **Disabled by default** (`-r off`) to avoid leaking test printers onto corporate/home networks; strictly opt-in for isolated lab networks. | **Not enabled by default**; explicitly classified as opt-in / unverified on shared networks. |

### Platform Summary (Honest Status)

- **macOS (`arm64` / `x86_64`):** `ippeveprinter` and `ipptool` ship inbox with macOS (`/usr/bin/ippeveprinter`, `/usr/bin/ipptool`). **L1 verified live.** Document rendering (`pypdfium2` + `Pillow`) verified live.
- **Linux (`Ubuntu 24.04` / Debian / Fedora):** `ippeveprinter` and `ipptool` install cleanly via standard OS packages (`cups-ipp-utils` / `cups-ipptool`). **L1 verified in Linux CI** when `cups-ipp-utils` is installed; document rendering verified natively.
- **Windows (`10` / `11`):** Native `ippeveprinter` binary is **not** shipped by Windows. VirtRig's PDF/image document renderer (`PdfDocumentRenderer`), `MediaConfig` presets (`A4`, `A5`, `Letter`, `Legal`, custom), PPD generator, and PWG media parser run natively on Windows; running the live `ippeveprinter` server requires Linux/macOS (or WSL2 / Linux container), to which the inbox **Microsoft IPP Class Driver** (and Windows 11 24H2 Windows Protected Print) can connect at L1/L2. Native Windows IPP server hosting is not claimed.

---

## 6. Security Threat Model for Untrusted Print Documents

Every document submitted over IPP is treated as **hostile, untrusted input**:

1. **Network Surface:** Loopback-only (`-n localhost` -> `127.0.0.1` + `[::1]`) by default, `-r off` (no mDNS broadcast), `--no-web-forms` (no HTTP form surface), configurable unprivileged ephemeral port.
2. **Size & Amplification Caps:** Enforced before opening any document (`max_job_bytes`, `max_pages_per_job`, `max_copies_per_job`, `max_pixels` per rendered page, `max_stored_jobs`, `max_store_bytes`).
3. **Process Isolation & Bounded Rendering Time:** PDF rendering executes inside a dedicated short-lived child Python process (`subprocess.run(..., timeout=limits.max_render_seconds)`) with proxy variables stripped and POSIX `RLIMIT_CPU` guardrails, so a pathological or crashing PDF cannot hang or crash the VirtRig host process.
4. **No Arbitrary Code / PostScript Execution:** `application/postscript` payloads are **never** passed to Ghostscript or any interpreter; they are recorded as `PARTIAL` / `FAILED` with an explicit `UNSUPPORTED_FORMAT` diagnostic.
5. **Private Temporary Storage & Cleanup:** Spool and IPC directories are created with mode `0o700` inside an isolated per-printer temporary directory and deleted deterministically on `stop()` / context exit.
6. **Zero External Network Access:** All rendering (`pypdfium2`, `Pillow`) and IPP serving (`ippeveprinter`) run 100% offline.
