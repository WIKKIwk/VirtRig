# Multi-Device ERP / MES Packaging & Dispatch Line Example

This runnable example demonstrates a complete **7-device industrial packaging and dispatch station** simulated locally by VirtRig over real loopback TCP sockets—requiring zero physical hardware and zero VirtRig imports inside the protocol client logic (`run_packaging_cycle`):

| Device ID | Protocol | Role |
| :--- | :--- | :--- |
| `weigh-scale` | `mt_sics` | Checkweigher (`S` stable weight readout: `12.500 kg`) |
| `conveyor-plc` | `modbus_tcp` | Conveyor run coil & batch counter holding register |
| `line-energy-meter` | `modbus_tcp` | Single-phase energy telemetry (`FLOAT32` `ABCD`/`CDAB`, PR `#25` layout) |
| `sealer-temp-ctrl` | `modbus_rtu` | Heat-sealer temperature controller (`FramerType.RTU` `CDAB` `float32`, PR `#36` layout) |
| `product-labeler` | `zpl_printer` | `50 × 70 mm` @ `8 dpmm` Zebra ZPL II (`~HS`, `~DG` `:Z64:`, `^XG`, Code 128 + QR) |
| `shipping-labeler` | `tspl_printer` | `100 × 150 mm` @ `8 dpmm` TSC TSPL2 (`<ESC>!?`, Code 128 + QR) |
| `packing-receipt` | `escpos_printer` | `80 mm` Epson ESC/POS (`DLE EOT 1`, batch dispatch slip + QR + cut) |
| `dispatch-ipp-printer` *(optional, `profile_with_ipp.yaml`)* | `ipp_server` | Declarative loopback RFC 8010/8011 A4 IPP/2.0 dispatch manifest printer (`Create-Job` + multi-document `Send-Document`) |

## Run Locally

```bash
# Requires optional printing extras
uv run --extra printing python examples/mes_packaging_line/line_controller.py

# Export rendered PNG + PDF previews to a directory
uv run --extra printing python examples/mes_packaging_line/line_controller.py --out /tmp/mes_line_out

# Optional 8th-device declarative RFC 8011 multi-document IPP A4 dispatch manifest workflow
# (uses profile_with_ipp.yaml through SimulationHarness; keeps profile.yaml unchanged)
uv run --extra printing --extra printing-ipp python examples/mes_packaging_line/line_controller.py --with-ipp --out /tmp/mes_line_out
```

## Validate YAML Profiles

```bash
uv run --extra printing virtrig validate examples/mes_packaging_line/profile.yaml
uv run --extra printing --extra printing-ipp virtrig validate examples/mes_packaging_line/profile_with_ipp.yaml
```
