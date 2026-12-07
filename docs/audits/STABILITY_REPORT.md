# VirtRig Stability Audit Report (`v0.4.0rc1` Baseline -> Milestone 5)

**Audit date:** 2026-12-07  
**Baseline audited:** `virtrig==0.4.0rc1` (`origin/main` commit `e6f02e7`)  
**Environment:** macOS arm64 (`Darwin 27.3.0`), Python `3.12.13` & `3.11.15`, `pymodbus==3.16.3`, `pydantic==2.14.4`, `PyYAML==6.0.4`

---

## 1. Audit Scope

We performed a line-by-line runtime inspection and executed real-network concurrency, soak, backpressure, abrupt-disconnect, and seeded fuzz tests across all 12 Phase 1 reliability dimensions:

1. Async race conditions (`engine.py`, `tcp.py`, `pty.py`, `events.py`, `scenarios.py`, `sync_harness.py`)
2. Resource and memory leaks (sockets, POSIX PTY FDs, symlinks, `asyncio` tasks, per-connection replay cursors)
3. Cancellation safety (`VirtualDevice._handle_connection`, `_run_stream`, `AsyncioTcpTransport.stop`, `PosixPtyTransport.stop`)
4. Concurrent connections (40 simultaneous TCP clients across Modbus TCP + MT-SICS)
5. Backpressure (stalled unread MT-SICS `SIR` stream over TCP and POSIX PTY)
6. TCP fragmentation and coalescing (`DelimiterFramer`, `LengthPrefixFramer`, `ModbusMbapFramer`, `ModbusRtuFramer`, `ReplayProtocolAdapter`)
7. Malformed and oversized frames (delimiterless oversized streams + 1,000 seeded random byte streams)
8. Repeated startup and shutdown (25× full start/request/stop soak)
9. Unexpected client disconnections (20 abrupt mid-frame `RST` socket aborts + recovery)
10. Replay determinism (seeded `FaultInjectionEngine`, `global` vs `per_connection` `ReplayProtocolAdapter`)
11. Recording limits and redaction boundaries (`max_records`, `max_file_bytes`, `max_frame_bytes`, `max_trace_bytes`, `max_pairs`, frame + `state.changed` redaction)
12. Cross-platform compatibility (Linux, macOS, Windows CI matrix + POSIX PTY isolation)

---

## 2. Measured Stress, Soak, Backpressure, and Fuzz Results

| Test Scenario | Workload | Measured Result | Verdict |
| :--- | :--- | :--- | :--- |
| **Concurrent TCP stress** | 40 concurrent clients (20 Modbus TCP write+read + 20 MT-SICS `S`), 1,500 real TCP ops | `0.082 s` (`18,189 ops/s`), `0` errors | **PASS** |
| **Repeated start/stop soak** | 25 sequential start -> TCP request -> stop cycles | `0.192 s`, FD delta `0`, Python heap delta `+40.1 KiB` (peak `945.7 KiB`), `0` lingering tasks | **PASS** |
| **TCP backpressure isolation** | Stalled client starts `10 ms` `SIR` stream and never reads; healthy sibling queries `S` | Sibling latency `0.65 ms`; `engine.stop()` latency `0.28 ms` | **PASS** |
| **POSIX PTY unread `SIR` stop** | `10 ms` `SIR` stream into unread kernel PTY for `350 ms`, then `stop()` | `stop()` completed in `0.5 ms`, `0` loop exceptions | **PASS** |
| **Abrupt mid-frame `RST` aborts** | 20 clients send truncated 4-byte MBAP header then `transport.abort()` | Subsequent `AsyncModbusTcpClient` read succeeded cleanly | **PASS** |
| **Seeded framer fuzzing** | 200 random byte streams (`0..300` bytes) × 5 framers (`1,000` streams total, seed `20261207`) | `0` hangs, `0` crashes, all invalid inputs cleanly raised `FramingError` / `FrameTooLargeError` | **PASS** |

