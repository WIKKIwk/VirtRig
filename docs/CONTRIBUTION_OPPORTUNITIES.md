# Contribution Opportunities

> **Last audited:** 2026-12-07 against `v0.5.0-rc.1` (`main`).  
> Obsolete items from Milestone 3 (`virtrig init`, JSONL traffic recording/replay, POSIX PTY transport, Modbus RTU) have been removed because they are now implemented and verified in `main`.

All contributions must follow VirtRig's engineering principles: **verify real problems first, reuse maintained Apache-2.0-compatible libraries before writing custom code, keep core dependencies minimal, and validate with real OS sockets/PTYs and independent clients.**

---

## Beginner Contributions

### B1. ~~Additional Modbus Boundary & Bit-Packing Conformance Tests~~ *(Completed)*
- **Status:** Completed by [@qorud02](https://github.com/qorud02) in [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) (closing [Issue #1](https://github.com/WIKKIwk/VirtRig/issues/1)).

### B2. ~~Additional MT-SICS Precision, Unit & Negative-Weight Edge Tests~~ *(Completed)*
- **Status:** Completed by [@suirindo](https://github.com/suirindo) in [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) (closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2)).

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

---

## Milestone 10 Hardware Ecosystem & Platform Verification Drafts *(Local Drafts — Not Yet Opened on GitHub)*

> **Note:** Open GitHub Issues `#3`–`#7` remain preserved untouched for external contributors. The evidence-backed drafts below are staged locally for maintainer review before opening new GitHub issues.

### D1. Windows 11 Secure Boot + HVCI Virtual COM Verification Bench (`SerialLoom` / Signed VSP + `transport.type: serial`)
- **Problem statement:** VirtRig's `SerialPortTransport` (`transport.type: serial`) and `docs/research/WINDOWS_VIRTUAL_COM_PROVIDERS.md` document how to pair VirtRig with user-installed, Microsoft-signed Windows virtual COM providers (`RahulP5/SerialLoom` via WHLK-signed `usbip-win2` + `usbser.sys`, or commercial WHQL-signed VSPs) without disabling Secure Boot or HVCI, but GitHub-hosted `windows-latest` runners do not pre-install third-party drivers.
- **Scope:** Independently test `COM20` ↔ `COM21` on a real Windows 11 machine (Secure Boot + HVCI enabled) with unmodified `pyserial`, `.NET System.IO.Ports`, and `Node.js serialport` clients; verify SetupAPI/`SERIALCOMM` Level 2/3 discovery, `usbser.sys` timeout behavior, and clean uninstall; submit an audit report PR updating `win-serialloom` and `virtrig-serial` evidence in `src/virtrig/hardware/catalog.json`.

### D2. Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) Discovery & Hotplug Recipe
- **Problem statement:** Upstream source audits (`docs/research/TRANSPARENT_PORT_DISCOVERY.md`) show Linux `dummy_hcd` + `configfs` `acm.gs0` (`/dev/ttyGS0` ↔ `/dev/ttyACM0`) is the cleanest open-source Level 3 virtual serial path discovered by all 5 major serial libraries with custom VID/PID/serial and `udev` hotplug events, but cloud Azure CI kernels omit `dummy_hcd.ko`.
- **Scope:** Reproduce on a local Linux host with `dummy_hcd` enabled, attach VirtRig `transport.type: serial` to `/dev/ttyGS0`, verify automatic `/dev/ttyACM0` + `/dev/serial/by-id/*` discovery and `UDC` unbind/rebind hotplug recovery across `pyserial`, `serialport-rs`, and `Node.js serialport`, and contribute a reproducible guide under `docs/hardware/`.

### D3. SocketCAN CAN FD (64-Byte Payload) & `vxcan` Cross-Namespace Interoperability Tests
- **Problem statement:** VirtRig's `SocketCanTransport` supports `can_fd: true` (72-byte `struct canfd_frame`) and `vxcan` virtual tunnels, and Classical CAN (`16`-byte frames) is verified live on `vcan0` (CI Run `#47833091933`). Adding live CAN FD 64-byte BRS/ESI round-trip and `vxcan` container-to-host tests will strengthen automotive/robotics coverage.
- **Scope:** Extend `tests/test_socketcan_transport.py` and `scripts/interop/socketcan/verify_vcan.py` with live CAN FD (`cansend vcan0 123##1...` / `python-can` `is_fd=True`) and multi-node broadcast verification.

### D4. Additional Independent Serial Client Examples & Hardware Catalog Entries
- **Problem statement:** Developers in embedded C++, Qt (`QSerialPort`), LabVIEW, and SCADA ecosystems benefit from minimal, zero-VirtRig-import example clients demonstrating `transport.type: serial` / `pty` configuration plus new audited entries in `src/virtrig/hardware/catalog.json` (with all 14 required metadata fields and independent test evidence).
- **Scope:** Add reproducible client examples under `scripts/interop/serial/` or verified provider entries in `catalog.json` validated by `tests/test_hardware_catalog.py`.
