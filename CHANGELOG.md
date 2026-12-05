# Changelog

All notable changes to VirtRig will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - Milestone 2 (Industrial Protocol Integration)

### Added
- Finalized **Apache-2.0** open-source licensing (`LICENSE`, `NOTICE`, `pyproject.toml`, accepted ADR-0001).
- **Modbus TCP Adapter (`modbus_tcp`)** powered by `pymodbus` PDU codecs and `ModbusMbapFramer`:
  - Coils, discrete inputs, input registers, holding registers, read-only address enforcement, configurable unit IDs, dynamic state updates via `DeviceStateStore`, function codes `0x01`–`0x06`, `0x0F`, `0x10`, and standard exceptions (`0x01`–`0x04`, `0x06`, `0x0B`).
  - Independent `pymodbus` async and sync client conformance tests over real TCP sockets.
- **MT-SICS Virtual Weighing Scale (`mt_sics`)**:
  - Verified METTLER TOLEDO Level 0 & core Level 1 commands (`I0`–`I4`, `S`, `SI`, `SIR` continuous streaming, `Z`, `ZI`, `T`, `TI`, `TA`, `TAC`, `@`, `ES`/`ET`/`EL`), 10-char right-aligned precision formatting, gross/net/tare/zero state, stability, and overload/underload limits.
- **Unified Transport vs. Protocol Fault Injection**:
  - True OS-level `connection_refused` fault (closes listening socket -> genuine `ConnectionRefusedError`, rebinds same port on recovery), distinct from post-accept `unavailable`.
  - Protocol-layer `protocol_error` fault hook (`ProtocolAdapter.build_protocol_fault`) generating authentic Modbus ExceptionResponses and MT-SICS `ET`/`EL` errors.
  - Explicit `fault_layer` (`transport`, `protocol`, `device`) classification on fault rules and events.
- **Extended Declarative YAML Scenarios**:
  - Per-scenario `initial_states`, request-triggered hooks (`triggers`), `wait_for_event`, `set_connection_refused` / `clear_connection_refused`, and built-in assertions (`assert_state`, `assert_event_count`, `assert_fault_triggered`, `protocol_interaction`), plus cross-reference Pydantic validation.
- **Reusable Adapter Contract Test Suite** (`virtrig.testing.verify_adapter_contract`) verified across Generic TCP, Modbus TCP, MT-SICS, and third-party custom plugins.
- **Independent Multi-Device Reference Integration** (`examples/factory_station/`) combining Modbus TCP PLC, MT-SICS scale, and Generic TCP label printer with zero VirtRig imports in the controller.
- Reproducible performance & memory benchmark suite (`scripts/benchmark.py`, `docs/BENCHMARKS.md`) and protocol specification docs (`docs/protocols/`).

### Fixed (Milestone 1 Audit Regressions)
- `EventBus.close()` now cancels and drains pending async subscriber tasks and isolates subscriber errors; invoked cleanly during `SimulationEngine.stop()`.
- `AsyncioTcpTransport.stop()` now cancels active connection tasks before awaiting socket closure, preventing shutdown stalls during active `timeout`/`delay` faults.
- Added per-connection `asyncio.Lock` write serialization in `TcpClientConnection` and leak-free per-connection stream task cleanup in `VirtualDevice`.
- Preserved fault trigger count history across `remove_rule` / `clear_rules` so post-recovery assertions remain accurate.
- Resolved `DeviceConfig.framing` automatically from `ProtocolAdapter.default_framing()` when omitted.

## [0.1.0] - Milestone 1

### Added
- Evidence-based research documentation (`docs/research/`), headless `asyncio` core engine, `GenericTcpAdapter`, deterministic fault injection, basic `ScenarioEngine`, Plugin SDK, CLI, and real-network integration tests.