---

## 3. Confirmed Defects Found & Fixed

Following the strict discipline **"Fix only confirmed defects"**, exactly **4** defects were reproduced with failing probes and fixed with targeted regression tests in `tests/test_stability_and_stress.py`:

| ID | Component | Confirmed Failure Mode | Root Cause | Surgical Fix | Regression Test |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **STAB-1** | `ModbusTcpAdapter` / `ModbusRtuAdapter` (`src/virtrig/protocols/modbus_tcp.py`) | Calling `device.state.reset()` wiped all Modbus coils and registers; subsequent reads returned `ExceptionResponse(0x02 ILLEGAL_ADDRESS)`. | `_ensure_state_initialized()` cached `id(state)` in `_initialized_store_ids` without verifying that register tables still existed after `reset()`. | Guarded cache check with `state.get("holding_registers") is not None` so reset cleanly repopulates configured tables and typed registers. | `test_regression_modbus_and_mt_sics_reinitialize_after_state_reset` |
| **STAB-2** | `MtSicsScaleAdapter` (`src/virtrig/protocols/mt_sics.py`) | Calling `device.state.reset()` reset weight from `initial_gross_weight` (`125.50 g`) to `0.00 g` and cleared `stable`. | Same `_initialized_store_ids` cache bug as STAB-1. | Guarded cache check with `state.get("gross_weight") is not None` so reset cleanly restores configured initial scale state. | `test_regression_modbus_and_mt_sics_reinitialize_after_state_reset` |
| **STAB-3** | `AsyncioTcpTransport` & `PosixPtyTransport` (`tcp.py`, `pty.py`) | Configuring `DelimiterFramer(max_frame_bytes=64)` and sending `4,096` bytes with no delimiter buffered silently (`framing.error count: 0`) up to `65,536` bytes. | Both transports hardcoded `stream_limit = max(65536, max_frame_bytes + 1024)`, overriding small `max_frame_bytes` caps in `StreamReader.readuntil()`. | Changed `stream_limit` to `max(64, self._framer.max_frame_bytes + 64)` so oversized delimiterless streams trigger `LimitOverrunError` -> `FrameTooLargeError` immediately. | `test_regression_delimiter_framer_rejects_oversized_delimiterless_stream` |
| **STAB-4** | `ScenarioEngine` (`src/virtrig/scenarios.py`) | `RequestTriggerConfig(match_hex=...)`, `wait_for_event`, and `assert_event_count` silently missed hex patterns located past byte 64 of a frame (`triggers_fired: {'t1': 0}`). | Scenario matching read truncated `event.data["hex"]` (capped at 64 bytes by `format_wire_preview`) instead of full `event.data["payload_hex"]`. | Updated trigger, `wait_for_event`, and `assert_event_count` hex lookups to prefer `payload_hex` before falling back to `hex`. | `test_regression_scenario_match_hex_trigger_beyond_64_bytes` |

---

## 4. Documented Non-Defects & Operational Boundaries

- **Single-process asyncio scaling:** `SimulationEngine` runs on a single asyncio event loop. Concurrency stress confirmed `>18,000 ops/s` across 40 local clients, which is ample for integration test suites; VirtRig is not intended as a multi-core network load generator.
- **`EventBus` history bound:** `EventBus` retains at most `max_history=10_000` events in a bounded `deque` to prevent unbounded RAM growth during long-running simulations.
- **POSIX PTY write backpressure:** If a PTY device receives continuous responses while no client reads the slave FD, `PosixPtyTransport.stop()` still cancels cleanly (`<1 ms`), though an active `send_bytes` will wait until the slave is read or the device stops (matching real blocking serial port behavior).
- **Redaction & recording bounds:** `TrafficRecorder` enforces `max_records`, `max_file_bytes`, and `max_frame_bytes`; configured `RedactionRule` masks are best-effort for matching frame bytes and event string fields and cannot guarantee detection of split-frame or encoded secrets.
