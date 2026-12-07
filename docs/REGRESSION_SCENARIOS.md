# Real-World Regression Scenario Library

> **Important methodological distinction:** Each scenario below reproduces a **documented wire-level communication failure** reported by real developers (e.g., temporary TCP refusal, chunked/truncated Modbus responses, mismatched MBAP Transaction IDs, corrupted RTU CRC-16, abrupt disconnects, multi-register endianness mismatches, or serial stalls). It does **not** claim to reproduce the exact internal bug of a specific historical upstream software release (such as an old Node-RED FSM bug or a specific Home Assistant core version). Use these scenarios to verify that **your** client application handles each failure mode cleanly.

---

## Scenario Index (`examples/regression_scenarios/`)

| # | Scenario File | Failure Category | Cited Source Issue(s) | Platforms | Limitations |
| :---: | :--- | :--- | :--- | :--- | :--- |
| 1 | `modbus_outage_reconnect.yaml` | Timeout & reconnect recovery | [`node-red-contrib-modbus#6`](https://github.com/BiancoRoyal/node-red-contrib-modbus/issues/6), [`pyserial#887`](https://github.com/pyserial/pyserial/issues/887) | Linux, macOS, Windows | Simulates OS-level `ConnectionRefusedError` and same-port rebind; does not simulate L2/L3 network partitions (SYN blackholes). |
| 2 | `modbus_partial_and_truncated.yaml` | Partial TCP frames & truncated PDUs | [`pymodbus#2193`](https://github.com/pymodbus-dev/pymodbus/issues/2193), [`aldas/modbus-tcp-client#61`](https://github.com/aldas/modbus-tcp-client/issues/61) | Linux, macOS, Windows | Simulates chunked TCP delivery (`partial_response`) and truncated response bytes (`malformed_payload`); OS TCP stack may coalesce adjacent chunks under load. |
| 3 | `modbus_invalid_and_mismatched_response.yaml` | Invalid Modbus responses & mismatched TID | [`pymodbus#2371`](https://github.com/pymodbus-dev/pymodbus/issues/2371), [`node-red-contrib-modbus#541`](https://github.com/BiancoRoyal/node-red-contrib-modbus/issues/541), [`home-assistant/core#138077`](https://github.com/home-assistant/core/issues/138077) | Linux, macOS, Windows | Injects explicit mismatched MBAP Transaction ID (`0x9999`) and unexpected length payloads; does not synthesize arbitrary vendor-proprietary framing dialects. |
| 4 | `modbus_rtu_corrupted_crc.yaml` | Corrupted RTU CRC-16 & multi-command session | MODBUS Serial Line V1.02 §2.5.1.2, [`pymodbus#629`](https://github.com/pymodbus-dev/pymodbus/issues/629), [`libmodbus#192`](https://github.com/stephane/libmodbus/issues/192) | Linux, macOS, Windows | Runs RTU-over-TCP; validates CRC-16 silent discard on bad client frames and corrupted server CRC detection; does not emulate RS-485 `t3.5` inter-frame silence. |
| 5 | `unexpected_disconnect_and_restart.yaml` | Unexpected `RST` disconnect & device restart | [`toxiproxy#465`](https://github.com/Shopify/toxiproxy/issues/465), [`toxiproxy#479`](https://github.com/Shopify/toxiproxy/issues/479) | Linux, macOS, Windows | Reproduces abrupt `before_response` socket abort + `state.reset()` (controller reboot); does not simulate hardware boot-loader timing. |
| 6 | `modbus_endianness_and_bit_order.yaml` | Byte/word order (`ABCD`/`CDAB`/`BADC`/`DCBA`) & discrete bit order | [`aldas/modbus-tcp-client#71`](https://github.com/aldas/modbus-tcp-client/issues/71), [`pymodbus#2706`](https://github.com/pymodbus-dev/pymodbus/issues/2706) | Linux, macOS, Windows | Uses standard IEEE-754/two's-complement test vectors via `pymodbus` codecs; proprietary BCD or scaled vendor formats require custom mapping. |
| 7 | `multi_device_rtuovertcp_outage.yaml` | Multiple concurrent RTU-over-TCP devices | [`home-assistant/core#99784`](https://github.com/home-assistant/core/issues/99784), [`pymodbus#1784`](https://github.com/pymodbus-dev/pymodbus/issues/1784) | Linux, macOS, Windows | Verifies fault isolation across independent `modbus_rtu` gateways; does not simulate shared half-duplex RS-485 bus collisions. |
| 8 | `posix_pty_serial_stall.yaml` | Serial communication stall & recovery | [`node-red-nodes#537`](https://github.com/node-red/node-red-nodes/issues/537), [`home-assistant/core#170257`](https://github.com/home-assistant/core/issues/170257), [`pyserial#59`](https://github.com/pyserial/pyserial/issues/59) | **Linux & macOS only** | Uses kernel POSIX PTY (`transport.type: pty`); **unsupported on Windows** and does **not** emulate USB hotplug kernel events, baud timing, parity errors, or RTS/CTS lines. |

---

## Running the Regression Suite

Validate any scenario from the CLI (drop `uv run` if your `.venv` is activated or `virtrig` is installed globally):

```bash
uv run virtrig validate examples/regression_scenarios/modbus_outage_reconnect.yaml
```

Execute the full independent-client regression suite (`tests/test_real_world_regressions.py`):

```bash
uv run pytest -v tests/test_real_world_regressions.py
```

---

## Importing Authorized Device Captures (`tshark` -> Replay)

When you have an **authorized** lab packet capture of a real TCP device (for example, reproducing an obscure PLC response quirk), export it with Wireshark's `tshark` and convert it into VirtRig's bounded JSONL trace format using the zero-dependency `virtrig import-trace` command:

```bash
# 1. Export authorized lab capture with tshark (never capture unauthorized or production traffic)
tshark -r lab_capture.pcap \
  -Y "tcp.payload && tcp.port == 5020" \
  -T json -e frame.time_epoch -e tcp.stream -e tcp.srcport -e tcp.dstport -e tcp.payload \
  > lab_capture.json

# 2. Import into VirtRig JSONL with optional redaction & record cap
uv run virtrig import-trace lab_capture.json \
  --device-port 5020 \
  --device-id lab-plc \
  --redact "SERIAL=[A-Z0-9]+" \
  --max-records 10000 \
  -o lab_trace.jsonl
```

Then point a `protocol: replay` device at `lab_trace.jsonl` (with `preserve_modbus_tid: true` for Modbus TCP clients) as documented in [`docs/TRAFFIC_RECORDING_AND_REPLAY.md`](TRAFFIC_RECORDING_AND_REPLAY.md).

---

## Running Hardware-Dependent Tests in CI

All TCP-based regression scenarios (`#1`–`#7`) run headlessly on Linux, macOS, and Windows CI runners with ephemeral ports (`port: 0`), while POSIX PTY scenarios (`#8`) run on Linux and macOS:

```yaml
jobs:
  hardware-integration:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv sync --dev
      - run: uv run pytest -v tests/test_real_world_regressions.py tests/test_manufacturing_batcher.py
```
