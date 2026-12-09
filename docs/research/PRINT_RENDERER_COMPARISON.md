# Open-Source Print Renderer & Emulation Comparison

**Evaluation Date:** 2026-12-09  
**Target License Compatibility:** Apache-2.0 (VirtRig core and optional extras must remain permissive; zero GPL/AGPL/LGPL dependencies in `pyproject.toml`).  
**Hard Constraints:** Offline-only (zero external cloud rendering APIs such as Labelary), zero new mandatory dependencies in VirtRig core, cross-platform (Linux, macOS, Windows), bounded CPU/RAM/disk.

---

## 1. Candidate Evaluation Matrix

All versions, licenses, star counts, and maintenance dates were verified directly against upstream GitHub API and PyPI metadata on `2026-12-09`.

| Candidate | Domain / Role | License | Apache-2.0 Compatible? | Maintenance (Last Push / Version) | Offline & Cross-Platform | Runtime / Integration Footprint | Decision for VirtRig |
| :--- | :--- | :--- | :---: | :--- | :---: | :--- | :--- |
| **`Pillow`** (`python-pillow/Pillow`) | Raster compositing, FreeType scalable fonts, PNG & PDF export | `MIT-CMU` | **Yes** | Active (`2026-12-09`, `13.0.0`, 14k stars) | Yes (`82` prebuilt wheels) | Python wheel, zero external binaries | **ADOPT** (`virtrig[printing]` raster & PNG/PDF backend) |
| **`zxing-cpp`** (`zxing-cpp/zxing-cpp`) | 1D/2D barcode decoding & Data Matrix/1D/2D encoding | `Apache-2.0` | **Yes** | Active (`2026-12-09`, `3.2.1`, 2.1k stars) | Yes (`24` prebuilt wheels) | Single C++ wheel, zero OS libs | **ADOPT** (`virtrig[printing]` Data Matrix encoder + **independent barcode decoder** for automated tests) |
| **`python-barcode`** (`WhyNotHugo/python-barcode`) | Pure-Python 1D barcode generation (Code 128, Code 39, EAN-13, UPC-A) | `MIT` | **Yes** | Active (`2026-11-02`, `0.16.1`, 656 stars) | Yes (pure Python) | Tiny pure-Python wheel | **ADOPT** (`virtrig[printing]` 1D encoder — independent from `zxing-cpp` decoder) |
| **`segno`** (`heuer/segno`) | Pure-Python ISO/IEC 18004 QR Code encoder | `BSD-3-Clause` | **Yes** | Active (`2026-07-23`, `1.6.6`, 825 stars) | Yes (pure Python) | Zero-dependency pure-Python wheel | **ADOPT** (`virtrig[printing]` QR encoder — independent from `zxing-cpp` decoder) |
| **`BinaryKits.Zpl`** (`BinaryKits/BinaryKits.Zpl`) | Full C#/.NET ZPL II parser & local SkiaSharp viewer | `MIT` | **Yes** | Active (`2026-08-21`, 414 stars) | Yes (requires `.NET` SDK) | Heavyweight `.NET` runtime + NuGet + SkiaSharp native libs | **OPTIONAL EXTERNAL BACKEND** — Support via pluggable `RenderBackend` / subprocess adapter when `.NET` is installed; do not require `.NET` in Python installs |
| **`python-escpos`** (`python-escpos/python-escpos`) | Unmodified Python ESC/POS POS client | `MIT` | **Yes** | Active (`2026-12-09`, `3.1`, 1.3k stars) | Yes | Pure Python client (encoder, not renderer) | **VERIFY AS CLIENT** — Use as unmodified external client in live TCP integration tests |
| **`simple-zpl2`** (`simple-zpl2`) | Pure-Python ZPL II label builder | `MIT` | **Yes** | Stable (`0.3.0`) | Yes | Pure Python client (generator, not renderer) | **VERIFY AS CLIENT** — Suitable independent ZPL generator for tests |
| **`receiptline`** (`receiptline/receiptline`) | Receipt Markdown -> ESC/POS or SVG | `Apache-2.0` | **Yes** | Active (`2026-07-31`, 781 stars) | Yes (Node.js) | Node.js runtime; parses ReceiptLine markup, **not** raw ESC/POS bytes | **DOCUMENT ONLY** — Useful companion generator, not a raw ESC/POS wire decoder |
| **`istopwg/ippsample`** & **`michaelrsweet/pappl`** / **`lprint`** | Official PWG IPP Everywhere server (`ippserver`) & CUPS Printer Application framework (`lprint` for labels) | `Apache-2.0` | **Yes** | Active (`2026-11` / `2026-12`, 250–362 stars) | Linux/macOS C build | Native C compilation / system package | **EXTERNAL PROVIDER** — Reuse as external IPP Everywhere provider (already cataloged in VirtRig Hardware Hub); do not reimplement IPP in Python |
| **`pypdfium2`** (`pypdfium2-team/pypdfium2`) | Offline PDF rasterizer (Google PDFium) | `Apache-2.0` / `BSD-3-Clause` | **Yes** | Active (`2026-12-07`, `5.15.2`, 879 stars) | Yes (`22` prebuilt wheels) | ~15 MB native PDFium wheel | **FUTURE EXTRA** — Best permissive candidate for optional PDF Direct Printing backend (`virtrig[printing-pdf]`) |
| **`zplgrf`** (`1.6.0`) | Python ZPL GRF image conversion | `GPLv3` | **No** | Low activity | Partial (sdist only) | Copyleft license | **REJECT** (GPLv3 incompatible with Apache-2.0) |
| **`zpl`** (`0.1.13`) | Python ZPL wrapper + online Labelary preview | `AGPLv3` | **No** | Stale | Requires Labelary API for preview | Copyleft + cloud leak | **REJECT** (AGPLv3 + external API dependency) |
| **`zebrafy`** (`2.0.0`) | Image/PDF -> ZPL converter | `LGPL-3.0` | **No** | Active | Yes | Image-to-ZPL only (not ZPL-to-PNG renderer) | **REJECT** (LGPL + wrong direction) |
| **Ghostscript / GhostPDL / MuPDF / Poppler** | PostScript, PCL, PDF interpreters | `AGPL-3.0` / `GPL-2.0/3.0` | **No** | Active | Native binaries | Heavy copyleft binaries + PostScript security surface | **REJECT FOR CORE** (Only via isolated external user-managed containers if ever needed) |
| **Labelary HTTP API** | Hosted ZPL -> PNG/PDF web service | Proprietary SaaS | **No** | Hosted service | Online only | Uploads private labels over Internet | **REJECT** (Violates offline & zero-exfiltration policy) |

