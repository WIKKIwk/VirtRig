# Traffic Recording, Redaction, and Bounded Replay

## Scope: Simulated-Device Recording vs. Physical-Device TCP Proxy

> **Important architectural distinction:**
> - **What VirtRig records:** `TrafficRecorder` (and CLI `--record`) subscribes to VirtRig's internal `EventBus` and records **simulated-device traffic** (exchanges between a client application and a VirtRig virtual device, plus virtual-device faults and state changes).
> - **What VirtRig is NOT:** VirtRig does **not** act as a transparent MITM TCP proxy sitting between a client and a real physical hardware device (`client <-> proxy <-> physical hardware`). To capture live physical-device traffic, use established network capture/proxy tools (such as `tcpdump`, `Wireshark`/`tshark`, `mitmproxy`, or `socat -x`), sanitize the capture, and convert relevant exchanges to VirtRig's JSONL schema or implement a stateful `ProtocolAdapter`.

---

## Capabilities

1. **Bounded Standard JSON Lines (`.jsonl`) Recording (`TrafficRecorder`, CLI `--record`)**
   - Records timestamped `connection.opened`, `connection.closed`, `frame.received`, `frame.sent`, `frame.dropped`, `fault.triggered`, and `state.changed` events.
   - Each line is a self-contained JSON object (`schema_version: "1.0"`) with relative millisecond offsets (`relative_ms`), full frame hex (`hex`), ASCII preview (`preview`), and metadata — directly inspectable with `jq`, Python, or CI log pipelines.
   - **Resource limits:** Enforces `max_records` (default `100,000`), `max_file_bytes` (default `50 MiB`), and `max_frame_bytes` (default `65,536` bytes) to prevent unbounded disk growth under load. When a limit is reached, further events are dropped cleanly without disrupting the simulation.
2. **Configured Pattern & Byte Redaction (`RedactionRule`, CLI `--redact`)**
   - Supports regex redaction (`pattern`) and exact binary hex-sequence redaction (`hex_pattern`).
   - Applies configured rules to recorded frame bytes **before** writing both `hex` and `preview`, and recursively applies text regex rules to string fields inside non-frame event `data` payloads (such as `state.changed`).
   - **Honest redaction limitations:** Redaction is **best-effort for the configured rules** and does **not** guarantee leak-free sanitization in all scenarios. It cannot detect secrets split across frame boundaries, compressed/base64/encrypted/obfuscated forms that do not match the configured pattern, or formats omitted from `--redact` / `RedactionRule`. Always inspect traces before sharing them externally.
3. **Bounded Replay Adapter (`protocol: replay`)**
   - Loads recorded `(request, response)` exchanges from a `.jsonl` trace file (enforcing `max_trace_bytes`, `max_pairs`, and `max_pending_requests` caps) or inline hex pairs.
   - Supports `match_mode: "exact_hex" | "sequential"` and `cursor_scope: "global" | "per_connection"` (per-connection cursors are cleaned up on `on_disconnect()` to bound memory across repeated sessions).
   - **TCP fragmentation:** Configure the same `framing` mode on the replay device as the recorded device (e.g., `delimiter`, `length_prefix`, `modbus_mbap`, or `modbus_rtu`) so `FrameCodec` reassembles fragmented TCP segments before lookup. (`modbus_mbap` is auto-selected when `modbus_mbap_echo_tid: true`.)
   - Optional `modbus_mbap_echo_tid: true` ignores the 2-byte Modbus TCP Transaction ID during lookup and echoes the live client's Transaction ID into the replayed MBAP response header.

---

## CLI Usage

```bash
# Record a live simulated-device run with regex redaction and explicit bounds
virtrig run device.yaml \
  --record session.jsonl \
  --redact "TOKEN=[A-Za-z0-9_]+" \
  --record-max-records 50000 \
  --record-max-bytes 10485760

# Record a scenario execution
virtrig scenario factory.yaml --name outage_test --record outage.jsonl

# Convert an AUTHORIZED external tshark -T json capture into VirtRig JSONL (zero extra deps)
tshark -r authorized_lab.pcap -Y "tcp.payload && tcp.port == 502" \
  -T json -e frame.time_epoch -e tcp.stream -e tcp.srcport -e tcp.dstport -e tcp.payload \
  > authorized_lab.json
virtrig import-trace authorized_lab.json --device-port 502 -o lab_plc.jsonl --redact "TOKEN=[A-Za-z0-9_]+"
```

> **Authorization & safety notice:** Only capture and import traffic from lab or test devices you are explicitly authorized to monitor. Never capture production OT/ICS networks or sensitive credentials without authorization, and always review imported traces before sharing them.

