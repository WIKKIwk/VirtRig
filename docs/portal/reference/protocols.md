---
description: "Supported VirtRig v0.6.0 protocol adapters and framers: generic_tcp, modbus_tcp, modbus_rtu, mt_sics, replay, and explicit protocol scope exclusions."
---
# Supported Protocols

VirtRig decouples protocol logic (`ProtocolAdapter`) from transports and framing so every adapter automatically works with fault injection, event recording, and `pytest` fixtures.

| Protocol | Adapter ID | Default Framing | Min Version | Verified Capabilities | Out of Scope |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Generic TCP** | `generic_tcp` | `delimiter` (`\n`) | `v0.5.0` | Text & binary hex (`match_hex`/`response_hex`) rules, regex state capture, template substitution, greetings, `delimiter`/`length_prefix`/`fixed_length`/`raw` framers | TLS/mTLS, UDP |
| **Modbus TCP** | `modbus_tcp` | `modbus_mbap` | `v0.5.0` | Coils, Discrete Inputs, Input/Holding Registers, FC `0x01`–`0x06`, `0x0F`, `0x10`, typed registers (`INT16`–`FLOAT64`, `STRING`) with `ABCD`/`CDAB`/`BADC`/`DCBA` byte orders (`pymodbus` codecs), standard exceptions (`0x01`–`0x04`, `0x06`, `0x0B`), unit IDs, read-only maps, V1.1b3 quantity & LSB bit-packing limits | Modbus ASCII, file/FIFO/MEI codes, PLC ladder runtime |
| **Modbus RTU** | `modbus_rtu` | `modbus_rtu` | `v0.5.0` | Same verified Modbus subset over CRC-16 RTU framing (`pymodbus.framer.FramerRTU`), silent discard on CRC mismatch; runs over `tcp` (all OSes) and `pty`/`serial` | Electrical RS-485 physics, `t3.5` silence windows |
| **MT-SICS Scale** | `mt_sics` | `delimiter` (`\r\n`) | `v0.5.0` | METTLER TOLEDO Level 0 (`I0`–`I4`, `S`, `SI`, continuous `SIR`, `Z`, `ZI`, `@`) & Level 1 (`T`, `TI`, `TA`, `TAC`), 10-char right-aligned weights, precision `0`–`6`, negative net, overload `S +` / underload `S -`, `ES`/`ET`/`EL` | Vendor Level 2/3 extensions |
| **Bounded Replay** | `replay` | `raw` / `modbus_mbap` | `v0.5.0` | Replays `schema_version: "1.0"` JSONL `(request, response)` traces (`exact_hex` / `sequential`, `global` / `per_connection` cursor, `modbus_mbap_echo_tid`) | Inline physical-wire MITM proxy |

## Extending VirtRig With Custom Protocol Adapters

Implement `ProtocolAdapter` and register via `virtrig.protocols` entry points without modifying VirtRig core. All adapters can be verified against VirtRig's built-in contract suite (`virtrig.testing.verify_adapter_contract`).

- Full walkthrough: [`docs/TUTORIAL_FIRST_ADAPTER.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/TUTORIAL_FIRST_ADAPTER.md)
- Plugin SDK reference: [`docs/PLUGIN_DEVELOPMENT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/PLUGIN_DEVELOPMENT.md)
- Community protocol proposals open on GitHub: SCPI-1999 ([Issue #7](https://github.com/WIKKIwk/VirtRig/issues/7)), optional BLE GATT (`virtrig[bluetooth]`, [Issue #21](https://github.com/WIKKIwk/VirtRig/issues/21)).
