---
description: "Reference for VirtRig bounded JSONL traffic recording, regex and hex redaction rules, ReplayProtocolAdapter modes, and authorized tshark capture importing."
---
# Traffic Recording, Redaction & Replay Reference

VirtRig provides bounded JSON Lines (`.jsonl`, `schema_version: "1.0"`) recording of simulated-device traffic, regex/hex secret redaction, authorized `tshark -T json` TCP capture import, and deterministic replay.

## Recording Simulated Traffic

```bash
virtrig run examples/profiles/modbus_tcp.yaml \
  --record trace.jsonl \
  --redact "TOKEN=[A-Za-z0-9]+" \
  --record-max-records 10000 \
  --record-max-bytes 10485760
```

- **Resource caps:** `max_records`, `max_file_bytes`, and `max_frame_bytes` prevent runaway disk/memory growth during long CI runs.
- **Redaction:** `RedactionRule` masks matching regex patterns or binary hex sequences across recorded frame payloads and string event metadata before writing to disk.

## Importing Authorized `tshark -T json` Captures

```bash
virtrig import-trace authorized_capture.json -o imported.jsonl \
  --server-port 502 \
  --redact "SECRET=[A-Za-z0-9]+"
```

*Only import network captures you are explicitly authorized to record and test.*

## Bounded Replay (`protocol: replay`)

Configure `ReplayProtocolAdapter` with:
- `trace_path`: Path to the `.jsonl` trace.
- `match_mode`: `"exact_hex"` (match incoming request bytes) or `"sequential"` (return next recorded response in order).
- `cursor_scope`: `"global"` or `"per_connection"`.
- `modbus_mbap_echo_tid`: `true` to rewrite the 2-byte Modbus TCP Transaction ID on replayed responses to match the live client request.

See [Record & Replay Recipe](../recipes/record-and-replay.md) and [`docs/TRAFFIC_RECORDING_AND_REPLAY.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/TRAFFIC_RECORDING_AND_REPLAY.md).
