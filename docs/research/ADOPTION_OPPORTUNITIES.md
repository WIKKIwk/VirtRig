# Developer Discoverability & External Adoption Opportunities

**Date:** 2026-12-07  
**Policy:** Research-only documentation and maintainer-reviewable response drafts. **Zero unsolicited comments, advertisements, promotional PRs, or automated posts have been published.**

---

## 1. Where Developers Actually Encounter Hardware-Dependent Testing Problems

Queries against live Stack Overflow questions and GitHub Discussions across Python testing, Modbus (`pymodbus`, `pyModbusTCP`, `NModbus`), serial (`pyserial`, POSIX PTYs), and industrial automation communities reveal four recurring pain points:

1. **Testing Modbus clients without physical PLCs—especially multi-unit, timeout, disconnect, and reconnect recovery bugs.**
2. **Emulating serial ports (`pyserial`) in unit/integration tests and CI pipelines without root access or brittle `socat` scripts.**
3. **Reproducing silent timeouts, incomplete frames, and socket drops deterministically in `pytest` without hanging CI runners.**
4. **Testing multi-device industrial workflows (e.g., Modbus PLC + weighing scale / ASCII sensor) with realistic fault injection.**

---

## 2. Verified Community Discussions & Honest Fit Assessment

### Opportunity 1 — Reproducing Modbus TCP Drops & Auto-Reconnect Behavior
- **Original Source URL:** <https://github.com/pymodbus-dev/pymodbus/discussions/3024> (*"ModbusTcpClient always connected and recconect when droped."*)
- **Developer Problem:** Developers using `pymodbus` need to verify that long-running clients cleanly detect dropped TCP links and reconnect without hanging or losing state.
- **Relevant VirtRig Capability:** Real local `modbus_tcp` endpoint + deterministic `disconnect` fault injection + OS-level `set_refusing_connections(True/False)` on the exact same port (`examples/regression_scenarios/modbus_outage_reconnect.yaml`).
- **Reproducible Example:**
  ```python
  from virtrig import DeviceConfig, EngineConfig, FaultRuleConfig, SimulationHarness

  cfg = EngineConfig(
      devices=[
          DeviceConfig(
              id="plc", protocol="modbus_tcp", protocol_options={"holding_registers": {0: 42}}
          )
      ]
  )
  async with SimulationHarness(cfg) as h:
      host, port = h.get_address("plc")
      await h.inject_fault(
          FaultRuleConfig(id="drop", device_id="plc", kind="disconnect", max_triggers=1)
      )
      # Connect client -> verify error -> reconnect -> verify register 0 == 42
  ```
- **Existing Alternatives:** Custom `pymodbus` server scripts, `ModbusSimulatorServer`, or `Shopify/toxiproxy` in front of a simulator.
- **Remaining Limitations:** VirtRig simulates application/transport disconnects on localhost; it does not emulate physical Ethernet link-down events or router NAT idle table expirations.
- **Would mentioning VirtRig genuinely help?** **Yes** — specifically when the developer wants deterministic one-shot `disconnect` and `ECONNREFUSED` tests inside `pytest` without running external proxies.

### Opportunity 2 — Hosting Multiple Modbus Unit/Slave IDs on One Localhost Endpoint
- **Original Source URL:** <https://stackoverflow.com/questions/74923049/pymodbustcp-can-you-host-multiple-servers-in-the-same-program-with-different-sla> (*"pyModbusTCP can you host multiple servers in the same program with different Slave ID's yet connecting to the same IP address?"*)
- **Developer Problem:** Simulating a Modbus TCP gateway exposing multiple slave/unit IDs behind a single IP/port, or multiple independent devices in one test process.
- **Relevant VirtRig Capability:** `modbus_tcp` supports `unit_ids: [1, 2, 3]` on a single endpoint and `SimulationHarness` runs multiple isolated devices on ephemeral ports in one asyncio loop.
- **Reproducible Example:**
  ```yaml
  devices:
    - id: gateway
      protocol: modbus_tcp
      transport: { type: tcp, host: 127.0.0.1, port: 5020 }
      protocol_options:
        unit_ids: [1, 2, 3]
        holding_registers: { 0: 100 }
  ```
