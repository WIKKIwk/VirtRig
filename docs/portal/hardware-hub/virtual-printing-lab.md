---
description: "VirtRig Virtual Printing Lab: optional offline ZPL II, Epson ESC/POS, and driverless IPP virtual printers with exact physical media dimensions, PNG/PDF/SVG rendering, independent barcode verification, and fault simulation."
---
# Virtual Printing Lab

**VirtRig Virtual Printing Lab** (`virtrig[printing]`) lets ERP, MES, WMS, POS, and logistics developers test real printing code over real TCP (`9100`) and POSIX virtual serial (`pty`) endpoints—**rendering actual physical-dimension labels and receipts offline** so you can visually inspect output, verify barcode decodability, catch clipping bugs, and test paper-out or cover-open recovery without physical printers.

!!! info "Optional Subsystem & Zero Core Bloat"
    Virtual Printing Lab is an **optional extra** (`pip install "virtrig[printing]"`). Installing core `virtrig` continues to pull only `pydantic`, `PyYAML`, and `pymodbus` with zero imaging or barcode libraries. All optional rendering dependencies are permissive, offline, cross-platform wheels (`pillow`, `python-barcode`, `segno`, `zxing-cpp`) with `0` external API calls.

---

## Install Optional Printing Support (`v0.7.0-rc.4` Pre-Release)

```bash
# Industrial thermal label & receipt printing (ZPL II, Epson ESC/POS & TSC TSPL/TSPL2)
pip install --pre "virtrig[printing]==0.7.0rc4"

# Driverless network IPP & PDF / PWG Raster document rendering
pip install --pre "virtrig[printing-ipp]==0.7.0rc4"

# Both thermal and driverless IPP printing
pip install --pre "virtrig[printing,printing-ipp]==0.7.0rc4"
```

| Optional Extra | Package | Tested Version | License | Role in Virtual Printing Lab |
| :--- | :--- | :---: | :--- | :--- |
| `printing`, `printing-ipp` | **`pillow`** | `13.0.0` | `MIT-CMU` | Raster compositing, scalable FreeType fonts, monochrome conversion, PNG & PDF export |
| `printing` | **`python-barcode`** | `0.16.1` | `MIT` | Pure-Python 1D barcode encoding (Code 128, Code 39, EAN-13, UPC-A) |
| `printing` | **`segno`** | `1.6.6` | `BSD-3-Clause` | Pure-Python ISO/IEC 18004 QR Code encoding |
| `printing` | **`zxing-cpp`** | `3.2.1` | `Apache-2.0` | Data Matrix encoding + **independent C++ barcode decoder** for automated assertions |
| `printing-ipp` | **`pypdfium2`** | `5.15.2` | `Apache-2.0 / BSD-3-Clause` | Offline Google PDFium page rasterizer, exact MediaBox dimension reader, and text extractor |

For live **IPP** endpoints (`VirtualIppPrinter`), VirtRig reuses upstream Apache-2.0 **CUPS `ippeveprinter`** instead of reinventing an IPP server stack (preinstalled on macOS at `/usr/bin/ippeveprinter`; install `sudo apt-get install cups-ipp-utils` on Debian/Ubuntu Linux).

---

## Supported Printer Languages & Verified Command Subsets

VirtRig distinguishes **verified subsets** from full manufacturer firmware emulation. Any unsupported command is **never silently ignored**—it emits an explicit `UNSUPPORTED_COMMAND` diagnostic and marks the job `RenderCompleteness.PARTIAL`.

