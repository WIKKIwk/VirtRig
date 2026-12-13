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
  - **`PosixPtyTransport` (`pty`, Linux/macOS only):** Pure Python stdlib (`pty.openpty()`, `tty.setraw()`, `os.ttyname()`, `asyncio`) transport exposing OS pseudo-terminals on Linux and macOS. It closes both descriptors and checks the identity of its optional symlink before unlinking it. Windows rejects this transport.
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

## 4. Simulation lifecycle and ownership

Use `async with SimulationEngine(config) as engine` or the equivalent
`SimulationHarness` for a single event loop. Use `with SyncSimulationHarness(config)`
from synchronous code. The scope owns shutdown even when the body raises.
Await `stop()` in a `finally` block if managing the engine manually. After a
failed cleanup, resolve the reported error and retry `stop()` before reuse.

| Operation | Contract |
| --- | --- |
| Construct and register | Build the registry and inert adapters synchronously. A failed registration acquires no transport. Registration is refused while a lifecycle transaction owns the registry. A device can belong to one registry at a time. Unregister only a device that has released its resources. |
| Start | Start devices in registration order. Each device owns its protocol before awaiting `on_start(state)` and its transport before awaiting `start(handler)`. Apply initial availability and refusal rules before announcing `engine.started`. Individual devices can already have listening sockets during this interval. |
| Cancel or fail startup | Release the partially started device, then stop newly acquired devices in reverse order. Preserve devices that were running on entry. Close subscriptions for a failed new session. The initiating caller observes the original error after rollback. A rollback failure is attached to that error. |
| Run and restart | Repeated starts on a running engine return its addresses. A subsequent start also picks up devices registered since the last start. Explicit per-device control goes through `engine.lifecycle`. A configured refusal can reserve an address without a listening socket. Query addresses again after a restart, especially when using port zero. |
| Stop | Cancel an unfinished start, wait for its rollback, drain scenario scopes, stop devices in reverse order, emit `engine.stopped` for a running session, then detach subscribers and close recorders. A repeated stop is safe. Devices with failed releases retain ownership for a retry. |
| Stopped | Session workers, subscriptions and transport handles are released on successful stop. Configuration, device state, fault history, the bounded event history and explicitly retained print stores can survive. Subscribe or start recording again for a new session. |

### Concurrent operations

- Concurrent starts join one transaction. The initiating caller owns its cancellation.
  Joining callers receive independent address maps only after the initiator
  accepts the result. Failed starts propagate after rollback and session cleanup.
  A cancelled waiter leaves the shared work running. A stop during startup requests
  cancellation and waits for the start transaction before draining resources.
- Concurrent stops join one cleanup task. Cancellation of a stop waiter propagates
  after the cleanup attempt finishes, including when the waiter is cancelled again.
  A start during stop raises `RuntimeError`.
- Concurrent control changes can fail with `RuntimeError`. Serialize fault changes,
  device registration and per-device controls with lifecycle transitions. Avoid
  invoking engine lifecycle operations from its own protocol or event callbacks.
  Signal a supervising task instead. These checks prevent a worker from joining itself.
  A shared guard covers the entire transaction, including handoff, rollback and
  event finalization. During that interval, attempts to start another device or
  change the registry are rejected even through a retained device reference.
  A retained scenario runner checks the same transition before starting work.
- Rollback covers resource ownership. It does not undo arbitrary changes to user
  state, bytes already sent, recorded events or side effects in custom code.
  `is_running` describes the engine session. A successful return from `stop()`
  establishes cleanup. A false flag alone cannot establish that a failing OS close succeeded.

### Rules for adapters and applications

1. Keep constructors free of external resources. Implement `on_start` and `on_stop`
   for session resources and `on_connect` and `on_disconnect` for connection resources.
   Make release safe after partial acquisition. Retain ownership until release succeeds.
   Propagate cancellation after finalization. When a peer closes first, transport
   shutdown waits for an in-progress disconnect hook and reports a failed release.
   User callbacks must cooperate with cancellation.
2. A TCP listener owns accepted writers before their tasks start. Shutdown closes
   listening sockets, drains clients and joins their tasks. PTY transports create a
   private pair and refuse an occupied link path. Use a private directory for links.
   Serial and SocketCAN transports close their own handles only. Provisioning and
   removal of external endpoints remain the caller's responsibility.
3. Scenario triggers run in a task group. Shutdown waits for the scenario scope,
   leaving the rest of the caller's task under its control. The event bus owns
   scheduled subscriber work and waiters. It keeps up to 10,000 events by default.
   Recorder files are session resources. A completed recording remains on disk.
4. Printer store lookup by device ID requires one unique active owner. Save the
   returned object during the session for post-run inspection. Independently
   created `VirtualIppPrinter` and `PrintJobInspectorServer` instances have their
   own context managers. Exit those scopes to join workers and reap the owned IPP
   process. A pre-existing queue, listener or spool owned by another process is
   outside the simulation's cleanup scope.
5. A synchronous harness owns its worker thread and `asyncio.Runner`. Startup waits
   for a running loop. Failure and normal exit both attempt to join the worker.
   Blocking the worker on its own synchronous interface is rejected.

See the [lifecycle report](audits/SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md)
for fault injection points, bounds, platform coverage and measured resource counts.
