# VirtRig Architecture

## 1. Design Principles

VirtRig is a **headless-first**, modular hardware integration testing platform written in Python 3.11+ using standard-library `asyncio` and Pydantic v2.

1. **Zero UI Coupling:** The simulation core has no dependency on any browser, GUI, or web framework.
2. **Strict Layer Separation:** Transport networking, wire framing, protocol encoding/decoding, device state, fault injection, and scenario choreography are separate, independently testable modules.
3. **Real Wire Fidelity:** Virtual devices bind real local OS sockets (`127.0.0.1:<port>`, including ephemeral `port: 0`). Unmodified clients in any language connect over real TCP.
4. **Determinism by Construction:** Probabilistic faults consume an explicitly seeded `random.Random` instance (`seed`), and time-dependent operations route through an injectable `Clock` (`SystemClock` / `ManualClock`).
5. **Contributor Accessibility:** Adding a new protocol adapter requires implementing `ProtocolAdapter` (and optionally `default_framing` / `build_protocol_fault`) without modifying any core engine file.

---

## 2. High-Level Architecture

```
                        +----------------------------------+
                        |   CLI / Python Integration SDK   |
                        +----------------+-----------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
|                                SimulationEngine                                 |
|                                                                                 |
|  +-----------------+   +------------------------+   +------------------------+  |
|  | Component &     |   | DeviceLifecycleManager |   |     ScenarioEngine     |  |
|  | DeviceRegistry  |   | (start/stop/refuse)    |   | (triggers & assertions)|  |
|  +--------+--------+   +-----------+------------+   +-----------+------------+  |
|           |                        |                            |               |
|           v                        v                            v               |
|  +---------------------------------------------------------------------------+  |
|  |                              VirtualDevice                                |  |
|  |                                                                           |  |
|  |  [Client] <==TCP==> Transport <--> FrameCodec <--> FaultInjectionEngine   |  |
|  |                      (serialized     (delimiter,      (transport /        |  |
|  |                       writes,         length_prefix,   protocol /         |  |
|  |                       refusal)        fixed, mbap)     device layers)     |  |
|  |                                                          |                |  |
|  |                                                          v                |  |
|  |                                                  ProtocolAdapter          |  |
|  |                                              (generic_tcp, modbus_tcp,    |  |
|  |                                               mt_sics, custom plugins)    |  |
|  |                                                          |                |  |
|  |                                                          v                |  |
|  |                                                  DeviceStateStore         |  |
|  +---------------------------------------------------------------------------+  |
|                                         |                                       |
|                                         v                                       |
|                         +-------------------------------+                       |
|                         |  EventBus & Observability Log |                       |
|                         +-------------------------------+                       |
+---------------------------------------------------------------------------------+
```

---

## 3. Core Components & Refinements (Milestones 2–4)

- **`SimulationEngine` (`virtrig.engine`):** Coordinates registry, lifecycle, faults, scenarios, events, and clock. Drains/cancels all `EventBus` tasks cleanly on `stop()`.
- **`Transport` (`virtrig.transport`):**
  - **`AsyncioTcpTransport` (`tcp`):** Per-connection `asyncio.Lock` write serialization prevents interleaved bytes during concurrent request/stream delivery; cancels active connection tasks prior to socket closure on `stop()`; explicitly distinguishes **`unavailable`** (post-accept abort -> `ConnectionResetError`/EOF) from **`connection_refused`** (OS listening socket closed -> genuine `ConnectionRefusedError`, rebinding the exact same `(host, port)` on recovery).
  - **`PosixPtyTransport` (`pty`, Linux/macOS only):** Pure Python stdlib (`pty.openpty()`, `tty.setraw()`, `os.ttyname()`, `asyncio`) transport exposing real OS pseudo-terminals with optional deterministic symlinks and zero-leak FD teardown; fails explicitly on Windows due to WHQL kernel driver constraints.
- **`FrameCodec` (`virtrig.transport.framing`):** `delimiter`, `length_prefix`, `fixed_length`, `modbus_mbap`, `modbus_rtu` (delegating CRC-16 and RTU length checks to `pymodbus.framer.FramerRTU`), and `raw`. Selected automatically from `ProtocolAdapter.default_framing()` when `DeviceConfig.framing` is omitted.
- **`ProtocolAdapter` (`virtrig.protocols`):**
  - Supports single-frame replies (`payload`), multi-frame replies (`payloads`, e.g. MT-SICS `I0`), and managed periodic streams (`start_stream` / `stop_stream`, e.g. MT-SICS `SIR`) whose background tasks are automatically cancelled on client disconnect or shutdown.
  - Optional `build_protocol_fault(...)` hook produces authentic protocol-layer fault responses (Modbus ExceptionResponses, MT-SICS `ET`/`EL`).
  - Built-in adapters: `GenericTcpAdapter`, `ModbusTcpAdapter` (with typed multi-register `ABCD`/`CDAB`/`BADC`/`DCBA` mapping via `pymodbus` codecs), `ModbusRtuAdapter` (sharing register/state logic with `ModbusTcpAdapter` over `pymodbus` `FramerRTU`), `MtSicsScaleAdapter`, and `ReplayProtocolAdapter`.
- **`TrafficRecorder` & `ReplayProtocolAdapter` (`virtrig.recording`):**
  - Zero-dependency, resource-bounded JSON Lines (`.jsonl`) recorder subscribed to `EventBus` for simulated-device traffic (not a physical-device TCP proxy), with configurable regex and binary hex `RedactionRule` filtering across recorded frame payloads and event metadata.
  - Bounded replay adapter supporting `exact_hex` and `sequential` modes, `global` or `per_connection` cursor scopes (cleaned up on disconnect), and optional Modbus TCP MBAP Transaction ID echoing.
- **`FaultInjectionEngine` (`virtrig.faults`):**
  - Classifies every rule into `transport`, `protocol`, or `device` layer and records `layer` on every event.
  - Preserves historical trigger counts across rule removal/clearing so post-recovery assertions remain accurate.
- **`ScenarioEngine` (`virtrig.scenarios`):**
  - Executes YAML/JSON declarative scenarios with per-scenario `initial_states`, timed steps, request-triggered hooks (`triggers`), `wait_for_event`, and built-in assertions (`state`, `event_count`, `fault_triggered`, `protocol_interaction`).
- **`Testing SDK` (`virtrig.testing`):**
  - `SimulationHarness` (async) and `SyncSimulationHarness` (sync) for deterministic integration tests.
  - Auto-discovered `pytest11` plugin (`virtrig_sync`, `virtrig_harness`, `virtrig_modbus_plc`, `virtrig_mt_sics_scale`) compatible with plain `pytest` and `pytest-asyncio` (`Mode.STRICT` and `Mode.AUTO`).
  - `verify_adapter_contract(...)` reusable contract suite validating any built-in or third-party adapter over real local TCP connections.