| Protocol Adapter | Backend | Supported Verified Command Subset | Verified Clients & Transports | Known Limitations |
| :--- | :--- | :--- | :--- | :--- |
| **`zpl_printer`** (ZPL II subset) | `PillowZplBackend` (`PNG`, `PDF`, `SVG`) | `^XA`/`^XZ`, `^PW`, `^LL`, `^LH`, `^FO`, `^FT`, `^FW`, `^CF`, `^A` (`N`/`R`/`I`/`B`), `^FD`, `^FS`, `^FB`, `^FH`, `^FR`, `^GB`, `^GC`, `^GD`, `^GE`, `^GF` (`A`/`B`), `^BY`, `^BC` (Code 128), `^B3` (Code 39), `^BE` (EAN-13), `^BU` (UPC-A), `^BQ` (QR Code), `^BX` (Data Matrix), `^PQ`, `^CI28` (UTF-8), `^FX`. *Post-RC4 `main` (unreleased):* `^GFA` Zebra RLE, `:Z64:`/`:B64:` (CRC-16-CCITT + bounded zlib), bounded RAM-only `~DG`/`^XG` (`mx`/`my` `1..10`) with vector SVG parity, rotated/reversed text SVG parity, `^TBa,w,h` hard-clipped wrapped/rotated text blocks (PNG/SVG/PDF), GS1-128 (`^BC` modes `D`/`U`, FNC1 `>;>8`/`>8`, `zxing-cpp` `GS1`/`]C1`), and live `~HS`/`~HI`/`~PP`/`~PS`/`~JA` control commands. | Raw TCP (`127.0.0.1`), POSIX PTY, unmodified **`simple-zpl2==0.3.0`**, Go/Java/C# pure-stdlib clients | Approximates Zebra fonts with FreeType; host-filesystem/format commands (`^DF`/`^XF`/`^ID`/`^IL`/`^IS`) rejected for isolation; `~DG`/`^XG` is RAM-only (never touches host disk); does not emulate Link-OS firmware or physical printhead burn. |
| **`escpos_printer`** (Epson ESC/POS subset) | `PillowEscPosBackend` (`PNG`, `PDF`) | `ESC @`, `ESC a` (align), `ESC E` (bold), `ESC -` (underline), `ESC M`, `ESC !`, `GS !` (size), `GS B` (invert), `ESC d`/`LF`/`ESC J` (feed), `ESC t` (codepages), `ESC *` modes `0` (8-dot) and `32` (24-dot), `GS v 0` (raster bitmap), `GS h`/`GS w`/`GS H`/`GS k` (Code 128, Code 39, EAN-13, UPC-A), `GS ( k` (QR Code), `GS V` (cut), `DLE EOT 1..4` (real-time status). *Post-RC4 `main` (unreleased):* `DLE ENQ 1/2` real-time recovery, `23` `ESC t` multilingual codepages (+ explicit unsupported-ID warnings), `ESC *` double-density modes `1`/`33`, `ESC $` absolute position, `GS L` left margin, zero-gap `ESC 3` + `ESC *` multi-band stitching, `ESC 2`/`ESC 3 n` line spacing, `ESC G` double-strike, `GS H 1/3` HRI above/both, `GS v 0` scaling modes `0..3`, and right-aligned bitmaps. | Raw TCP (`127.0.0.1`), POSIX PTY, unmodified **`python-escpos==3.1`** (`Network`), Go/Java/C# pure-stdlib clients | Undefined `ESC *` modes emit `UNSUPPORTED_COMMAND`; dynamic continuous roll height capped by `max_height_mm`; does not emulate model-specific EEPROM NV logos or hardware cutter micro-timing. |
| **`tspl_printer`** *(TSC TSPL/TSPL2 subset — `v0.7.0-rc.4`)* | `PillowTsplBackend` (`PNG`, `PDF`, `SVG`) | `SIZE` (`mm`/`in`/`dot`), `GAP`, `BLINE`, `DIRECTION` (rotation & mirror), `REFERENCE`, `CLS`, `TEXT` (built-in bitmap metrics + rotation/scale), `BAR`, `BOX`, `BITMAP` (binary framing, `0`=black/`1`=white MSB-first, `OVERWRITE`/`OR`/`XOR`), `BARCODE` (Code 128, Code 39, EAN-13, UPC-A), `QRCODE` (auto + manual `N`/`A`/`Bdddd`), `PRINT m,n`, `END`. *Post-RC4 `main` (unreleased):* `<ESC>!?` (`0x1B 0x21 0x3F`) immediate 1-byte status query, `CIRCLE`, `ELLIPSE`, `DIAGONAL`, and `DMATRIX` (`x#`, `r0/90/180/270`, `c0/c1`, `a0/a1`, `row,col`). | Raw TCP (`127.0.0.1`), POSIX PTY, unified `virtrig printing thermal|render --protocol tspl`, unmodified Rust **`tspl2==0.3.0`**, Go/Java/C# pure-stdlib clients | Commands outside this subset (e.g., `DOWNLOAD`, `REVERSE`, `BLOCK`) emit explicit `UNSUPPORTED_COMMAND` warnings (`PARTIAL`). Approximates TSC built-in fonts with FreeType; does not emulate printer EEPROM or hardware sensor timing. |
| **`VirtualIppPrinter`** (IPP 2.0 via upstream CUPS `ippeveprinter`) | Process-isolated **`pypdfium2`** (`PDF`) + **`pwg_raster`** (`RaS2`) + **`Pillow`** (`PNG`/`JPEG`/`text/plain`) | `Get-Printer-Attributes`, `Validate-Job`, `Print-Job`, `Create-Job`, `Send-Document`, `Cancel-Job`, `Get-Job-Attributes`, `Get-Jobs`; `A4`, `A5`, `Letter`, `Legal`, custom media; portrait/landscape; color/monochrome; duplex; simulated faults & outages | Loopback IPP (`ipp://localhost:<port>/ipp/print`), CUPS `ipptool` (`2.3.4`), unmodified **`pyipp==0.17.2`** | `ippeveprinter` is POSIX-native (macOS/Linux; WSL2/container on Windows), single active job slot (`multiple-document-jobs-supported=false`). `application/postscript` rejected safely (no Ghostscript). Does **not** claim PWG IPP Everywhere™ certification or auto-register OS queues. |
| **`ipp_server` / `VirtualIppServer`** *(RFC 8010/8011 loopback server & declarative YAML adapter — post-RC4 `main`, unreleased)* | Process-isolated **`pypdfium2`** (`PDF`) + **`pwg_raster`** (`RaS2`) + **`Pillow`** (`PNG`/`JPEG`/`text/plain`) | Declarative YAML `protocol: ipp_server` (`virtrig run` / `EngineConfig`) + `virtrig printing ipp --backend builtin`; multi-document jobs (`Create-Job` + multiple `Send-Document` + `Close-Job`), `Print-Job`, `Validate-Job`, `Cancel-Job` (submission & responsive `subprocess.Popen` mid-rendering abort), `Get-Job-Attributes`, `Get-Jobs`, `Get-Printer-Attributes`, RFC 8010 collections (`media-col`), `Content-Length`/`chunked`/`Expect: 100-continue`, bounded HTTP/connections/timeouts & smuggling rejection, concurrent bounded queues (`server-error-busy`), live fault states (`media-empty-error`, `cover-open-error`, `paused`), abrupt disconnect recovery | Cross-platform loopback IPP (`Linux`, `macOS`, `Windows`), official upstream CUPS `ipptool`, independent Windows PowerShell/.NET `HttpClient` RFC 8010/8011 verifier, declarative 8-device MES `--with-ipp` line (`examples/mes_packaging_line/profile_with_ipp.yaml`) | Loopback-only (`127.0.0.1`/`localhost`/`::1`); no TLS/authentication, no mDNS broadcast (reserved for Issue `#32`), and does **not** claim official PWG IPP Everywhere™ or Microsoft IPP Class Driver / WPP certification (Issue `#31`). |

