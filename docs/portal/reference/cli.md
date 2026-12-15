---
description: "Complete VirtRig CLI command reference (v0.6.0 stable & v0.7.0-rc.3): virtrig init, validate, run, scenario, plugins, import-trace, hardware list/doctor/show, and printing doctor/ipp/thermal/render."
---
# CLI Reference (`virtrig`)

VirtRig installs the `virtrig` CLI entry point (also runnable as `python -m virtrig.cli`).

## Command Summary

| Command | Min Version | Description |
| :--- | :--- | :--- |
| `virtrig --version` (`-V`) | `v0.5.0` | Print installed VirtRig version |
| `virtrig plugins [--json]` | `v0.5.0` | List registered protocols, framers, transports, and fault models |
| `virtrig init <generic_tcp\|modbus_tcp\|mt_sics> [-o FILE] [--force]` | `v0.5.0` | Scaffold a starter YAML device profile |
| `virtrig validate <config.yaml\|json>` | `v0.5.0` | Strictly validate YAML/JSON syntax, schema (`extra="forbid"`), protocol options, framers, and transport options (exits `1` cleanly with no raw traceback) |
| `virtrig run <config> [--scenario NAME] [--seed INT] [--duration SEC] [--record FILE] [--redact REGEX] [--json-logs]` | `v0.5.0` | Run configured virtual devices; flushes `READY` immediately on stdout for subprocess harnesses |
| `virtrig import-trace <capture> -o <out.jsonl> [--format tshark\|candump] [--device-port PORT \| --request-id HEX --response-id HEX] [--redact REGEX]` | `v0.5.0` (`candump`: `v0.7.0-rc.3`) | Convert authorized `tshark -T json` TCP or `candump` CAN/CAN FD captures into bounded, redacted VirtRig JSONL traces |
| `virtrig hardware list [--category ...] [--platform ...] [--level L1\|L2\|L3] [--json]` | `v0.6.0` | Filter and inspect the bundled 35-provider Hardware Catalog |
| `virtrig hardware doctor [--json]` | `v0.6.0` | Run read-only, zero-privilege OS virtual hardware capability checks (6 states) |
| `virtrig hardware show <solution_id> [--json]` | `v0.6.0` | Print complete verified metadata, privileges, limitations, and test procedure for one provider |
| `virtrig printing doctor [--json]` | `v0.7.0-rc.2` | Read-only check of VirtRig printing extras (`[printing]`, `[printing-ipp]`) and host OS CUPS/IPP tools |
| `virtrig printing ipp [--name ...] [--port 0] [--media a4] [--dpi 150] [--inspector] [--register-cups-queue NAME] [--duration SEC]` | `v0.7.0-rc.2` | Start a loopback-only virtual IPP printer with optional read-only browser inspector and opt-in temporary CUPS queue |
| `virtrig printing thermal [--protocol zpl\|escpos] [--port 0] [--media 50x70] [--width-mm W --height-mm H] [--dpi 203 \| --dpmm 8] [--orientation portrait\|landscape] [--pdf] [--svg] [-o DIR] [--inspector] [--duration SEC]` | `main` *(post-`v0.7.0-rc.3`)* | Start a loopback TCP virtual thermal printer (`zpl_printer` or `escpos_printer`) with optional read-only browser inspector and automatic page export |
| `virtrig printing render <file\|-> [--protocol zpl\|escpos] [--media 50x70] [--width-mm W --height-mm H] [--dpi 203 \| --dpmm 8] [--orientation portrait\|landscape] [--pdf] [--svg] [-o DIR] [--decode-barcodes] [--json]` | `main` *(post-`v0.7.0-rc.3`)* | Render a raw ZPL II or ESC/POS file offline to PNG/PDF/SVG with physical geometry, explicit diagnostics, and optional independent `zxing-cpp` barcode decoding |

!!! note "Optional Virtual Printing Lab (`v0.7.0-rc.3`)"
    Installing `pip install --pre "virtrig[printing]==0.7.0rc3"` automatically registers `zpl_printer` and `escpos_printer` protocol adapters (visible in `virtrig plugins --json` and runnable via `virtrig run` or the Python SDK). Installing `pip install --pre "virtrig[printing-ipp]==0.7.0rc3"` adds `VirtualIppPrinter` and `render_document_bytes` under `virtrig.printing`.

## Common CLI Workflows

```bash
# Inspect host capabilities (v0.6.0+)
virtrig hardware doctor
virtrig hardware list --category serial --level L3
virtrig hardware show virtrig-socketcan

# Validate and run a device with bounded redacted recording (v0.5.0+)
virtrig validate examples/profiles/modbus_tcp.yaml
virtrig run examples/profiles/modbus_tcp.yaml --duration 5 --record session.jsonl

# Offline ZPL II rendering, barcode verification, and live loopback thermal printer (main, requires virtrig[printing])
virtrig printing render label.zpl --media 70x100 --dpmm 8 --pdf --decode-barcodes -o ./out --json
virtrig printing thermal --protocol zpl --port 9100 --media 70x100 --dpmm 8 --inspector
```
