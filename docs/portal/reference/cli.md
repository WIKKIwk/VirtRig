---
description: "Complete VirtRig CLI command reference (v0.6.0 stable & v0.7.0-rc.4): virtrig init, validate, run, scenario, plugins, import-trace, hardware list/doctor/show, and printing doctor/ipp/thermal/render."
---
# CLI Reference (`virtrig`)

VirtRig installs the `virtrig` CLI entry point (also runnable as `python -m virtrig.cli`).

## Command Summary

| Command | Min Version | Description |
| :--- | :--- | :--- |
| `virtrig --version` (`-V`) | `v0.5.0` | Print installed VirtRig version |
| `virtrig plugins [--json]` | `v0.5.0` | List registered protocols, framers, transports, and fault models |
| `virtrig init <generic_tcp\|modbus_tcp\|modbus_rtu\|mt_sics> [-o FILE] [--force]` | `v0.5.0` (`modbus_rtu`: `v0.7.0-rc.4`) | Scaffold a starter YAML device profile (`modbus_rtu` binds loopback `127.0.0.1:5021` with RTU framing and a `CDAB` `float32` register example) |
| `virtrig validate <config.yaml\|json>` | `v0.5.0` | Strictly validate YAML/JSON syntax, schema (`extra="forbid"`), protocol options, framers, and transport options (exits `1` cleanly with no raw traceback) |
| `virtrig run <config> [--scenario NAME] [--seed INT] [--duration SEC] [--record FILE] [--redact REGEX] [--json-logs]` | `v0.5.0` | Run configured virtual devices; flushes `READY` immediately on stdout for subprocess harnesses |
| `virtrig import-trace <capture> -o <out.jsonl> [--format tshark\|candump] [--device-port PORT \| --request-id HEX --response-id HEX] [--redact REGEX]` | `v0.5.0` (`candump`: `v0.7.0-rc.3`) | Convert authorized `tshark -T json` TCP or `candump` CAN/CAN FD captures into bounded, redacted VirtRig JSONL traces |
| `virtrig hardware list [--category ...] [--platform ...] [--level L1\|L2\|L3] [--json]` | `v0.6.0` | Filter and inspect the bundled 35-provider Hardware Catalog |
| `virtrig hardware doctor [--json]` | `v0.6.0` | Run read-only, zero-privilege OS virtual hardware capability checks (6 states) |
| `virtrig hardware show <solution_id> [--json]` | `v0.6.0` | Print complete verified metadata, privileges, limitations, and test procedure for one provider |
| `virtrig printing doctor [--json]` | `v0.7.0-rc.2` | Read-only check of VirtRig printing extras (`[printing]`, `[printing-ipp]`) and host OS CUPS/IPP tools |
| `virtrig printing ipp [--backend cups\|builtin] [--name ...] [--host 127.0.0.1] [--port 0] [--media a4\|a5\|letter\|legal] [--width-mm W --height-mm H] [--dpi 150] [--max-queued-jobs 16] [--max-documents-per-job 16] [--max-job-bytes N] [--isolate-render\|--no-isolate-render] [--monochrome] [-o DIR] [--inspector] [--register-cups-queue NAME] [--duration SEC]` | `v0.7.0-rc.2` (`--backend builtin`: post-RC4 `main`) | Start a loopback-only virtual IPP printer via upstream CUPS (`--backend cups`, default) or VirtRig's native cross-platform RFC 8010/8011 server (`--backend builtin`, Linux/macOS/Windows, zero CUPS required) with optional read-only browser inspector and automatic job export |
| `virtrig printing thermal [--protocol zpl\|escpos\|tspl] [--port 0] [--media 50x70] [--width-mm W --height-mm H] [--dpi 203 \| --dpmm 8] [--orientation portrait\|landscape] [--pdf] [--svg] [--max-job-bytes N] [-o DIR] [--inspector] [--duration SEC]` | `v0.7.0-rc.4` | Start a loopback TCP virtual thermal printer (`zpl_printer`, `escpos_printer`, or `tspl_printer`) with optional read-only browser inspector and automatic page export |
| `virtrig printing render <file\|-> [--protocol zpl\|escpos\|tspl] [--media 50x70] [--width-mm W --height-mm H] [--dpi 203 \| --dpmm 8] [--orientation portrait\|landscape] [--pdf] [--svg] [--max-job-bytes N] [-o DIR] [--decode-barcodes] [--json]` | `v0.7.0-rc.4` | Render a raw ZPL II, ESC/POS, or TSPL/TSPL2 file offline to PNG/PDF/SVG with physical geometry, explicit diagnostics, and optional independent `zxing-cpp` barcode decoding |

!!! note "Optional Virtual Printing Lab (`v0.7.0-rc.4`)"
    - **Thermal printing (`pip install --pre "virtrig[printing]==0.7.0rc4"`):** registers `zpl_printer`, `escpos_printer`, and `tspl_printer`, and enables `virtrig printing thermal` and `virtrig printing render`.
    - **Driverless IPP printing (`pip install --pre "virtrig[printing-ipp]==0.7.0rc4"`):** adds `VirtualIppPrinter`, `virtrig printing ipp`, and offline PDF/PWG Raster rendering (`render_document_bytes`).

## Common CLI Workflows

```bash
# Inspect host capabilities (v0.6.0+)
virtrig hardware doctor
virtrig hardware list --category serial --level L3
virtrig hardware show virtrig-socketcan

# Validate and run a device with bounded redacted recording (v0.5.0+)
virtrig validate examples/profiles/modbus_tcp.yaml
virtrig run examples/profiles/modbus_tcp.yaml --duration 5 --record session.jsonl

# Unified offline rendering + barcode decode & live TCP virtual printers (main, requires virtrig[printing])
virtrig printing render examples/printing/cli_samples/label_50x70.zpl --protocol zpl --media 50x70 --dpmm 8 --pdf --svg --decode-barcodes -o /tmp/zpl_out --json
virtrig printing render examples/printing/cli_samples/label_50x70.tspl --protocol tspl --media 50x70 --dpmm 8 --pdf --svg --decode-barcodes -o /tmp/tspl_out --json
virtrig printing render examples/printing/cli_samples/receipt_80mm.bin --protocol escpos --media receipt_80mm --dpi 203 --pdf --decode-barcodes -o /tmp/escpos_out --json
virtrig printing thermal --protocol tspl --port 9100 --media 50x70 --dpmm 8 --inspector
# Native cross-platform IPP server (no CUPS required; Linux/macOS/Windows; post-RC4 main, requires virtrig[printing-ipp])
virtrig printing ipp --backend builtin --name "VirtRig-A4" --media a4 --dpi 150 --inspector
virtrig printing ipp --backend builtin --name "VirtRig-Letter" --media letter --dpi 150 -o /tmp/ipp_out
virtrig printing ipp --backend builtin --name "VirtRig-Custom" --width-mm 120 --height-mm 180 --dpi 150 --max-queued-jobs 8
python examples/printing/ipp_builtin_cli_demo.py
```