> **Out of Scope for Built-in Renderers:** EPL2, CPCL, HP PCL 5/6, PostScript execution, and automatic OS printer queue mutation / LAN mDNS broadcast (mDNS is disabled by default via `-r off`).

!!! tip "Unified Printing CLI (`v0.7.0-rc.4`)"
    With `virtrig[printing]==0.7.0rc4`, you can render raw ZPL II, ESC/POS, or TSPL/TSPL2 files offline or start loopback TCP virtual printers without writing YAML:
    ```bash
    virtrig printing render examples/printing/cli_samples/label_50x70.tspl --protocol tspl --media 50x70 --dpmm 8 --pdf --svg --decode-barcodes --json
    virtrig printing thermal --protocol tspl --port 9100 --media 50x70 --dpmm 8 --inspector
    ```
    See [`examples/printing/cli_samples/README.md`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/printing/cli_samples/README.md) and the [CLI Reference](../reference/cli.md) for all three protocols (`zpl`, `escpos`, `tspl`).

---

## Physical Media Presets & Resolution Math

Supported presets (`MediaConfig.preset(name, dpi=...)`) plus arbitrary custom millimeter dimensions, margins, portrait/landscape orientation, gap & black-mark sensing, and native `dpmm` pitches (`8`, `12`, `24`):

