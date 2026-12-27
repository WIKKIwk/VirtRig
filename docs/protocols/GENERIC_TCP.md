# Generic TCP Protocol Adapter (`generic_tcp`)

## Overview

`GenericTcpAdapter` simulates arbitrary text or binary TCP hardware protocols using declarative YAML/JSON rules, configurable framing, and isolated device state.

For a complete CRLF-framed example, see the [barcode scanner command and PTY guide](../hardware/BARCODE_SCANNER.md).

## Supported Capabilities

- **Framing Modes (`FramingConfig`):**
  - `delimiter` (ASCII or hex byte delimiter, optional `include_delimiter`)
  - `length_prefix` (1-, 2-, or 4-byte unsigned big- or little-endian length prefix)
  - `fixed_length` (constant-size binary/ASCII frames)
  - `raw` (pass-through TCP read chunks up to `max_frame_bytes`)
- **Rule Matching:**
  - Text matching: `exact`, `prefix`, `contains`, `regex` (with named capture groups automatically coercing integer/float strings into `DeviceStateStore`)
  - Binary matching: `match_hex` (`exact`, `prefix`, `contains`)
- **Stateful Responses:**
  - Python `.format_map(...)` templating backed by `DeviceStateStore` and regex captures
  - Declarative `set_state` and `increment_state` updates per matched rule
  - Optional connection greeting banner (`greeting` / `greeting_hex`)
  - Optional `default_response` / `default_response_hex` fallback
  - Optional server-initiated close (`close_connection: true`)
- **Unified Fault Injection:** Supports all transport-layer, protocol-layer (`malformed_payload`), and device-layer (`state_change`) faults.

## Explicitly Unsupported

- TLS/mTLS encryption (planned for a future transport milestone).
- UDP datagram framing.
- Arbitrary embedded Python execution inside YAML rule templates (intentionally excluded for security).
