---
description: "Record bounded JSONL hardware traces with regex redaction, import authorized tshark -T json TCP captures, and replay deterministic sessions in VirtRig v0.6.0."
---
# Recipe: Record, Redact & Replay Hardware Traffic

## 1. Real Developer Problem
Reproducing intermittent protocol bugs from CI or authorized lab sessions often requires capturing exact request/response byte sequences, redacting sensitive identifiers or tokens before sharing traces, and replaying them deterministically in automated tests.

## 2. Required VirtRig Version & Supported OS
- **Minimum Version:** `v0.5.0` (Stable)
- **Supported Operating Systems:** Linux, macOS, Windows

## 3. Minimal YAML Configuration (`protocol: replay`)

```yaml
seed: 42
devices:
  - id: replay-plc
    protocol: replay
    transport:
      type: tcp
      host: 127.0.0.1
      port: 15025
    framing:
      mode: modbus_mbap
    protocol_options:
      trace_path: session.jsonl
      match_mode: exact_hex       # or `sequential`
      cursor_scope: per_connection
      modbus_mbap_echo_tid: true  # echoes client's live Modbus Transaction ID
```

## 4. Installation & Execution

```bash
pip install virtrig

# Step 1: Record simulated-device traffic with regex redaction
virtrig run examples/profiles/modbus_tcp.yaml \
  --record session.jsonl \
  --redact "SECRET=[A-Za-z0-9]+" \
  --record-max-records 5000

# Optional: Import an authorized external `tshark -T json` TCP capture
virtrig import-trace authorized_capture.json -o imported.jsonl \
  --server-port 502 --redact "TOKEN=[A-Za-z0-9]+"

# Step 2: Replay the bounded JSONL trace locally
virtrig validate replay_plc.yaml
virtrig run replay_plc.yaml
```

## 5. Independent Client Example (Zero VirtRig Imports)

Connect any standard TCP or Modbus TCP client (`pymodbus`, `libmodbus`, `nc`) to `127.0.0.1:15025`; `ReplayProtocolAdapter` matches incoming request frames against recorded `(request, response)` pairs and echoes live Modbus Transaction IDs when `modbus_mbap_echo_tid: true`.

## 6. Expected Output

```text
RECORDED 12 record(s) to session.jsonl (redacted_matches=0, truncated=False)
```

Each JSONL line follows `schema_version: "1.0"` with bounded payload sizes and masked secrets.

## 7. Failure Simulation Example

Combine `protocol: replay` with any standard `FaultRuleConfig` (`delay`, `partial_response`, `disconnect`, `drop_response`) to replay a recorded session under degraded network conditions.

## 8. Troubleshooting
- **Modbus client rejects replayed Transaction ID:** Enable `modbus_mbap_echo_tid: true` so the 2-byte MBAP Transaction ID matches each new client request.
- **Capture file rejected as too large:** Bounded caps (`max_records`, `max_file_bytes`, `max_frame_bytes`) protect CI memory; increase explicitly only for trusted captures.

## 9. Limitations
- VirtRig records *simulated-device* traffic or imports authorized `tshark -T json` captures; it is **not** a physical-wire MITM proxy.
- `socat -v -x` ([Issue #6](https://github.com/WIKKIwk/VirtRig/issues/6)) and `candump -l` ([Issue #16](https://github.com/WIKKIwk/VirtRig/issues/16)) capture importers are open community tasks.

## 10. Source References
- [`docs/TRAFFIC_RECORDING_AND_REPLAY.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/TRAFFIC_RECORDING_AND_REPLAY.md)
- [`tests/test_recording_and_replay.py`](https://github.com/WIKKIwk/VirtRig/blob/main/tests/test_recording_and_replay.py)