New presets added for issue \#30: ``4x6in`` / `101.6 × 152.4 mm`, ``2x1in`` / `50.8 × 25.4 mm`, ``58x40`` / `58 × 40 mm` shelf/price labels, and ``70x100`` / `70 × 100 mm` pallet stickers.

| Preset Name | Physical Size | Media Mode | `203 DPI` Pixels | `300 DPI` Pixels | `600 DPI` Pixels |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `30x20` | `30 × 20 mm` | Gap label (`2 mm`) | `240 × 160` | `354 × 236` | `709 × 472` |
| `40x30` | `40 × 30 mm` | Gap label (`2 mm`) | `320 × 240` | `472 × 354` | `945 × 709` |
| `50x70` | `50 × 70 mm` | Gap label (`3 mm`) | `400 × 559` | `591 × 827` | `1181 × 1654` |
| `100x150` | `100 × 150 mm` | Gap label (`3 mm`) | `799 × 1199` | `1181 × 1772` | `2362 × 3543` |
| `4x6in` | `101.6 × 152.4 mm` | Gap label (`3 mm`) | `812 × 1218` | `1200 × 1800` | `2400 × 3600` |
| `2x1in` | `50.8 × 25.4 mm` | Gap label (`3 mm`) | `406 × 203` | `600 × 300` | `1200 × 600` |
| `58x40` | `58 × 40 mm` | Gap label (`3 mm`) | `464 × 320` | `685 × 472` | `1370 × 945` |
| `70x100` | `70 × 100 mm` | Gap label (`3 mm`) | `559 × 799` | `827 × 1181` | `1654 × 2362` |
| `receipt_58mm` | `58 mm` roll (`48 mm` printable) | Continuous receipt | `464 × dynamic` | `685 × dynamic` | `1370 × dynamic` |
| `receipt_80mm` | `80 mm` roll (`72 mm` printable) | Continuous receipt | `639 × dynamic` | `945 × dynamic` | `1890 × dynamic` |
| `a4` / `a5` | `210 × 297 mm` / `148 × 210 mm` | Cut sheet (`iso_a4_210x297mm`, `iso_a5_148x210mm`) | `1678 × 2374` / `1183 × 1678` | `2480 × 3508` / `1748 × 2480` | *(clamped by `max_pixels`)* |
| `letter` / `legal` | `215.9 × 279.4 mm` / `215.9 × 355.6 mm` | Cut sheet (`na_letter_8.5x11in`, `na_legal_8.5x14in`) | `1725 × 2233` / `1725 × 2842` | `2550 × 3300` / `2550 × 4200` | *(clamped by `max_pixels`)* |

---

## Reference Rendered Outputs (Synthetic Industrial Demos)

Both reference images below were rendered live by VirtRig over real loopback TCP sockets and independently barcode-decoded with `zxing-cpp==3.2.1`:

