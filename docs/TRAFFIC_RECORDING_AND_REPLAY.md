# Traffic Recording, Redaction, and Bounded Replay

## Overview

VirtRig provides zero-dependency traffic recording and bounded replay built directly on `EventBus` and Python's standard `json` module:

1. **Standard JSON Lines (`.jsonl`) Recording (`TrafficRecorder`, CLI `--record`)**
   - Records timestamped `connection.opened`, `connection.closed`, `frame.received`, `frame.sent`, `frame.dropped`, `fault.triggered`, and `state.changed` events.
   - Each line is a self-contained JSON object (`schema_version: "1.0"`) with relative millisecond offsets (`relative_ms`), full frame hex (`hex`), safe ASCII preview (`preview`), and metadata — directly inspectable with `jq`, Python, or CI log collectors.
2. **Leak-Free Redaction (`RedactionRule`, CLI `--redact`)**
   - Supports regex redaction (`pattern`) and exact binary hex-sequence redaction (`hex_pattern`).
   - Redacts the underlying raw bytes **before** encoding both `hex` and `preview`, preventing accidental credential or serial-number leakage in hex fields.
3. **Bounded Replay Adapter (`protocol: replay`)**
   - Replays recorded `(request, response)` exchanges from a `.jsonl` trace file (or inline hex pairs) in `exact_hex` or `sequential` mode.
   - Optional `modbus_mbap_echo_tid: true` ignores the 2-byte Modbus TCP Transaction ID during lookup and echoes the live client's Transaction ID into the replayed MBAP response header.

---

## CLI Usage

```bash
# Record a live simulation run with regex redaction
virtrig run device.yaml --record session.jsonl --redact "TOKEN=[A-Za-z0-9]+"

# Record a scenario execution
virtrig scenario factory.yaml --name outage_test --record outage.jsonl
```

---

## YAML Replay Profile Example

```yaml
devices:
  - id: replayed-plc
    protocol: replay
    transport:
      type: tcp
      host: 127.0.0.1
      port: 15020
    protocol_options:
      trace_path: session.jsonl
      source_device_id: plc-1
      match_mode: exact_hex
      modbus_mbap_echo_tid: true
      loop: true
```

---

## Explicit Replay Boundaries (What Replay Does NOT Solve)

Per `docs/research/UNSOLVED_PROBLEMS.md`, raw capture replay is **not** a substitute for stateful protocol adapters:

- **Dynamic cryptographic nonces, challenge-response auth, and TLS sessions** cannot be replayed from static captures.
- **Rolling counters, sequence numbers, and recomputed protocol CRCs** (e.g., proprietary frames with embedded sequence counters + checksums) will not match arbitrary client mutations unless handled by a real protocol adapter.
- **Hidden device state transitions** (e.g., writing register `X` and expecting subsequent reads of register `X` to return the newly written arbitrary value) require a stateful adapter (`modbus_tcp`, `modbus_rtu`, `mt_sics`, or a custom `ProtocolAdapter` plugin).

Use `replay` for deterministic golden-trace regression tests and reproducing captured protocol quirks; use stateful `ProtocolAdapter` implementations for dynamic state machines.
