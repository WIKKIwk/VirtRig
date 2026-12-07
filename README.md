# VirtRig

**Real protocols. Virtual devices.**

[![CI](https://github.com/WIKKIwk/VirtRig/actions/workflows/ci.yml/badge.svg)](https://github.com/WIKKIwk/VirtRig/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/virtrig)](https://pypi.org/project/virtrig/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](pyproject.toml)

VirtRig is an open-source, headless hardware simulation and integration testing platform for Python. Define stateful virtual PLCs, weighing scales, and custom devices in YAML or Python, expose them over **real local TCP sockets** (all platforms) or **POSIX pseudo-terminals** (Linux/macOS), record/redact traffic as standard JSON Lines, and inject deterministic transport- and protocol-layer failures in local development and CI—without physical hardware.

---

## Why VirtRig?

Testing software that communicates with physical hardware usually breaks down in one of two ways:
- **Physical test benches** bottleneck parallel CI pipelines, require fragile cabling, and make rare failure modes (abrupt disconnects, partial frames, connection refusals, CRC corruption, unstable scale readings) nearly impossible to reproduce on demand.
- **In-process mocks or Layer-4 proxies** either hide real wire-framing bugs or cannot simulate stateful devices and protocol-specific errors.

VirtRig runs stateful virtual devices directly on `127.0.0.1:<port>` (or `/dev/pts/N` / `/dev/ttysNNN` on POSIX), so unmodified client applications in **any language** (verified over real loopback TCP with Python `pymodbus`, Rust `tokio-modbus`, Go `simonvetter/modbus`, Node.js `modbus-serial`, and C `libmodbus`) connect over real OS endpoints and experience reproducible failures and recoveries.

### Common Use Cases

- **Modbus TCP & Modbus RTU simulation for `pytest` and CI:** Test PLC/gateway polling, word-swapped `FLOAT32` (`CDAB`/`ABCD`) decoding, read-only register protection, timeouts, and reconnection without a physical PLC.
- **Virtual serial port testing on Linux & macOS:** Expose stateful ASCII, MT-SICS, or Modbus RTU devices on real POSIX PTYs (`transport.type: pty`) for `pyserial` / `pyserial-asyncio` integration suites without `socat` or root privileges.
- **Weighing scale & industrial line simulation:** Test multi-device workflows combining METTLER TOLEDO MT-SICS scales, Modbus PLCs, and TCP peripherals with deterministic fault injection and duplicate-operation prevention ([`examples/manufacturing_batcher/`](examples/manufacturing_batcher/README.md)).
- **Reproducing wire-level hardware failures:** Inject silent timeouts (`drop_response`), chunked/truncated frames (`partial_response`), corrupted payloads/CRCs (`malformed_payload`), abrupt TCP disconnects, and OS-level `ECONNREFUSED` outages ([`docs/REGRESSION_SCENARIOS.md`](docs/REGRESSION_SCENARIOS.md)).
- **Authorized traffic capture import & replay:** Convert authorized `tshark -T json` TCP captures into redacted JSONL traces (`virtrig import-trace`) and replay them locally.

---

## Installation

### From PyPI (`pip` or `uv`)

```bash
pip install virtrig
# or pin a specific release:
pip install "virtrig==0.5.0"
```

### From GitHub (latest `main`)

```bash
pip install "git+https://github.com/WIKKIwk/VirtRig.git"
```

### From a local checkout (development)

```bash
git clone https://github.com/WIKKIwk/VirtRig.git
cd VirtRig
uv sync --dev
```

### Docker

```bash
docker build -t virtrig:local .
docker run --rm -p 9100:9100 virtrig:local run examples/profiles/generic_tcp.yaml
```

*(Verified in GitHub Actions `Docker Build & Container Smoke Test` using non-root `python:3.12-slim`.)*

---

## Quick Start

### 1. Scaffold & Start a Virtual Device from the CLI

Works anywhere after `pip install` — no repository checkout required:

```bash
# Check installed version, available components, and host virtual hardware capabilities
virtrig --version
virtrig plugins
virtrig hardware doctor
virtrig hardware list --category serial

# Scaffold a starter YAML device profile (generic_tcp, modbus_tcp, or mt_sics)
virtrig init generic_tcp -o my_sensor.yaml
virtrig validate my_sensor.yaml

# Run the virtual device and optionally record redacted JSONL traffic
virtrig run my_sensor.yaml --record session.jsonl --redact "TOKEN=[A-Za-z0-9]+"
```

### 2. Minimal Python SDK Example (Sync + Real TCP + Fault Recovery)

See [`examples/quickstart/minimal_sdk.py`](examples/quickstart/minimal_sdk.py):

```python
import socket
from virtrig import FaultRuleConfig, SyncSimulationHarness

with SyncSimulationHarness("my_sensor.yaml") as sim:
    host, port = sim.get_address("temp-sensor")

    with socket.create_connection((host, port), timeout=2.0) as sock:
        sock.sendall(b"READ?\r\n")
        print(sock.recv(128).decode().strip())  # TEMP=22.5 STATUS=OK READS=1

    # Close the OS listener -> client observes genuine ConnectionRefusedError
    sim.inject_fault(
        FaultRuleConfig(id="outage", device_id="temp-sensor", kind="connection_refused")
    )
    # Remove the fault -> listener rebinds the exact same port
    sim.remove_fault("outage")
```

### 3. Automatic `pytest` Integration

Installing VirtRig automatically registers its `pytest11` plugin with ready-to-use fixtures (`virtrig_sync`, `virtrig_harness`, `virtrig_modbus_plc`, `virtrig_mt_sics_scale`), working cleanly under both plain `pytest` and `pytest-asyncio` (`Mode.STRICT` and `Mode.AUTO`):

```python
import socket


def test_sensor_profile(virtrig_sync):
    sim = virtrig_sync("my_sensor.yaml")
    host, port = sim.get_address("temp-sensor")

    with socket.create_connection((host, port), timeout=2.0) as sock:
        sock.sendall(b"PING\r\n")
        assert sock.recv(64) == b"PONG\r\n"
```

---

## Supported Protocols & Transports

### Protocols

| Protocol | Adapter ID | Default Framing | Verified Capabilities | Specification & Exclusions |
| :--- | :--- | :--- | :--- | :--- |
| **Generic TCP** | `generic_tcp` | `delimiter` (`\n`) | Text & binary rules, regex state capture, greetings, `delimiter` / `length_prefix` / `fixed_length` / `raw` framers | [`docs/protocols/GENERIC_TCP.md`](docs/protocols/GENERIC_TCP.md) |
| **Modbus TCP** | `modbus_tcp` | `modbus_mbap` | Coils, Discrete Inputs, Input/Holding Registers, FC `0x01`–`0x06`, `0x0F`, `0x10`, typed registers (`INT16`–`FLOAT64`, `STRING`) with `ABCD`/`CDAB`/`BADC`/`DCBA` orders (`pymodbus` codecs), standard exceptions (`0x01`–`0x04`, `0x06`, `0x0B`), unit IDs, read-only maps | [`docs/protocols/MODBUS_TCP.md`](docs/protocols/MODBUS_TCP.md) |
| **Modbus RTU** | `modbus_rtu` | `modbus_rtu` | Verified Modbus subset (FC `0x01`–`0x06`, `0x0F`, `0x10`, typed registers, standard exceptions `0x01`–`0x04`/`0x06`/`0x0B`) over RTU framing with CRC-16 (`pymodbus.framer.FramerRTU`), silent discard on CRC mismatch; works over **TCP (all platforms)** and **POSIX PTY (Linux/macOS)** | [`docs/protocols/MODBUS_RTU_AND_SERIAL.md`](docs/protocols/MODBUS_RTU_AND_SERIAL.md) |
| **MT-SICS Scale** | `mt_sics` | `delimiter` (`\r\n`) | Level 0 & Level 1 (`I0`–`I4`, `S`, `SI`, continuous `SIR`, `Z`, `ZI`, `T`, `TI`, `TA`, `TAC`, `@`, `ES`/`ET`/`EL`), 10-char right-aligned weights, gross/net/tare/zero, overload/underload | [`docs/protocols/MT_SICS.md`](docs/protocols/MT_SICS.md) |
| **Bounded Replay** | `replay` | `raw` / `modbus_mbap` | Replays recorded `.jsonl` `(request, response)` traces (`exact_hex` / `sequential`), optional Modbus TCP Transaction ID echoing (`modbus_mbap_echo_tid`) | [`docs/TRAFFIC_RECORDING_AND_REPLAY.md`](docs/TRAFFIC_RECORDING_AND_REPLAY.md) |

### Transports & Honest Platform Boundaries

| Transport | Type ID | Platforms | Notes & Explicit Boundaries |
| :--- | :--- | :--- | :--- |
| **Local TCP** | `tcp` | Linux, macOS, Windows | Real OS loopback sockets (`127.0.0.1:<port>`), ephemeral `port: 0`, OS-level `connection_refused` |
| **POSIX PTY** | `pty` | Linux, macOS only | Stdlib `pty.openpty()` + raw mode + optional symlink; **not supported on Windows** (WHQL kernel driver signing constraint) and **does not emulate electrical RS-232/RS-485 physics** (baud timing, parity errors, `t3.5` silence). See [`docs/research/UNSOLVED_PROBLEMS.md`](docs/research/UNSOLVED_PROBLEMS.md). |

> **Explicitly out of scope:** Windows virtual COM ports (`COMx`), electrical serial/RS-485 physics, UDP, TLS/mTLS, USB, Bluetooth, RFID, OPC UA, Modbus ASCII, Modbus file/FIFO/MEI codes, MT-SICS Level 2/3 vendor extensions, and graphical UI.

---

## Fault Injection, Traffic Recording & Multi-Device Demo

VirtRig distinguishes **transport-layer**, **protocol-layer**, and **device-state** faults—all reproducible via an explicit RNG `seed` and injectable `Clock`:

- **Transport layer:** `delay` (fixed + seeded jitter), `timeout`, `drop_response`, `disconnect` (`before_response` / `after_response`), `partial_response` (chunked or truncated), `unavailable` (post-accept abort -> `ConnectionResetError`/EOF), `connection_refused` (OS listener closed -> genuine `ConnectionRefusedError` with same-port recovery).
- **Protocol layer:** `malformed_payload` (seeded byte corruption, truncation, raw replace), `protocol_error` (Modbus `ExceptionResponse`, MT-SICS `ET`/`EL`).
- **Device layer:** `state_change` (atomic state mutation on trigger).
- **Observability & Simulated-Device Recording:** Bounded JSON Lines (`.jsonl`) recording of simulated-device traffic (`TrafficRecorder` / `--record`, with `max_records` and `max_file_bytes` limits) and configurable regex/hex redaction (`RedactionRule` / `--redact`) across recorded frame payloads and event metadata. *(Not a physical-device MITM TCP proxy; see [`docs/TRAFFIC_RECORDING_AND_REPLAY.md`](docs/TRAFFIC_RECORDING_AND_REPLAY.md) for redaction and replay boundaries.)*

Run either of the independent multi-device industrial examples (controllers with **zero VirtRig imports** talking to virtual PLCs, weighing scales, and peripherals through injected failures and recovery):

```bash
# Factory station (Modbus TCP PLC + MT-SICS scale + Generic TCP label printer)
uv run python examples/factory_station/run_station.py

# Manufacturing batching line (MT-SICS scale + Modbus TCP PLC + Modbus RTU-over-TCP mixer, dedup & invariants)
uv run python -m examples.manufacturing_batcher.run_demo
```

---

## Architecture Overview

```text
Client App (Python / Rust / Go / Node.js / C / any TCP or POSIX serial client)
        │  Real OS TCP socket (127.0.0.1:<port>) or POSIX PTY (/dev/pts/N)
        ▼
  Transport (tcp / pty) ──► FrameCodec (delimiter / length_prefix / fixed / mbap / rtu / raw)
                                    │
                                    ▼
                           FaultInjectionEngine (seeded RNG + Clock)
                                    │
                                    ▼
                           ProtocolAdapter (generic_tcp / modbus_tcp / modbus_rtu / mt_sics / replay / plugin)
                                    │
                                    ▼
                           DeviceStateStore ──► EventBus ──► TrafficRecorder (.jsonl) & ScenarioEngine
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) (100 concurrent mixed devices start in `~28.6 ms` using `~2.7 MiB` Python heap on macOS arm64).

---

## Verified Compatibility Matrix

| Platform | Python 3.11 | Python 3.12 | Python 3.13 | Verification Source |
| :--- | :---: | :---: | :---: | :--- |
| **Ubuntu Linux** | Passing | Passing | Passing | GitHub Actions CI |
| **macOS** | Passing | Passing | Passing | GitHub Actions CI + Local (`3.11`, `3.12`) |
| **Windows** | Passing | Passing | Passing | GitHub Actions CI (`pty` tests cleanly skipped) |
| **Docker (`python:3.12-slim`)** | — | Passing | — | GitHub Actions CI (`docker-smoke-test`) |

---

## Troubleshooting

- **Upgrading from release candidates (`0.3.0rc1`–`0.5.0rc1`):** Run `pip install --upgrade virtrig` to install stable `0.5.0+` (no `--pre` flag required). Note that `0.5.0` enables strict config validation (`extra="forbid"`), so previously ignored YAML key typos now fail fast during `virtrig validate` / load.
- **`Address already in use` (`OSError` / `EADDRINUSE`) in tests or CI:** Set `transport.port: 0` in your YAML profile (or use `SimulationHarness(..., ephemeral_ports=True)` / `virtrig_sync`, which assigns free OS ports automatically) and read the bound endpoint via `sim.get_address("<device_id>")`.
- **Configuration key typos (`Extra inputs are not permitted`):** Run `virtrig validate <profile.yaml>` before `virtrig run` to verify YAML syntax, registered protocols/transports, and `protocol_options` fields (e.g., `protocol_options`, not `protocol_config`; `unit_ids: [1]`, not `unit_id: 1`).
- **Windows `PosixPtyTransport` `RuntimeError`:** Virtual `COMx` serial ports on Windows require WHQL-signed kernel drivers and are intentionally unsupported. Use `transport.type: tcp` with `protocol: modbus_rtu` (Modbus RTU-over-TCP) on Windows, or run PTY suites on Linux/macOS/WSL.
- **`pytest-asyncio` `Mode.STRICT` fixture errors:** Mark async tests with `@pytest.mark.asyncio` and `await` the `virtrig_harness` factory (`sim = await virtrig_harness(cfg)`), or use `virtrig_sync` in plain synchronous tests without `pytest-asyncio`.
- **Node.js `modbus-serial` RTU-over-TCP timeouts:** In `modbus-serial`, `connectTcpRTUBuffered()` expects 6-byte MBAP headers (Modbus TCP); use `connectTelnet(host, port)` to speak raw CRC-16 Modbus RTU-over-TCP against `protocol: modbus_rtu`.

---

## Documentation & Contributing

- **Getting started & practical examples:** [`examples/profiles/`](examples/profiles/), [`examples/quickstart/minimal_sdk.py`](examples/quickstart/minimal_sdk.py), [`examples/factory_station/`](examples/factory_station/), [`examples/manufacturing_batcher/`](examples/manufacturing_batcher/README.md), [`docs/REGRESSION_SCENARIOS.md`](docs/REGRESSION_SCENARIOS.md)
- **Virtual Hardware Knowledge Base (`docs/hardware/`):** [`docs/hardware/README.md`](docs/hardware/README.md), [`COMPATIBILITY_MATRIX.md`](docs/hardware/COMPATIBILITY_MATRIX.md), [`SOLUTION_REGISTRY.md`](docs/hardware/SOLUTION_REGISTRY.md), [`SECURITY_AND_PRIVILEGES.md`](docs/hardware/SECURITY_AND_PRIVILEGES.md), [`SERIAL.md`](docs/hardware/SERIAL.md), [`USB.md`](docs/hardware/USB.md), [`NETWORK.md`](docs/hardware/NETWORK.md), [`BLUETOOTH.md`](docs/hardware/BLUETOOTH.md), [`HID.md`](docs/hardware/HID.md), [`CAN.md`](docs/hardware/CAN.md), [`GPIO_I2C_SPI.md`](docs/hardware/GPIO_I2C_SPI.md), [`INDUSTRIAL.md`](docs/hardware/INDUSTRIAL.md)
- **Protocols & Recording:** [`docs/protocols/MODBUS_TCP.md`](docs/protocols/MODBUS_TCP.md), [`docs/protocols/MODBUS_RTU_AND_SERIAL.md`](docs/protocols/MODBUS_RTU_AND_SERIAL.md), [`docs/protocols/MT_SICS.md`](docs/protocols/MT_SICS.md), [`docs/TRAFFIC_RECORDING_AND_REPLAY.md`](docs/TRAFFIC_RECORDING_AND_REPLAY.md)
- **Reliability, Interoperability & Evidence:** [`docs/audits/STABLE_RELEASE_READINESS.md`](docs/audits/STABLE_RELEASE_READINESS.md), [`docs/audits/CROSS_PLATFORM_RELIABILITY.md`](docs/audits/CROSS_PLATFORM_RELIABILITY.md), [`docs/audits/EXTENDED_STABILITY_REPORT.md`](docs/audits/EXTENDED_STABILITY_REPORT.md), [`docs/audits/INDEPENDENT_INTEROPERABILITY.md`](docs/audits/INDEPENDENT_INTEROPERABILITY.md), [`docs/audits/RELEASE_VERIFICATION_V0_5_0.md`](docs/audits/RELEASE_VERIFICATION_V0_5_0.md), [`docs/research/SOLUTION_EVIDENCE_MATRIX.md`](docs/research/SOLUTION_EVIDENCE_MATRIX.md), [`docs/research/UNSOLVED_PROBLEMS.md`](docs/research/UNSOLVED_PROBLEMS.md)
- **Write your first adapter:** [`docs/TUTORIAL_FIRST_ADAPTER.md`](docs/TUTORIAL_FIRST_ADAPTER.md) & [`docs/PLUGIN_DEVELOPMENT.md`](docs/PLUGIN_DEVELOPMENT.md)
- **Contributor & release guides:** [`CONTRIBUTING.md`](CONTRIBUTING.md), [`good first issue` tracker](https://github.com/WIKKIwk/VirtRig/labels/good%20first%20issue), [`docs/CONTRIBUTING_PROFILES.md`](docs/CONTRIBUTING_PROFILES.md), [`docs/CONTRIBUTION_OPPORTUNITIES.md`](docs/CONTRIBUTION_OPPORTUNITIES.md), [`docs/RELEASING.md`](docs/RELEASING.md), [`SECURITY.md`](SECURITY.md), [`STATUS.md`](STATUS.md)

---

## Contributors

Thank you to everyone helping build VirtRig, including external contributors:
- [@suirindo](https://github.com/suirindo) — MT-SICS wire-format edge-case conformance tests ([#8](https://github.com/WIKKIwk/VirtRig/pull/8))
- [@qorud02](https://github.com/qorud02) — Modbus V1.1b3 quantity and LSB-first bit-packing boundary conformance tests ([#9](https://github.com/WIKKIwk/VirtRig/pull/9))

See the full [GitHub Contributors](https://github.com/WIKKIwk/VirtRig/graphs/contributors) list and [`CONTRIBUTING.md`](CONTRIBUTING.md) to get involved.

---

## License

Licensed under the **Apache License, Version 2.0**. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