### 1. Synthetic ERP Product Label (`50 × 70 mm`, ZPL II, `203 DPI` vs `300 DPI`)

Run locally:

```bash
uv run --extra printing python examples/printing/erp_label_demo.py --dpi 203 --out /tmp/erp_demo
uv run --extra printing python examples/printing/erp_label_demo.py --dpi 300 --out /tmp/erp_demo_300
```

| `50 × 70 mm @ 203 DPI` (`400 × 559 px`, `13.2 ms`) | `50 × 70 mm @ 300 DPI` (`591 × 827 px`, `19.8 ms`) |
| :---: | :---: |
| ![ERP 50x70mm Label at 203 DPI](../assets/printing/erp_label_50x70_203dpi.png) | ![ERP 50x70mm Label at 300 DPI](../assets/printing/erp_label_50x70_300dpi.png) |

### 1b. Synthetic Industrial Inventory & Shipping Labels (Native `8 dots/mm`, ZPL II)

Rendered at exact manufacturer metric density (`dpmm=8.0` = `203.2 DPI` exact) and independently verified for `0`-dot `^FO`/`^FT` barcode positioning, exact PDF `/MediaBox` geometry, and `zxing-cpp` decoding:

| `40 × 30 mm Inventory @ 8 dpmm` (`320 × 240 px`, EAN-13 + Data Matrix) | `100 × 150 mm Shipping @ 8 dpmm` (`800 × 1200 px`, Code 128 + QR + Data Matrix) |
| :---: | :---: |
| ![Industrial 40x30mm Inventory Label at 8 dpmm](../assets/printing/industrial_40x30_inventory_8dpmm.png) | ![Industrial 100x150mm Shipping Label at 8 dpmm](../assets/printing/industrial_100x150_shipping_8dpmm.png) |