---

## Import an authorized `candump -l` log

```bash
virtrig import-trace authorized.log --format candump -o lab_can.jsonl \
  --request-id 123 --response-id 18DAF110 --redact SECRET --max-records 5000
```

The default remains `--format tshark` with `--device-port`. For `candump`, supply
both ID lists (repeat each option as needed). IDs are hexadecimal, with or without
`0x`. For example, these lines form one request and response:

```text
(1700000000.123456) vcan0 123#534543524554
(1700000000.125456) vcan0 18DAF110##1AABB
```

- The offline importer needs no CAN hardware, privileges or extra packages. It reads the
  [can-utils log format](https://github.com/linux-can/can-utils/blob/master/candump.c)
  with six fractional timestamp digits and compact [data frames](https://github.com/linux-can/can-utils/blob/master/lib.c).
  Three ID digits mean standard, eight mean extended. Use `#` for Classical CAN or
  `##` followed by one flag digit (0–7, BRS/ESI and optional FDF) for CAN FD.
  The SocketCAN encoder validates lengths and sets FDF for FD frames. An optional
  trailing `R` or `T` describes capture direction and is ignored. RTR and CAN error
  frames, raw DLC suffixes, CAN XL, other extra columns and drop notices are unsupported.
- Direction uses **numeric** IDs, so standard and extended IDs with the same value
  cannot have opposite directions. Request and response sets must be disjoint.
  Other IDs are skipped. Isolate one 1:1 conversation per interface; interfaces can
  interleave. `load_replay_pairs` uses FIFO per interface, not protocol correlation.
  If A times out and B follows, FIFO alone would assign B's reply to A. The importer
  therefore rejects a second request while one is pending and any response without
  a pending request (including extra replies). A final unmatched request, including
  at the record limit, is recorded but produces no replay pair. An unrelated reply
  while a request is pending is indistinguishable from a valid one. No timeout is
  inferred from timestamps. Replay does not model arbitration.
  Live SocketCAN replay requires Linux; use an authorized `vcan0` test setup.
- In Python, `import_candump_log(src, dst, request_ids={0x123}, response_ids={0x18DAF110})`
  defaults to 50 MiB each for `max_input_bytes` and `max_output_bytes`. The positive
  output limit counts serialized JSONL bytes including newlines. Exceeding it aborts
  the import without replacing the destination. Other defaults are `max_records` of 100,000 and
  `max_frame_bytes` of 65,536. Beyond the record limit, only syntax and frame validity are checked.
  Lines over 256 bytes, blank or malformed lines and selected frames too large for the
  configured limit (16 or 72 bytes packed) fail without replacing the output.
- Redact and inspect authorized traces **before committing or sharing**. Rules apply
  to data bytes, not IDs, interface names or SocketCAN headers. In candump mode each
  regex match (including `--redact`) is zeroed in place instead of inserting the
  rule's replacement text. Hex rules also default to zeros; explicit `replacement_hex`
  must match the byte length of `hex_pattern`. Masking can invalidate checksums or
  collapse requests differing only in masked bytes into one `exact_hex` key. Replay
  matches the masked bytes, not the original secret.
- The importer pairs requests and replies separately on each interface.
  During replay, `exact_hex` uses the packed request bytes alone. Identical
  requests on `vcan0` and `vcan1` therefore share a key, even if masking
  made them identical. Use separate traces when the reply depends on the
  interface. [Clarification suggested by @exitliqllm](https://github.com/WIKKIwk/VirtRig/pull/26#issuecomment-7657482149).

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
      cursor_scope: per_connection
      modbus_mbap_echo_tid: true
      loop: true
```

---

## Explicit Replay Boundaries (What Replay Does NOT Solve)

Per `docs/research/UNSOLVED_PROBLEMS.md`, capture replay is **not** a substitute for stateful protocol adapters:

- **Dynamic cryptographic nonces, challenge-response auth, and TLS sessions** cannot be replayed from static captures.
- **Rolling counters, sequence numbers, and recomputed protocol CRCs** (e.g., proprietary frames with embedded sequence counters + checksums) will not match arbitrary client mutations unless handled by a real protocol adapter.
- **Hidden device state transitions** (e.g., writing register `X` and expecting subsequent reads of register `X` to return the newly written arbitrary value) require a stateful adapter (`modbus_tcp`, `modbus_rtu`, `mt_sics`, or a custom `ProtocolAdapter` plugin).

Use `replay` for deterministic golden-trace regression tests and reproducing captured protocol quirks; use stateful `ProtocolAdapter` implementations for dynamic state machines.
