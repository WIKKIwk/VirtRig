# Virtual Printing Ecosystem Research

**Research Date:** 2026-12-09  
**VirtRig Baseline:** `v0.6.0` (Apache-2.0)  
**Scope:** Primary-source taxonomy of industrial, thermal, and office printing technologies, manufacturer protocol requirements, physical media geometry, and genuine developer testing pain points.

---

## 1. Architectural Taxonomy — Separating Distinct Layers

Printing software bugs frequently arise from conflating five distinct engineering layers. VirtRig strictly separates them:

| Layer | Purpose | Concrete Technologies |
| :--- | :--- | :--- |
| **1. Communication Transport** | Delivers raw byte streams or packets between host and printer | Raw TCP / AppSocket (port `9100`), POSIX Serial / PTY (`/dev/tty*`), Windows Virtual COM (`\\.\COMx`), USB Printer Class (`usblp` / USB-CDC), Bluetooth RFCOMM/SPP |
| **2. Print-Job Management Protocol** | Negotiates capabilities, queues jobs, reports job/printer state over HTTP/network | **IPP / IPP Everywhere** (RFC 8010/8011, PWG 5100.14), LPD/LPR (RFC 1179), SMB/CIFS |
| **3. Printer Command Language (PDL / Thermal Language)** | Imperative or page-description commands instructing the printer what to draw, encode, feed, or cut | **Thermal/Industrial:** Zebra ZPL / ZPL II, TSC TSPL / TSPL2, Epson ESC/POS, Eltron EPL / EPL2, Zebra CPCL.<br>**Office:** HP PCL 5 / PCL 6 (PCL XL), Adobe PostScript |
| **4. Document Format** | Self-contained, device-independent page documents sent directly or rasterized upstream | PDF (ISO 32000), PostScript (both document format and Turing-complete language) |
| **5. Raster Format** | Pre-rasterized pixel bitmaps streamed directly to a printhead or IPP engine | **PWG Raster** (PWG 5102.4), **Apple Raster / URF**, CUPS Raster, ZPL `^GF` GRF monochrome bitmaps, ESC/POS `GS v 0` / `ESC *` bitmaps |

> **Engineering Rule:** IPP is a *transport + job-management protocol*, not a page language; PWG Raster is a *raster wire format*, not a label command language; ZPL II and ESC/POS are *command languages* typically carried over raw TCP (port 9100), serial, or USB. VirtRig does not treat these layers as interchangeable.

---

## 2. Priority A — Thermal and Industrial Printing Languages

