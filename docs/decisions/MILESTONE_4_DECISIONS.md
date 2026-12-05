# Milestone 4 Architectural & Product Decisions

- **Date:** 2026-12-05
- **Driving Evidence:** [`docs/audits/PYPI_ACCEPTANCE_REPORT.md`](../audits/PYPI_ACCEPTANCE_REPORT.md), [`docs/research/PROVEN_SOLUTIONS.md`](../research/PROVEN_SOLUTIONS.md), [`docs/research/DEPENDENCY_EVALUATION.md`](../research/DEPENDENCY_EVALUATION.md), [`docs/research/SOLUTION_EVIDENCE_MATRIX.md`](../research/SOLUTION_EVIDENCE_MATRIX.md).

---

## 1. Selected High-Value Integrations (Approved for Milestone 4)

All four decisions follow the mandatory **Priority A (Reuse) -> Priority B (Integrate)** hierarchy and introduce **zero new runtime dependencies**:

### Decision M4-1: Fix Confirmed PyPI `0.3.0rc1` External-User Defects
- **Evidence:** Directly observed in isolated external PyPI acceptance testing outside the repo.
- **Scope:**
  1. Fix `src/virtrig/testing/pytest_plugin.py` to decorate async fixtures (`virtrig_harness`, `virtrig_modbus_plc`, `virtrig_mt_sics_scale`) with `@pytest_asyncio.fixture` when `pytest_asyncio` is installed, ensuring full compatibility under default `pytest-asyncio` `Mode.STRICT` AND `Mode.AUTO` while keeping sync `virtrig_sync` functional without `pytest-asyncio`.
  2. Add `-V` / `--version` and `virtrig init <generic_tcp|modbus_tcp|mt_sics> [-o path.yaml]` using bundled starter templates so PyPI users can run a virtual device from any empty directory in seconds.
  3. Update `README.md` to reflect published PyPI availability (`pip install --pre virtrig` / `pip install "virtrig==0.3.0rc1"`) and self-contained CLI Quick Start commands.

### Decision M4-2: Modbus Typed Register Mapping & Byte/Word Order via PyModbus Reuse
- **Evidence:** `VERIFIED` pain point across PyModbus (`#2214`, `#2675`), Home Assistant (`#44553`), Node-RED, and `steitec/modbus-sim`.
- **Implementation Strategy (Priority A — Reuse):** Reuse `pymodbus.client.mixin.ModbusClientMixin.convert_to_registers` (`pymodbus==3.16.3`) inside `ModbusTcpOptions` (`typed_holding_registers`, `typed_input_registers`) supporting `int16`, `uint16`, `int32`, `uint32`, `int64`, `uint64`, `float32`, `float64`, `string`, `word_order: "big" | "little"`, and `byte_order: "big" | "little"` (`ABCD`, `CDAB`, `BADC`, `DCBA`).
- **Verification:** Independent `pymodbus` `AsyncModbusTcpClient.convert_from_registers` interoperability tests over real TCP.

### Decision M4-3: Modbus RTU-over-TCP (Cross-Platform) & POSIX PTY Transport (Linux/macOS Only)
- **Evidence:** `VERIFIED` via PyModbus `FramerRTU` (BSD-3-Clause, already installed) and Python stdlib `pty.openpty()` + `tty.setraw()` (`socat` / `sinstruments` pattern).
- **Implementation Strategy (Priority A + B):**
  - Add `ModbusRtuFramer` (using `pymodbus.framer.FramerRTU.check_CRC` / `compute_CRC` — zero hand-rolled CRC!) and `protocol: modbus_rtu` (working over TCP as **Modbus RTU-over-TCP** on Linux/macOS/Windows AND over POSIX PTY on Linux/macOS!).
  - Add `PosixPtyTransport` (`transport.type: "pty"`, stdlib `pty`/`tty`/`os`/`asyncio` only) exposing a real slave PTY path (`/dev/pts/*` or `/dev/ttys*`) and optional symlink, with clean FD/symlink teardown.
  - On Windows, `PosixPtyTransport` raises an explicit `RuntimeError` explaining Windows WHQL driver signing limitations (never claiming unsupported Windows virtual COM support).
- **Verification:**
  - Independent `pymodbus` `AsyncModbusTcpClient(..., framer=FramerType.RTU)` over real TCP (cross-platform!).
  - Independent POSIX file-descriptor / `termios` raw client (and `pymodbus` `FramerRTU` CRC verification) over real kernel PTY on macOS/Linux!

### Decision M4-4: Standard JSONL Traffic Recorder, Redaction & Bounded Replay
- **Evidence:** `VERIFIED` for structured NDJSON/JSONL tracing & redaction; avoids GPL-2.0 (`scapy`) and unmaintained 2022 packet libs (`dpkt`, `python-pcapng`).
- **Implementation Strategy (Priority B — Integrate on `EventBus`):**
  - `TrafficRecorder` (`src/virtrig/recording.py`) subscribes to `EventBus`, writes standard JSON Lines (`.jsonl`) containing session/connection/frame/fault events with configurable regex and hex redaction rules, exposed in CLI via `virtrig run <cfg> --record trace.jsonl`.
  - `ReplayProtocolAdapter` (`protocol: replay`) loads a recorded `.jsonl` trace and deterministically replays matched frames (`exact_hex` or `sequential` matching, with optional `modbus_mbap_echo_tid: true` for Modbus TCP transaction-ID rewriting), explicitly documenting that raw replay is not full stateful device emulation.

---

## 2. Rejected Approaches (With Documented Reasons)

1. **`scapy` (`GPL-2.0-only`):** Rejected due to license incompatibility with Apache-2.0.
2. **`dpkt` & `python-pcapng`:** Rejected due to 4+ years without upstream releases (`2022`) and unnecessary L2/L3 overhead for framed application traces.
3. **`pyserial` & `pyserial-asyncio` as runtime dependencies:** Rejected because `pyserial` (`3.5`, 2020) is low-activity, `pyserial-asyncio` (`0.6`, 2021) is abandoned, and stdlib `pty` requires neither.
4. **`umockdev`:** Rejected for core integration because it is Linux-only (`sysfs`/`udev`/`LD_PRELOAD`) and LGPL-2.1.
5. **Windows virtual COM kernel drivers (`com0com`) & electrical RS-485 timing emulation:** Rejected as `UNSOLVED` / impossible without privileged signed drivers or physical hardware.
6. **RFC 2217 server:** Deferred due to experimental status and documented PyModbus negotiation issues (`#2307`).