- **Existing Alternatives:** `pymodbus` `ModbusServerContext(slaves={1: ..., 2: ...}, single=False)`.
- **Remaining Limitations:** Within a single `modbus_tcp` device instance, configured `unit_ids` share the device's register store; distinct per-unit register maps currently require separate device ports (or extending the adapter).
- **Would mentioning VirtRig genuinely help?** **Partially** — for *isolated per-unit register maps on a single TCP port*, `pymodbus`'s `ModbusServerContext(single=False)` is currently a more direct fit. Mentioning VirtRig is only appropriate if the user wants multi-port gateway simulation + fault injection.

### Opportunity 3 — Virtual Serial Port Emulation in Python Tests & CI
- **Original Source URL:** <https://stackoverflow.com/questions/2291772/virtual-serial-device-in-python> (Score: 60) and <https://stackoverflow.com/questions/15173614/how-can-i-use-a-pseudoterminal-in-python-to-emulate-a-serial-port> (Score: 5)
- **Developer Problem:** Developers testing `pyserial` or serial hardware clients want a real OS virtual serial device in Python without external `socat` processes or root permissions, while avoiding fragile `unittest.mock` patches that miss framing bugs.
- **Relevant VirtRig Capability:** Built-in stdlib `PosixPtyTransport` (`transport: { type: pty }`) with automatic raw-mode setup, optional symlink path, and zero-FD-leak teardown inside `pytest` (`virtrig_sync` / `virtrig_harness`), supporting `generic_tcp` (ASCII/binary rules), `mt_sics`, and `modbus_rtu`.
- **Reproducible Example:**
  ```python
  from virtrig import DeviceConfig, EngineConfig, SimulationHarness, TransportConfig

  cfg = EngineConfig(
      devices=[
          DeviceConfig(
              id="scale",
              protocol="mt_sics",
              transport=TransportConfig(type="pty"),
              protocol_options={"initial_gross_weight": 50.0},
          )
      ]
  )
  async with SimulationHarness(cfg) as h:
      pty_path, _ = h.get_address("scale")  # e.g. /dev/pts/4 or /dev/ttys012
  ```
- **Existing Alternatives:** Raw `pty.openpty()`, `socat PTY,link=...`, `pyserial`'s `loop://` URL, `com0com` (Windows).
- **Remaining Limitations:** **Linux and macOS only** — VirtRig explicitly does *not* provide virtual `COMx` ports on Windows (kernel driver signing constraint); on Windows, use RTU-over-TCP or WSL. Also does not emulate electrical RS-232/RS-485 signals (RTS/CTS, baud timing).
- **Would mentioning VirtRig genuinely help?** **Yes (for Linux/macOS integration tests)** — especially when developers want a stateful protocol responder + fault injection behind the PTY rather than writing raw `os.read`/`os.write` loops by hand.

### Opportunity 4 — Testing `pyserial-asyncio` Applications in Unit/Integration Tests
- **Original Source URL:** <https://stackoverflow.com/questions/47765822/unit-testing-with-pyserial-asyncio> (*"Unit Testing With Pyserial-Asyncio"*)
- **Developer Problem:** Testing async serial clients (`pyserial-asyncio` or `asyncio`) cleanly in `pytest` without hanging event loops or leaking file descriptors.
- **Relevant VirtRig Capability:** Native `asyncio` `SimulationHarness` + `pytest-asyncio` `Mode.STRICT`-compatible `virtrig_harness` fixture with POSIX PTYs and verified zero-FD-leak shutdown.
- **Existing Alternatives:** Custom `pty.openpty()` fixtures or `unittest.mock` transports.
- **Remaining Limitations:** POSIX only for PTYs; Windows requires TCP transport.
- **Would mentioning VirtRig genuinely help?** **Yes** — directly addresses async lifecycle cleanup and framing tests.