---

## 2. MVP Selection Rationale

1. **Zero core bloat:** Adding `[project.optional-dependencies] printing = ["pillow>=11.0,<14", "python-barcode>=0.15,<1", "segno>=1.6,<2", "zxing-cpp>=2.3,<4"]` preserves VirtRig's exact 3 core runtime dependencies (`pydantic`, `PyYAML`, `pymodbus`).
2. **Independent barcode verification:** Generating 1D barcodes via `python-barcode` (MIT) and QR codes via `segno` (BSD-3-Clause), while verifying rendered PNG pixels with **`zxing-cpp`** (Apache-2.0 C++ decoder), avoids circular "self-grading" tests — every generated barcode is decoded from the final rendered label/receipt pixels by an independent upstream library. `zxing-cpp` additionally provides zero-OS-dependency Data Matrix encoding and decoding across Linux, macOS, and Windows.
3. **Both Priority A protocols covered cleanly offline:**
   - **ZPL II Verified Subset (`zpl_printer`):** Full local parser + physical media coordinate engine + Pillow rasterizer (`PNG`, `PDF`, `SVG`) supporting `^XA`/`^XZ`, `^PW`, `^LL`, `^LH`, `^FO`, `^FT`, `^CF`, `^A`, `^FD`, `^FS`, `^FB`, `^GB`, `^GC`, `^GF`, `^BY`, `^BC` (Code 128), `^B3` (Code 39), `^BE` (EAN-13), `^BU` (UPC-A), `^BQ` (QR Code), `^BX` (Data Matrix), `^FR` (reverse/invert), `^PQ` (copies), `^CI` (UTF-8), `^FX` (comments), and explicit diagnostics for unsupported commands.
   - **Epson ESC/POS Verified Subset (`escpos_printer`):** Full local byte-stream parser + dynamic-height continuous roll Pillow rasterizer (`PNG`, `PDF`) supporting `ESC @`, `ESC a` (align), `ESC E` (bold), `ESC -` (underline), `ESC !` / `GS !` (size), `GS B` (reverse), `ESC d` / `LF` (feeds), `GS v 0` (raster bitmaps), `GS k` (Code 128 / Code 39 / EAN-13 / UPC-A), `GS ( k` (QR Code), `GS V` (cut), `DLE EOT n` (real-time status), and explicit diagnostics for unsupported escape sequences.
4. **Honest accuracy boundary:** Built-in Pillow backends provide **deterministic simulated rendering** verified for physical pixel dimensions, layout positioning, clipping detection, and independent barcode decodability — not bit-identical emulation of proprietary Zebra or Epson ROM fonts. Pluggable backend interfaces (`RenderBackend`) allow users with `.NET` (`BinaryKits.Zpl`) or external IPP servers (`ippsample`/`lprint`) to cross-check against additional reference renderers.
