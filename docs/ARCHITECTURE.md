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

## 3. Core Components & Milestone 2 Refinements

- **`SimulationEngine` (`virtrig.engine`):** Coordinates registry, lifecycle, faults, scenarios, events, and clock. Drains/cancels all `EventBus` tasks cleanly on `stop()`.
- **`Transport` & `AsyncioTcpTransport` (`virtrig.transport`):**
  - Per-connection `asyncio.Lock` write serialization prevents interleaved bytes during concurrent request/stream delivery.
  - Cancels active connection tasks prior to socket closure on `stop()` so active `timeout`/`delay` sleeps exit immediately.
  - Explicitly distinguishes **`unavailable`** (listener stays open, aborts accepted connections -> `ConnectionResetError`/EOF + `connection.rejected` event) from **`connection_refused`** (OS listening socket is closed -> genuine `ConnectionRefusedError`, rebinding the exact same `(host, port)` on recovery).
- **`FrameCodec` (`virtrig.transport.framing`):** `delimiter`, `length_prefix`, `fixed_length`, `modbus_mbap`, and `raw`. Selected automatically from `ProtocolAdapter.default_framing()` when `DeviceConfig.framing` is omitted.
- **`ProtocolAdapter` (`virtrig.protocols`):**
  - Supports single-frame replies (`payload`), multi-frame replies (`payloads`, e.g. MT-SICS `I0`), and managed periodic streams (`start_stream` / `stop_stream`, e.g. MT-SICS `SIR`) whose background tasks are automatically cancelled on client disconnect or shutdown.
  - Optional `build_protocol_fault(...)` hook produces authentic protocol-layer fault responses (Modbus ExceptionResponses, MT-SICS `ET`/`EL`).
  - Built-in adapters: `GenericTcpAdapter`, `ModbusTcpAdapter` (backed by `pymodbus` PDU codecs), `MtSicsScaleAdapter`.
- **`FaultInjectionEngine` (`virtrig.faults`):**
  - Classifies every rule into `transport`, `protocol`, or `device` layer and records `layer` on every event.
  - Preserves historical trigger counts across rule removal/clearing so post-recovery assertions remain accurate.
- **`ScenarioEngine` (`virtrig.scenarios`):**
  - Executes YAML/JSON declarative scenarios with per-scenario `initial_states`, timed steps, request-triggered hooks (`triggers`), `wait_for_event`, and built-in assertions (`state`, `event_count`, `fault_triggered`, `protocol_interaction`).
- **`Testing SDK` (`virtrig.testing`):**
  - `SimulationHarness` for deterministic integration tests.
  - `verify_adapter_contract(...)` reusable contract suite validating any built-in or third-party adapter over real local TCP connections.