| Language | Primary Origin & Domain | Wire Framing & Structure | Key Capabilities | Known Developer Pain Points |
| :--- | :--- | :--- | :--- | :--- |
| **ZPL / ZPL II** | Zebra Technologies — Logistics, WMS, ERP, manufacturing, shipping labels | ASCII/UTF-8 command stream delimited by `^XA` (start format) and `^XZ` (end format); immediate host queries via `~` prefix (`~HS`, `~HI`, `~JA`) | Field positioning (`^FO`, `^FT`), scalable & bitmap fonts (`^A`, `^CF`), boxes/lines/circles (`^GB`, `^GD`, `^GC`), 1D/2D barcodes (`^BC` Code 128, `^B3` Code 39, `^BE` EAN-13, `^BU` UPC-A, `^BQ` QR Code, `^BX` Data Matrix), monochrome bitmaps (`^GF`), reverse print (`^FR`), label width/length (`^PW`, `^LL`), copies (`^PQ`), UTF-8 (`^CI28`) | 203 vs 300 vs 600 DPI coordinate drift (coordinates are in printer dots, not mm); clipped barcodes exceeding label width; silent truncation on unverified fonts; dependence on online APIs (e.g. Labelary) that leak proprietary shipping/ERP payloads and fail offline CI |
| **TSPL / TSPL2** | TSC Auto ID — Warehouse, retail, and OEM thermal label printers | Line-oriented ASCII commands terminated by `CRLF` (`SIZE`, `GAP`, `CLS`, `TEXT`, `BARCODE`, `QRCODE`, `BOX`, `BAR`, `BITMAP`, `PRINT m,n`) | Native physical units (`mm`/`inch`) in `SIZE`/`GAP`, dot coordinates in drawing commands, 1D/2D barcodes, bitmaps, status polling (`<ESC>!?`) | Subtle dialect differences across OEM clones (Xprinter, Gprinter, Rongta); `DIRECTION` / `REFERENCE` origin inversions; gap vs black-mark (`BLINE`) calibration mismatches |
| **Epson ESC/POS** | Seiko Epson — Retail POS, hospitality, kitchen/kiosk continuous receipt rolls | Mixed byte stream: printable text interleaved with `ESC` (`0x1B`), `GS` (`0x1D`), `FS` (`0x1C`), `DLE` (`0x10`) binary control sequences | Text styles (`ESC E` bold, `ESC -` underline, `ESC !` / `GS !` width/height scaling, `GS B` white/black reverse), justification (`ESC a`), feeds (`LF`, `ESC d`), paper cuts (`GS V`), raster images (`GS v 0`), 1D barcodes (`GS k`), QR codes (`GS ( k`), real-time status (`DLE EOT n`) | Variable-length continuous roll height; 58 mm (`384` dots @ 203 DPI) vs 80 mm (`576` dots @ 203 DPI) line wrapping; binary packet framing bugs in `GS ( k` QR payloads; codepage mismatches (`ESC t`); silent drops when buffer fills |
| **EPL / EPL2** | Eltron (acquired by Zebra) — Legacy shipping and desktop label printers | Line-oriented ASCII (`N`, `q`, `Q`, `A`, `B`, `b`, `LO`, `X`, `GW`, `P1`) | Compact desktop label primitives, basic 1D/2D barcodes, raw bitmaps | Legacy syntax incompatibilities with ZPL II; strict single-line newline termination |
| **CPCL** | Comtec (acquired by Zebra) — Mobile receipt and portable label printers | Line-oriented (`! offset horiz_res vert_res height qty` ... `PRINT`) | Mobile labels & receipts with explicit unit/height header | Dialect fragmentation between mobile Zebra models; largely superseded by ZPL II on modern Link-OS mobile devices |

---

## 3. Priority B — Office and Network Printing Technologies

| Technology | Layer | Specification | Security & Virtualization Considerations |
| :--- | :--- | :--- | :--- |
| **IPP / IPP Everywhere** | Job-management protocol over HTTP/HTTPS (port `631`) | RFC 8010/8011, PWG 5100.14 | Modern driverless printing standard on Linux (CUPS 2.x/3.x), macOS, Windows, iOS/Android. Best served via established Apache-2.0 upstream providers (`istopwg/ippsample` `ippserver`, `michaelrsweet/pappl`, `michaelrsweet/lprint`) rather than reimplementing IPP in Python. |
| **PDF Direct Printing** | Document format (often delivered over IPP or raw TCP) | ISO 32000-2 | Requires hardened sandboxing; rendering untrusted PDFs must bound memory/pages and use permissive engines (e.g., PDFium via `pypdfium2`, Apache-2.0/BSD) rather than unisolated AGPL interpreters. |
| **PWG Raster / Apple Raster (URF)** | Raster wire formats | PWG 5102.4 (PWG Raster); Apple URF (undocumented officially, supported in CUPS/PAPPL) | Fixed-header PackBits-compressed page rasters used by IPP Everywhere and AirPrint clients. |
| **PCL 5 / PCL 6 (PCL XL)** | Office PDL | HP PCL 5 / PCL XL specs | Complex stateful office page languages (vector paths, HP-GL/2, soft fonts). Open-source rendering is dominated by Artifex GhostPDL (`AGPL-3.0`), unsuitable for bundling into an Apache-2.0 core package. |
| **PostScript** | Office PDL & programming language | Adobe PostScript Language Reference (Level 2/3) | Turing-complete stack language with severe security attack surface (arbitrary loops, resource exhaustion, historical Ghostscript sandbox escapes). Must **never** be executed outside a tightly isolated sandbox. |

---

## 4. Manufacturer Printer Family Realities & Honest Boundaries

