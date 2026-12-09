---
description: "VirtRig Virtual Printing Lab: optional offline ZPL II and Epson ESC/POS virtual printers with exact physical media dimensions, PNG/PDF/SVG rendering, independent barcode verification, and fault simulation."
---
# Virtual Printing Lab

**VirtRig Virtual Printing Lab** (`virtrig[printing]`) lets ERP, MES, WMS, POS, and logistics developers test real printing code over real TCP (`9100`) and POSIX virtual serial (`pty`) endpoints—**rendering actual physical-dimension labels and receipts offline** so you can visually inspect output, verify barcode decodability, catch clipping bugs, and test paper-out or cover-open recovery without physical printers.

!!! info "Optional Subsystem & Zero Core Bloat"
    Virtual Printing Lab is an **optional extra** (`pip install "virtrig[printing]"`). Installing core `virtrig` continues to pull only `pydantic`, `PyYAML`, and `pymodbus` with zero imaging or barcode libraries. All optional rendering dependencies are permissive, offline, cross-platform wheels (`pillow`, `python-barcode`, `segno`, `zxing-cpp`) with `0` external API calls.

---

## Install Optional Printing Support

```bash
pip install "virtrig[printing]"
```

| Optional Package | Tested Version | License | Role in Virtual Printing Lab |
| :--- | :---: | :--- | :--- |
| **`pillow`** | `13.0.0` | `MIT-CMU` | Monochrome raster compositing, scalable FreeType fonts, PNG & PDF export |
| **`python-barcode`** | `0.16.1` | `MIT` | Pure-Python 1D barcode encoding (Code 128, Code 39, EAN-13, UPC-A) |
| **`segno`** | `1.6.6` | `BSD-3-Clause` | Pure-Python ISO/IEC 18004 QR Code encoding |
| **`zxing-cpp`** | `3.2.1` | `Apache-2.0` | Data Matrix encoding + **independent C++ barcode decoder** for automated assertions |

---

## Supported Printer Languages & Verified Command Subsets

VirtRig distinguishes **verified subsets** from full manufacturer firmware emulation. Any unsupported command is **never silently ignored**—it emits an explicit `UNSUPPORTED_COMMAND` diagnostic and marks the job `RenderCompleteness.PARTIAL`.

| Protocol Adapter | Backend | Supported Verified Command Subset | Verified Clients & Transports | Known Limitations |
| :--- | :--- | :--- | :--- | :--- |
| **`zpl_printer`** (ZPL II subset) | `PillowZplBackend` (`PNG`, `PDF`, `SVG`) | `^XA`/`^XZ`, `^PW`, `^LL`, `^LH`, `^FO`, `^FT`, `^CF`, `^A` (`N`/`R`/`I`/`B`), `^FD`, `^FS`, `^FB`, `^FH`, `^FR`, `^GB`, `^GC`, `^GF` (`A`/`B`), `^BY`, `^BC` (Code 128), `^B3` (Code 39), `^BE` (EAN-13), `^BU` (UPC-A), `^BQ` (QR Code), `^BX` (Data Matrix), `^PQ`, `^CI28` (UTF-8), `^FX` | Raw TCP (`127.0.0.1`), POSIX PTY, unmodified **`simple-zpl2==0.3.0`** | Approximates Zebra fonts with FreeType; host-file commands (`^DF`/`^XG`/`^XF`) rejected for isolation; does not emulate Link-OS firmware or physical printhead burn. |
| **`escpos_printer`** (Epson ESC/POS subset) | `PillowEscPosBackend` (`PNG`, `PDF`) | `ESC @`, `ESC a` (align), `ESC E` (bold), `ESC -` (underline), `ESC M`, `ESC !`, `GS !` (size), `GS B` (invert), `ESC d`/`LF`/`ESC J` (feed), `ESC t` (codepages), `GS v 0` (raster bitmap), `GS h`/`GS w`/`GS H`/`GS k` (Code 128, Code 39, EAN-13, UPC-A), `GS ( k` (QR Code), `GS V` (cut), `DLE EOT 1..4` (real-time status) | Raw TCP (`127.0.0.1`), POSIX PTY, unmodified **`python-escpos==3.1`** (`Network`) | Dynamic continuous roll height capped by `max_height_mm`; does not emulate model-specific EEPROM NV logos or hardware cutter micro-timing. |

