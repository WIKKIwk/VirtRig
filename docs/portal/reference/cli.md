---
description: "Complete VirtRig CLI command reference (v0.6.0 stable & v0.7.0-rc.1): virtrig init, validate, run, scenario, plugins, import-trace, and hardware list/doctor/show."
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
| `virtrig import-trace <capture.json> -o <out.jsonl> [--server-port PORT] [--redact REGEX]` | `v0.5.0` | Convert authorized `tshark -T json` TCP captures into redacted VirtRig JSONL traces |
| `virtrig hardware list [--category ...] [--platform ...] [--level L1\|L2\|L3] [--json]` | `v0.6.0` | Filter and inspect the bundled 35-provider Hardware Catalog |
| `virtrig hardware doctor [--json]` | `v0.6.0` | Run read-only, zero-privilege OS virtual hardware capability checks (6 states) |
| `virtrig hardware show <solution_id> [--json]` | `v0.6.0` | Print complete verified metadata, privileges, limitations, and test procedure for one provider |
| `virtrig printing doctor [--json]` | `main` *(upcoming `v0.7.0`)* | Read-only check of VirtRig printing extras (`[printing]`, `[printing-ipp]`) and host OS CUPS/IPP tools |
| `virtrig printing ipp [--name ...] [--port 0] [--media a4] [--dpi 150] [--inspector] [--register-cups-queue NAME] [--duration SEC]` | `main` *(upcoming `v0.7.0`)* | Start a loopback-only virtual IPP printer with optional read-only browser inspector and opt-in temporary CUPS queue |

!!! note "Optional Virtual Printing Lab (`v0.7.0-rc.1`)"
    Installing `virtrig[printing]==0.7.0rc1` automatically registers `zpl_printer` and `escpos_printer` protocol adapters (visible in `virtrig plugins --json` and runnable via `virtrig run` or the Python SDK). Installing `virtrig[printing-ipp]==0.7.0rc1` adds `VirtualIppPrinter` and `render_document_bytes` under `virtrig.printing`.

## Common CLI Workflows

```bash
# Inspect host capabilities (v0.6.0+)
virtrig hardware doctor
virtrig hardware list --category serial --level L3
virtrig hardware show virtrig-socketcan

# Validate and run a device with bounded redacted recording (v0.5.0+)
virtrig validate examples/profiles/modbus_tcp.yaml
virtrig run examples/profiles/modbus_tcp.yaml --duration 5 --record session.jsonl
```