| Manufacturer Family | Typical Languages / Protocols | Common Native Resolutions | Honest Compatibility Boundary |
| :--- | :--- | :--- | :--- |
| **Zebra** (ZD421, ZT411, GK420d, ZQ521) | ZPL II (primary), EPL2 (legacy), CPCL (mobile), raw TCP `9100`, USB, Serial | `203 DPI` (`8 dpmm`), `300 DPI` (`12 dpmm`), `600 DPI` (`24 dpmm`) | VirtRig's ZPL II subset models documented ZPL II coordinate/drawing/barcode semantics. It does **not** emulate proprietary Link-OS firmware, Zebra proprietary Triumvirate font kerning tables, or physical thermal printhead burn characteristics. |
| **TSC** (TE200, TTP-244, MH241) | TSPL / TSPL2 (primary), ZPL/EPL emulation modes | `203`, `300`, `600 DPI` | TSPL2 is distinct from ZPL II and planned as a modular future parser/backend; no TSC hardware certification is claimed. |
| **Xprinter** (XP-58, XP-80, XP-365B, XP-420B) | ESC/POS (receipt models), TSPL (label models) | `203 DPI` (`8 dpmm`) | Receipt models accept standard Epson ESC/POS subsets; label models use TSPL dialects. |
| **Godex** (G500, RT700i) | EZPL (native), GEPL/GZPL emulation | `203`, `300 DPI` | Native EZPL differs from ZPL II; only ZPL-emulation workloads overlap with ZPL II. |
| **Epson** (TM-T88, TM-T20, TM-m30) | ESC/POS (canonical reference), raw TCP `9100`, Serial, USB | `180` or `203 DPI` (`576` dots on 80 mm / `384`–`420` dots on 58 mm) | VirtRig's ESC/POS subset targets standard `ESC`/`GS` receipt primitives verified against unmodified `python-escpos`; model-specific EEPROM/NV graphics and cutter micro-timing are not emulated. |
| **Brother** (QL, TD, RJ series) | Raster (PTCBP), ESC/P, P-touch Template, ZPL emulation on TD series | `203`, `300 DPI` | Proprietary Brother raster protocol is out of scope for MVP. |
| **Honeywell / Intermec** (PC42t, PM45) | Fingerprint, Direct Protocol (DP), IPL, ZSim (ZPL emulation), DSim | `203`, `300`, `406 DPI` | Only ZSim/ZPL-mode jobs overlap with ZPL II. |
| **HP / Canon** (LaserJet, imageRUNNER) | IPP Everywhere, PCL 5/6, PostScript, PDF, PWG/URF Raster | `300`, `600`, `1200 DPI` | Office printers are best tested via external Apache-2.0 IPP providers (`ippsample`/`pappl`), not bundled thermal renderers. |

---

## 5. Physical Media Geometry & DPI Mathematics

Thermal printheads operate on fixed physical dot pitches. Accurate pixel sizing requires distinguishing **exact inch-based DPI** (`dots = round(mm * dpi / 25.4)`) from **nominal metric dots-per-millimeter (`dpmm`)** often used in printer datasheets:

| Nominal DPI | Exact `dots/mm` (`dpi / 25.4`) | Common Datasheet `dpmm` | `50 × 70 mm` (Exact DPI) | `100 × 150 mm` (Exact DPI) | `80 mm` Receipt (72 mm printable) |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **203 DPI** | `7.9921` | `8 dpmm` | `400 × 559 px` | `799 × 1199 px` | `639 px` (`575 px` printable) |
| **300 DPI** | `11.8110` | `12 dpmm` | `591 × 827 px` | `1181 × 1772 px` | `945 px` (`850 px` printable) |
| **600 DPI** | `23.6220` | `24 dpmm` | `1181 × 1654 px` | `2362 × 3543 px` | `1890 px` (`1701 px` printable) |

**Key Media Modes Required:**
- **Die-cut gap labels:** Fixed width & height (`30 × 20`, `40 × 30`, `50 × 70`, `100 × 150 mm`) with explicit inter-label `gap_mm` and printable margins.
- **Black-mark media:** Fixed label pitch detected by optical reflective mark (`black_mark_mm`).
- **Continuous receipt rolls:** Fixed physical roll width (`58 mm`, `80 mm`), dynamic content-driven height bounded by a strict safety cap (`max_height_mm`), and cut markers (`GS V`).
- **Cut-sheet office pages:** `A4` (`210 × 297 mm`), `A5` (`148 × 210 mm`), and custom dimensions with portrait/landscape orientation and origin offsets.