> **Out of Scope for Built-in Renderers:** TSPL2, EPL2, CPCL, HP PCL 5/6, PostScript, PDF Direct Printing, and OS-native USB/IPP driver enumeration. For IPP Everywhere workflows, pair VirtRig with Apache-2.0 external providers such as PWG `ippsample` (`ippserver`), `PAPPL`, or `LPrint` listed in the [Hardware Hub](index.md).

---

## Physical Media Presets & Resolution Math

Supported presets (`MediaConfig.preset(name, dpi=...)`) plus arbitrary custom millimeter dimensions, margins, portrait/landscape orientation, gap & black-mark sensing, and native `dpmm` pitches (`8`, `12`, `24`):

| Preset Name | Physical Size | Media Mode | `203 DPI` Pixels | `300 DPI` Pixels | `600 DPI` Pixels |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `30x20` | `30 × 20 mm` | Gap label (`2 mm`) | `240 × 160` | `354 × 236` | `709 × 472` |
| `40x30` | `40 × 30 mm` | Gap label (`2 mm`) | `320 × 240` | `472 × 354` | `945 × 709` |
| `50x70` | `50 × 70 mm` | Gap label (`3 mm`) | `400 × 559` | `591 × 827` | `1181 × 1654` |
| `100x150` | `100 × 150 mm` | Gap label (`3 mm`) | `799 × 1199` | `1181 × 1772` | `2362 × 3543` |
| `receipt_58mm` | `58 mm` roll (`48 mm` printable) | Continuous receipt | `464 × dynamic` | `685 × dynamic` | `1370 × dynamic` |
| `receipt_80mm` | `80 mm` roll (`72 mm` printable) | Continuous receipt | `639 × dynamic` | `945 × dynamic` | `1890 × dynamic` |
| `a4` / `a5` | `210 × 297 mm` / `148 × 210 mm` | Cut sheet | `1678 × 2374` / `1183 × 1678` | `2480 × 3508` / `1748 × 2480` | *(clamped by `max_pixels`)* |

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

### 2. Synthetic Retail POS Receipt (`80 mm` Continuous Roll, Epson ESC/POS, `203 DPI`)

Run locally:

```bash
uv run --extra printing python examples/printing/pos_receipt_demo.py --out /tmp/pos_demo
```

![Synthetic 80mm ESC/POS Retail Receipt at 203 DPI](../assets/printing/pos_receipt_80mm_203dpi.png)

---

## Quick Automated Print Testing Example (`pytest`)

```python
import socket
from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, TransportConfig
from virtrig.printing import PrintAssertions, PrinterStatus, PrintJobStore, get_printer_store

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

    # Simulate paper-out fault and recovery
    sim.set_state("shipping-zpl", {"printer_status": PrinterStatus.MEDIA_OUT.value})
```

### Optional Read-Only Local Print Inspector

To inspect captured labels, diagnostics, and raw command bytes in a local browser (loopback-only `127.0.0.1`, zero external dependencies, strictly read-only):

```python
from virtrig.printing import PrintJobInspectorServer

with PrintJobInspectorServer(store, host="127.0.0.1", port=8765) as inspector:
    print("Inspect virtual print jobs at:", inspector.url)
```

---

## Verification Evidence & Architecture References

- **Ecosystem Research:** [`docs/research/PRINTER_ECOSYSTEM_RESEARCH.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/research/PRINTER_ECOSYSTEM_RESEARCH.md)
- **Open-Source Renderer Comparison:** [`docs/research/PRINT_RENDERER_COMPARISON.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/research/PRINT_RENDERER_COMPARISON.md)
- **Architecture Decision Record:** [`docs/decisions/ADR-0007-virtual-printing-lab-architecture.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0007-virtual-printing-lab-architecture.md)
- **Verification & Benchmark Report:** [`docs/audits/PRINT_RENDERING_VERIFICATION_REPORT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINT_RENDERING_VERIFICATION_REPORT.md)