> **Manufacturer Model Reference & Honest Boundaries:** See [`PRINT_RENDERING_FIDELITY_REPORT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINT_RENDERING_FIDELITY_REPORT.md) for the model-specific compatibility matrix covering **Zebra ZD421/ZT411**, **Epson TM-T88VII/TM-T20III**, **TSC TE200/TE300**, **Xprinter XP-420B/XP-80T**, **Godex G500/G530**, and **Brother TD-4420DN**, separating documented hardware specs from verified VirtRig subsets and physical hardware compatibility.

### 2. Synthetic Retail POS Receipt (`80 mm` Continuous Roll, Epson ESC/POS, `203 DPI`)

Run locally:

```bash
uv run --extra printing python examples/printing/pos_receipt_demo.py --out /tmp/pos_demo
```

![Synthetic 80mm ESC/POS Retail Receipt at 203 DPI](../assets/printing/pos_receipt_80mm_203dpi.png)

### 3. Driverless IPP Multi-Page ERP Dispatch Packet (`A4 Portrait` + `A4 Landscape` + `Monochrome`, `150 DPI`)

Submitted live over `ipp://localhost:<port>/ipp/print` to `VirtualIppPrinter` (CUPS `ippeveprinter`), rasterized in an isolated PDFium worker subprocess, and verified with exact PDF `/MediaBox` dimensions (`595.28 × 841.89 pt` = `210.0 × 297.0 mm`):

```bash
uv run --extra printing-ipp python examples/printing/ipp_document_workflow.py
```

| `Page 1 — A4 Color Invoice` (`1241 × 1754 px`) | `Page 3 — A4 Landscape QA Cert` (`1754 × 1241 px`) | `Page 1 — Monochrome Mode` (`L`, `1241 × 1754 px`) |
| :---: | :---: | :---: |
| ![IPP A4 Color Invoice Page 1](../assets/printing/ipp_a4_invoice_page1_150dpi.png) | ![IPP A4 Landscape QA Page 3](../assets/printing/ipp_a4_landscape_qa_page3_150dpi.png) | ![IPP A4 Monochrome Invoice Page 1](../assets/printing/ipp_a4_invoice_mono_150dpi.png) |

#### Driverless IPP Capability Levels (Honest OS Boundaries)

| Level | Description | Linux (`Ubuntu 24.04` CUPS `2.4`) | macOS (CUPS) | Windows (`10`/`11`) |
| :---: | :--- | :--- | :--- | :--- |
| **L1** | Explicit printer URI (`ipp://localhost:<port>/ipp/print`) | **Verified Live** (`ipptool`, `pyipp`) | **Verified Live** (`ipptool`, `pyipp`) | Documented *(client to Linux/WSL2 IPP URI; native server unsupported)* |
| **L2** | Native OS driverless queue (`lpadmin -m everywhere` / `lp` / `lpr` / `cancel`) | **Verified Live** *(disposable CI `#48712669512`, `cups` + `cups-bsd`)* | **Verified Live** *(disposable CI `#48712669512` CLI/CUPS; GUI dialogs unverified)* | **Unverified Live** *(Microsoft IPP Class Driver PowerShell recipe below)* |
| **L3** | Automatic DNS-SD/mDNS discovery (`_ipp._tcp`, `ippfind`) | **Verified Live** *(opt-in disposable CI `avahi-daemon` + `ippfind`; disabled by default)* | **Not Verified Live** *(disabled by default to avoid LAN Bonjour broadcast)* | **Unverified Live** |

!!! note "Published `v0.7.0-rc.4` Pre-Release vs. Stable `v0.6.0` vs. Unreleased `main`"
    Published **`v0.7.0-rc.4`** (`pip install --pre "virtrig[printing,printing-ipp]==0.7.0rc4"`) includes `zpl_printer`, `escpos_printer`, `tspl_printer`, unified `virtrig printing thermal|render|doctor|ipp`, upgraded Print Job Inspector, `VirtualIppPrinter`, `CupsQueueManager`, dual opt-in mDNS guards, and `FID-1`–`FID-6` fidelity fixes, while `pip install virtrig` continues to install stable **`v0.6.0`**. Post-RC4 additions on `main` (`^GFA` RLE, `:Z64:`/`:B64:`, bounded `~DG`/`^XG`, ZPL `~HS`/`~HI`/`~PP`/`~PS`/`~JA`, TSPL `<ESC>!?`/`CIRCLE`/`ELLIPSE`/`DIAGONAL`/`DMATRIX`, ESC/POS `DLE ENQ`, and hardened cross-platform `VirtualIppServer`) are unreleased and targeted for the next release.

#### Native OS Printing Quick Workflow (`v0.7.0-rc.4`)

```bash
# 1. Inspect host OS printing tools & optional extras (read-only)
virtrig printing doctor

# 2. Start a loopback virtual IPP printer with read-only local browser inspector
#    (CUPS backend on Linux/macOS, or `--backend builtin` on Linux/macOS/Windows without CUPS)
virtrig printing ipp --name "VirtRig-Office" --media a4 --inspector
virtrig printing ipp --backend builtin --name "VirtRig-Office" --media a4 --inspector
virtrig printing ipp --backend builtin --width-mm 120 --height-mm 180 --dpi 150 -o /tmp/ipp_out

# 3. Register a temporary driverless CUPS queue on Linux or macOS (opt-in)
lpadmin -p virtrig_tmp -E -v ipp://localhost:<port>/ipp/print -m everywhere
lp -d virtrig_tmp -o media=iso_a4_210x297mm /path/to/invoice.pdf

# 4. Always remove temporary queues cleanly when finished
lpadmin -x virtrig_tmp
```

For Windows clients connecting to a WSL2 or Linux-hosted VirtRig IPP printer (elevated PowerShell, inbox Microsoft IPP Class Driver — zero unsigned drivers):

```powershell
Add-Printer -Name "VirtRig_IPP" -DriverName "Microsoft IPP Class Driver" -PortName "http://<linux-or-wsl-host>:<port>/ipp/print"
# Remove cleanly when finished:
Remove-Printer -Name "VirtRig_IPP"
```

#### Synthetic OS-Pipeline Barcode & QR Invoice Preview

Rendered after passing through the full driverless IPP/PDF pipeline and independently barcode-decoded (`Code128: OS-L2-128`, `QRCode: VIRTRIG|OS-L2|VERIFIED`) via `zxing-cpp`:

![OS-Pipeline A4 Invoice with Code 128 and QR Code](../assets/printing/ipp_os_invoice_barcode_qr_150dpi.png)

#### Troubleshooting Native OS Printing

- **Ubuntu `lpr: command not found`:** Install `cups-bsd` alongside `cups`, `cups-client`, and `cups-ipp-utils`.
- **CUPS `lpadmin: Forbidden`:** Add your user to the `lpadmin` group (Linux) or `_lpadmin` (macOS) in a disposable/authorized test environment; VirtRig never invokes `sudo`.
- **mDNS discovery blocked:** Enabling discovery requires **both** `enable_mdns=True` and `allow_network_discovery=True` on `IppPrinterConfig` (use only on isolated lab networks).
- **Security boundary:** Subprocess PDF rendering (`_render_worker`) enforces crash/CPU/file/timeout bounds, not an OS kernel sandbox (`seccomp`/AppArmor/Seatbelt). VirtRig does not claim PWG IPP Everywhere™, Apple AirPrint™, or Mopria™ certification.

#### Quick Driverless IPP Python Snippet

```python
from virtrig.printing import (
    IppPrinterConfig,
    PrintAssertions,
    PrinterStatus,
    PrintJobStore,
    VirtualIppPrinter,
)

store = PrintJobStore()
cfg = IppPrinterConfig(
    printer_name="VirtRig Office IPP",
    default_media="a4",
    supported_media=("a4", "a5", "letter", "legal"),
    render_dpi=150,
    enable_mdns=False,  # Loopback-only, no LAN mDNS broadcast
    isolate_render_process=True,  # Untrusted PDFs rendered in bounded child process
)

with VirtualIppPrinter(cfg, store=store) as printer:
    print("Send IPP jobs to:", printer.uri)  # ipp://localhost:<port>/ipp/print
    # Simulate paper-out fault or complete network outage, then recover:
    printer.set_status(PrinterStatus.MEDIA_OUT)
    printer.set_status(PrinterStatus.READY)
    printer.set_unavailable(True)
    printer.set_unavailable(False)
```

---

## Quick Automated Print Testing Example (`pytest`)

```python
import socket
from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, TransportConfig
from virtrig.printing import (
    PrintAssertions,
    PrinterStatus,
    PrintJobStore,
    RenderCompleteness,
    get_printer_store,
)

cfg = EngineConfig(
    seed=42,
    devices=[
        DeviceConfig(
            id="shipping-zpl",
            protocol="zpl_printer",
            transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
            protocol_options={"media_preset": "50x70", "dpi": 203},
        )
    ],
)

with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
    host, port = sim.get_address("shipping-zpl")
    store = get_printer_store("shipping-zpl")
    assert isinstance(store, PrintJobStore)
    pa = PrintAssertions(store, device_id="shipping-zpl")

    zpl = b"^XA^FO24,24^A0N,24,24^FDLOT-42^FS^BY1,2,64^FO24,70^BCN,64,Y,N,N^FDLOT-42^FS^XZ"
    with socket.create_connection((host, port), timeout=5.0) as sock:
        sock.sendall(zpl)

    job = pa.wait_for_jobs(1)[0]
    pa.assert_complete(job)
    pa.assert_no_clipping(job)
    pa.assert_dimensions(job, expected_width_px=400, expected_height_px=559, expected_dpi=203)
    pa.assert_barcode_decoded(job, "LOT-42", expected_format="Code128")

    # Simulate paper-out fault, verify rejection, then recover to READY
    sim.set_state("shipping-zpl", {"printer_status": PrinterStatus.MEDIA_OUT.value})
    with socket.create_connection((host, port), timeout=5.0) as sock:
        sock.sendall(zpl)
    fault_job = pa.wait_for_jobs(2)[1]
    assert fault_job.completeness == RenderCompleteness.FAILED
    assert fault_job.printer_status_at_ingest == PrinterStatus.MEDIA_OUT

    sim.set_state("shipping-zpl", {"printer_status": PrinterStatus.READY.value})
    with socket.create_connection((host, port), timeout=5.0) as sock:
        sock.sendall(zpl)
    recovered_job = pa.wait_for_jobs(3)[2]
    pa.assert_complete(recovered_job)
```

### Optional Read-Only Local Print Inspector

To inspect captured labels, receipts, and multi-page IPP documents in a local browser (loopback-only `127.0.0.1`/`::1`, zero external dependencies or JS frameworks, strictly read-only with strict `default-src 'none'` CSP):

- **Multi-printer filtering** (`?device=<id>`) and job history sidebar with `COMPLETE`/`PARTIAL`/`FAILED` & clipping badges.
- **Zoom controls** (`Fit`, `50%`, `100%` 1:1 pixelated dots, `150%`, `200%`) and **paginated multi-page navigation** for large documents.
- **Physical geometry metadata** (`width_mm × height_mm`, `dots/mm` + DPI, printable area, backend, render time, printer status at ingest).
- **Exports & bounded inline command preview:** PNG, PDF, SVG (`sandbox` CSP), JSON metadata, raw bytes, and bounded 4 KiB ZPL text / binary hex+ASCII preview.

```python
from virtrig.printing import PrintJobInspectorServer

with PrintJobInspectorServer(store, host="127.0.0.1", port=8765) as inspector:
    print("Inspect virtual print jobs at:", inspector.url)
```

---

## Verification Evidence & Architecture References

- **Ecosystem Research:** [`docs/research/PRINTER_ECOSYSTEM_RESEARCH.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/research/PRINTER_ECOSYSTEM_RESEARCH.md), [`docs/research/DRIVERLESS_PRINTING_ECOSYSTEM.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/research/DRIVERLESS_PRINTING_ECOSYSTEM.md), & [`docs/research/NATIVE_PRINTER_INTEGRATION.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/research/NATIVE_PRINTER_INTEGRATION.md)
- **Open-Source Renderer Comparison:** [`docs/research/PRINT_RENDERER_COMPARISON.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/research/PRINT_RENDERER_COMPARISON.md)
- **Architecture Decision Records:** [`ADR-0007`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0007-virtual-printing-lab-architecture.md) & [`ADR-0008`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0008-driverless-ipp-virtual-printing.md)
- **Verification & Benchmark Reports:** [`PRINT_RENDERING_FIDELITY_REPORT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINT_RENDERING_FIDELITY_REPORT.md), [`PRINT_RENDERING_VERIFICATION_REPORT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINT_RENDERING_VERIFICATION_REPORT.md), [`DRIVERLESS_PRINTING_VERIFICATION_REPORT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/DRIVERLESS_PRINTING_VERIFICATION_REPORT.md), [`VIRTUAL_IPP_SERVER_HARDENING_M38.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/VIRTUAL_IPP_SERVER_HARDENING_M38.md), [`PERFORMANCE_INVESTIGATION_M36_M39_LINUX.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PERFORMANCE_INVESTIGATION_M36_M39_LINUX.md), [`PRINTING_RELIABILITY_REPORT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINTING_RELIABILITY_REPORT.md), [`PRINTING_SECURITY_AUDIT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINTING_SECURITY_AUDIT.md), [`OS_PRINTING_COMPATIBILITY_REPORT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md), & [`CROSS_LANGUAGE_PRINTING_INTEROP_M37.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/CROSS_LANGUAGE_PRINTING_INTEROP_M37.md)