### Opportunity 5 — Testing `NModbus` / Modbus TCP Clients Against Silent Timeouts & Socket Closures
- **Original Source URL:** <https://stackoverflow.com/questions/34463687/nmodbus-tcpclient-connection-closed-on-timeout-error-from-modbus-enabled-device> (Score: 5) and <https://stackoverflow.com/questions/61837356/input-output-modbus-error-invalid-message-incomplete-message-received-exp>
- **Developer Problem:** Clients in C#, Python, Go, Rust, or Node.js misbehave when a field PLC stops responding (timeout), returns truncated bytes, or closes the socket mid-response. Reproducing these reliably against a physical PLC is nearly impossible.
- **Relevant VirtRig Capability:** Standalone CLI (`virtrig run profile.yaml`) running a real `127.0.0.1:<port>` Modbus TCP server with declarative `drop_response`, `partial_response`, `malformed_payload`, and `disconnect` fault rules (verified with C `libmodbus`, Go `simonvetter/modbus`, Rust `tokio-modbus`, and Node.js `modbus-serial`).
- **Reproducible Example:** See [`examples/regression_scenarios/modbus_invalid_and_mismatched_response.yaml`](../../examples/regression_scenarios/modbus_invalid_and_mismatched_response.yaml) and [`examples/regression_scenarios/modbus_partial_and_truncated.yaml`](../../examples/regression_scenarios/modbus_partial_and_truncated.yaml).
- **Existing Alternatives:** `Shopify/toxiproxy` (Layer-4 only, no protocol state), `pymodbus` `ModbusSimulatorServer`, commercial tools (Modbus Slave / ModRSsim2).
- **Remaining Limitations:** Dynamic runtime fault toggling from non-Python test runners awaits the optional Control API ([Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5)); today non-Python suites use YAML declarative scenarios/faults.
- **Would mentioning VirtRig genuinely help?** **Yes** — especially for headless CI pipelines where GUI Windows simulators cannot run.

### Opportunity 6 — Testing Modbus RTU Serial Servers Without Physical Hardware
- **Original Source URL:** <https://stackoverflow.com/questions/69075324/pymodbus-how-to-test-my-serial-rtu-server-over-a-real-serial-port> and <https://github.com/pymodbus-dev/pymodbus/discussions/2994>
- **Developer Problem:** Developers building Modbus RTU tooling struggle to verify CRC-16 framing, slave-ID filtering, and serial reconnection in CI without physical USB-RS485 adapters.
- **Relevant VirtRig Capability:** `protocol: modbus_rtu` works over both `transport: pty` (Linux/macOS) and `transport: tcp` (RTU-over-TCP, cross-platform including Windows), using real CRC-16 framing and exception responses.
- **Existing Alternatives:** `socat` + `pymodbus` serial server, physical loopback dongles.
- **Remaining Limitations:** No Windows virtual `COMx` ports; no RS-485 half-duplex turnaround timing or electrical noise emulation.
- **Would mentioning VirtRig genuinely help?** **Yes** — with an upfront caveat about Windows `COMx` and electrical timing.

---

## 3. Maintainer-Reviewable Response Drafts (Not Posted)

> **Review before any manual posting:** These drafts are strictly technical, disclose alternatives and limitations honestly, and should only be posted manually by the maintainer if a thread is active and the response directly answers the user's question.

### Draft A (For Modbus TCP Drop / Timeout / Reconnect Questions)
> If you want to reproduce TCP drops, silent timeouts, and `ECONNREFUSED` recovery deterministically in `pytest` (without a physical PLC or an external proxy), two solid approaches are:
> 1. **Built-in `pymodbus` `ModbusSimulatorServer`** if you only need Modbus and want to stay inside `pymodbus`.
> 2. **VirtRig** (an Apache-2.0 Python headless virtual device harness I work on: `pip install --pre virtrig`) if you want declarative YAML fault rules (`disconnect`, `drop_response`, `partial_response`, `protocol_error`) and automatic `pytest` fixtures over real `127.0.0.1` sockets.
>
> Example reproducing a one-shot mid-request disconnect and reconnect:
> ```python
> async with SimulationHarness(cfg) as h:
>     host, port = h.get_address("plc")
>     await h.inject_fault(FaultRuleConfig(id="drop", device_id="plc", kind="disconnect", max_triggers=1))
>     # First request fails with disconnect; reconnect and verify normal read
> ```
> *Caveat:* This tests OS loopback socket teardown and reconnection, not physical Ethernet cable/switch timeouts.

### Draft B (For Linux/macOS `pyserial` PTY Integration Testing Questions)
> For Linux and macOS CI, Python's stdlib `pty.openpty()` avoids needing `socat` or root privileges. If you only need echo/loopback, `serial.serial_for_url("loop://")` is the lightest cross-platform option.
>
> If you need a stateful virtual serial device (e.g., ASCII sensor, MT-SICS balance, or Modbus RTU) that responds on a real `/dev/pts/N` or `/dev/ttysNNN` path with automatic raw-mode setup, fault injection, and FD cleanup in `pytest`, VirtRig (`transport: { type: pty }`, Apache-2.0) wraps `pty.openpty()` for that use case.
>
> *Limitations:* POSIX (Linux/macOS) only—Windows virtual `COMx` ports require signed kernel drivers like `com0com`, and PTYs do not emulate baud-rate timing or RS-232 control pins.
