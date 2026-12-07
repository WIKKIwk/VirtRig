# Contribution Opportunities

> **Last audited:** 2026-12-07 against `v0.4.0rc1+` (`main`).  
> Obsolete items from Milestone 3 (`virtrig init`, JSONL traffic recording/replay, POSIX PTY transport, Modbus RTU) have been removed because they are now implemented and verified in `main`.

All contributions must follow VirtRig's engineering principles: **verify real problems first, reuse maintained Apache-2.0-compatible libraries before writing custom code, keep core dependencies minimal, and validate with real OS sockets/PTYs and independent clients.**

---

## Beginner Contributions

### B1. Additional Modbus Boundary & Bit-Packing Conformance Tests
- **Problem statement:** Modbus V1.1b3 specifies strict boundary quantities (e.g., `125` holding registers on FC `0x03`/`0x04`, `123` holding registers on FC `0x10`, `2000` coils on FC `0x01`/`0x02`, and multi-byte coil bit-packing across 8/9/16/17-bit boundaries) that frequently cause off-by-one client/server bugs.
- **Source evidence:** `MODBUS Application Protocol Specification V1.1b3` §6.1–§6.12; [`pymodbus-dev/pymodbus#2706`](https://github.com/pymodbus-dev/pymodbus/issues/2706).
- **Relevant files:** `tests/test_modbus_tcp.py`, `tests/test_modbus_rtu_and_pty.py`, `src/virtrig/protocols/modbus_tcp.py`.
- **Implementation constraints:** Test both `modbus_tcp` and `modbus_rtu` without weakening existing assertions or adding dependencies.
- **Acceptance criteria:** Boundary reads/writes at exact spec limits (`125`, `123`, `1968`, `2000`) succeed; limit + 1 (`126`, `124`, `1969`, `2001`) returns `ExceptionResponse(0x03 ILLEGAL_VALUE)`.
- **Test requirements:** Independent `AsyncModbusTcpClient` over real TCP (both MBAP and RTU framing); passes `ruff`, `mypy`, and `pytest` on Linux, macOS, and Windows.

### B2. Additional MT-SICS Precision, Unit & Negative-Weight Edge Tests
- **Problem statement:** Industrial and lab scales operate with `precision: 0` (integer grams), `kg`/`mg` units, and negative net weights after taring; fixed 10-character right-aligned formatting must stay spec-compliant across all combinations.
- **Source evidence:** METTLER TOLEDO MT-SICS Reference Manual (Level 0 & Level 1 weight field formatting).
- **Relevant files:** `tests/test_mt_sics.py`, `src/virtrig/protocols/mt_sics.py`.
- **Implementation constraints:** Do not claim Level 2/3 vendor extensions; keep scope strictly within documented Level 0/1 commands.
- **Acceptance criteria:** Verified formatting tests for `precision: 0`, `precision: 4`, negative net weights, overload (`S +`), underload (`S -`), and `kg`/`mg` units.
- **Test requirements:** Real TCP client assertions in `tests/test_mt_sics.py`; zero regressions.

### B3. Starter Profile Templates for `modbus_rtu` and `replay` (`virtrig init`)
- **Problem statement:** `virtrig init` currently scaffolds `generic_tcp`, `modbus_tcp`, and `mt_sics` profiles, but does not yet scaffold starter `modbus_rtu` (RTU-over-TCP) or `replay` profiles.
- **Source evidence:** [`stephane/libmodbus#192`](https://github.com/stephane/libmodbus/issues/192) and [`home-assistant/core#99784`](https://github.com/home-assistant/core/issues/99784) show widespread developer adoption of RTU-over-TCP gateways.
- **Relevant files:** `src/virtrig/templates.py`, `src/virtrig/cli.py`, `tests/test_cli_and_cleanup.py`.
- **Implementation constraints:** Starter profiles must bind `127.0.0.1` by default, pass `virtrig validate`, and require zero external files or dependencies.
- **Acceptance criteria:** `virtrig init modbus_rtu` creates a valid, runnable RTU-over-TCP YAML profile (including a `typed_holding_registers` example) and documents cross-platform usage.
- **Test requirements:** Subprocess / CLI test verifying `virtrig init modbus_rtu` -> `virtrig validate` passes cleanly.

### B4. Additional Real-World Declarative Device Profiles (`examples/profiles/`)
- **Problem statement:** Engineers onboarding to VirtRig benefit from realistic YAML profiles for common industrial TCP/serial devices (e.g., Modbus energy meter with `FLOAT32` `CDAB` voltage/current/power registers, ASCII barcode scanner, or ZPL-subset status responder).
- **Source evidence:** [`aldas/modbus-tcp-client#71`](https://github.com/aldas/modbus-tcp-client/issues/71), [`docs/CONTRIBUTING_PROFILES.md`](CONTRIBUTING_PROFILES.md).
- **Relevant files:** `examples/profiles/`, `tests/test_pytest_plugin.py`, `docs/CONTRIBUTING_PROFILES.md`.
- **Implementation constraints:** Must cite primary vendor/protocol documentation, avoid proprietary copyrighted tables, and work without core engine changes.
- **Acceptance criteria:** Profile validates via `virtrig validate`, starts via `SyncSimulationHarness`, and includes an automated round-trip test.
- **Test requirements:** Real TCP client test added to `tests/` verifying at least 2 distinct commands/registers plus 1 error path.

---

## Intermediate Contributions

### I1. Local HTTP/JSON Control & Event Inspection API (Optional Extra `virtrig[api]`)
- **Problem statement:** Non-Python client test suites (Go, C#, Java, Node.js, Rust, PHP) can already connect to VirtRig's TCP/PTY endpoints, but currently cannot dynamically query ephemeral bound ports, inspect device state, or inject/clear faults mid-test without a Python wrapper.
- **Source evidence:** [`Shopify/toxiproxy#254`](https://github.com/Shopify/toxiproxy/issues/254) (friction of heavy external proxy sidecars), [`docs/ROADMAP.md`](ROADMAP.md) Milestone 5.
- **Relevant files:** New module `src/virtrig/control_api.py`, `src/virtrig/cli.py` (`--control-port`), `pyproject.toml` (optional extra or stdlib `asyncio` HTTP), `tests/`.
- **Implementation constraints:** Must remain **strictly optional** (zero new required core dependencies; prefer Python stdlib or well-maintained Apache-2.0-compatible ASGI optional extra), bind strictly to `127.0.0.1` by default, and document that it is an unauthenticated localhost test-control endpoint.
- **Acceptance criteria:** Local endpoints to list devices & bound addresses (`GET /devices`), read/update state (`GET/PATCH /devices/{id}/state`), inject/remove faults (`POST /faults`, `DELETE /faults/{id}`), and read recent events (`GET /events`).
- **Test requirements:** Real HTTP client tests (`urllib.request` / `http.client`) driving a running `SimulationEngine` alongside a real TCP/Modbus client, verifying clean shutdown with zero leaked tasks/sockets.

### I2. `socat -v -x` Hex Log Importer for Authorized Captures
- **Problem statement:** Developers who capture authorized lab TCP or serial-bridge traffic using `socat -v -x` (when `tshark` is unavailable) currently must manually transform `>` / `<` hex dumps into VirtRig's JSONL schema.
- **Source evidence:** [`docs/research/VERIFIED_SOLUTIONS.md`](research/VERIFIED_SOLUTIONS.md) Section 3, `src/virtrig/recording.py` (`import_tshark_json`).
- **Relevant files:** `src/virtrig/recording.py`, `src/virtrig/cli.py`, `tests/test_recording_and_replay.py`, `docs/TRAFFIC_RECORDING_AND_REPLAY.md`.
- **Implementation constraints:** Pure Python stdlib only; enforce `max_input_bytes`, `max_records`, and `max_frame_bytes`; support `RedactionRule` masking on import; clearly state authorization requirements and replay limitations.
- **Acceptance criteria:** `import_socat_log(...)` parses standard `socat -v -x` directional hex blocks into `schema_version: "1.0"` JSONL compatible with `load_replay_pairs` and `ReplayProtocolAdapter`.
- **Test requirements:** Unit + real TCP replay test verifying imported `socat` log replays accurately and enforces redaction + size limits.

### I3. SCPI Instrument Protocol Adapter Plugin (First-Class Example or Built-in Proposal)
- **Problem statement:** Lab automation teams frequently test software against IEEE 488.2 / SCPI instruments (power supplies, multimeters, oscilloscopes) over raw TCP sockets (port `5025`) or POSIX PTYs, where standard commands (`*IDN?`, `*RST`, `*OPC?`, `SYST:ERR?`, `MEAS:VOLT?`) follow strict semicolon-chained command grammar and error queues.
- **Source evidence:** IEEE 488.2 / SCPI-1999 specification; [`docs/TUTORIAL_FIRST_ADAPTER.md`](TUTORIAL_FIRST_ADAPTER.md).
- **Relevant files:** Open a **Protocol Adapter Proposal** issue first before implementing under `src/virtrig/protocols/` or as an external `virtrig.protocols` entry-point plugin.
- **Implementation constraints:** Must follow SCPI-1999 command subset documentation explicitly, avoid claiming full vendor instrument compliance, and pass `verify_adapter_contract`.
- **Acceptance criteria:** Implements documented core IEEE 488.2 common commands (`*IDN?`, `*RST`, `*OPC?`, `*ESR?`, `SYST:ERR?`) + configurable SCPI command tree, error queue, and protocol-layer fault hook (`build_protocol_fault`).
- **Test requirements:** Passes `verify_adapter_contract(...)` plus independent client tests (e.g., raw TCP socket or `pyvisa-py` `TCPIP::127.0.0.1::...::SOCKET`) over real local TCP.
