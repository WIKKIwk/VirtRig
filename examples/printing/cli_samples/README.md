# Unified Printing CLI Reproducible Samples

> **Version availability:** `virtrig printing doctor` and `virtrig printing ipp` shipped in `v0.7.0-rc.2` / `v0.7.0-rc.3`. The unified `virtrig printing render`, `virtrig printing thermal`, and `--protocol tspl` (`tspl_printer`) features are on `main` (scheduled for the next release after `v0.7.0-rc.3`; not included in published `virtrig==0.7.0rc3`).

All payloads in this directory are **100% synthetic** and contain no proprietary or production data.

## Prerequisites

Install VirtRig from a current `main` checkout with the optional `[printing]` extra:

```bash
pip install -e ".[printing]"
```

## 1. Offline Rendering (`virtrig printing render`)

Render any ZPL II, TSC TSPL/TSPL2, or Epson ESC/POS payload offline to PNG, PDF, and SVG with independent `zxing-cpp` barcode verification:

```bash
# ZPL II — 50x70 mm industrial label at exact 8 dpmm (203.2 DPI)
virtrig printing render examples/printing/cli_samples/label_50x70.zpl \
  --protocol zpl --media 50x70 --dpmm 8 --pdf --svg --decode-barcodes \
  -o /tmp/virtrig_zpl --json

# TSC TSPL/TSPL2 — 50x70 mm industrial label at 300 DPI (or 8/12/24 dpmm)
virtrig printing render examples/printing/cli_samples/label_50x70.tspl \
  --protocol tspl --media 50x70 --dpi 300 --pdf --svg --decode-barcodes \
  -o /tmp/virtrig_tspl --json

# Epson ESC/POS — 80 mm continuous receipt roll at 203 DPI
virtrig printing render examples/printing/cli_samples/receipt_80mm.bin \
  --protocol escpos --media receipt_80mm --dpi 203 --pdf --decode-barcodes \
  -o /tmp/virtrig_escpos --json
```

## 2. Live Loopback TCP Virtual Printers (`virtrig printing thermal`)

Start a loopback-only virtual thermal printer with an optional read-only browser inspector (`--inspector`) and automatic page export (`-o`):

```bash
# Start a virtual TSC TSPL/TSPL2 printer on loopback TCP port 9100 + browser inspector
virtrig printing thermal --protocol tspl --port 9100 --media 50x70 --dpmm 8 \
  --pdf --svg -o /tmp/virtrig_live_tspl --inspector

# In another terminal, send the sample TSPL job over raw TCP
nc 127.0.0.1 9100 < examples/printing/cli_samples/label_50x70.tspl

# Or start ZPL II / ESC/POS virtual printers with the same CLI interface
virtrig printing thermal --protocol zpl --port 9100 --media 50x70 --dpmm 8 --inspector
virtrig printing thermal --protocol escpos --port 9100 --media receipt_80mm --inspector
```

## 3. Resource Limits & Core-Only Safety

```bash
# Enforce a tighter job payload ceiling (1024..33554432 bytes)
virtrig printing render examples/printing/cli_samples/label_50x70.tspl \
  --protocol tspl --max-job-bytes 4096 --json
```

In a core-only installation (without `virtrig[printing]`), `virtrig printing render` and `virtrig printing thermal` exit cleanly with status `1` and an actionable install hint (`pip install "virtrig[printing]"`).
