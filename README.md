# VirtRig

**Open-Source Hardware Integration Testing Platform**

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

VirtRig lets software engineers develop, debug, simulate, and test hardware-dependent applications over **real local TCP connections** without physical devices. Define stateful virtual PLCs, weighing scales, and custom TCP instruments in YAML/JSON or Python, inject deterministic transport- and protocol-layer failures, and verify reconnection and recovery behavior in local development and CI.

> **Status:** Milestone 2 (`v0.2.0`) — Headless core engine, **Generic TCP**, **Modbus TCP**, and **MT-SICS** virtual weighing scale adapters, unified transport & protocol fault injection (including true OS-level `ConnectionRefusedError`), declarative YAML scenarios with triggers & assertions, reusable adapter contract test suite, CLI, and multi-device reference integration. See [`STATUS.md`](STATUS.md).

---

## What Problem Does VirtRig Solve?

Software teams integrating physical hardware (PLCs, industrial scales, lab controllers, barcode/label printers) commonly struggle with:
- Unavailability of physical devices during local development and parallel CI runs.
- Fragile client retry/reconnection logic that only fails in production under timeouts, abrupt TCP disconnects, connection refusal, or malformed wire payloads.
- Protocol-blind proxies (like Toxiproxy) that cannot simulate devices or correlate faults with protocol commands and device state.
- Commercial desktop simulators or copyleft/unlicensed tools that cannot run cleanly in automated CI pipelines.

VirtRig runs stateful virtual devices directly over real local OS sockets (`127.0.0.1:<port>`), so unmodified client code in **any language** (Python, Go, C#, Java, C++, Node.js) is tested end-to-end against realistic hardware behavior and reproducible failure scenarios.

---

## Verified Capabilities (`v0.2.0`)

- **Protocol Adapters (real-network tested):**
  - **`generic_tcp`** — Declarative text & binary request-response rules, regex state capture, 4 framing codecs (`delimiter`, `length_prefix`, `fixed_length`, `raw`). See [`docs/protocols/GENERIC_TCP.md`](docs/protocols/GENERIC_TCP.md).
  - **`modbus_tcp`** — Stateful Modbus TCP server built on `pymodbus` PDU codecs supporting Coils, Discrete Inputs, Input Registers, Holding Registers, read-only mappings, configurable unit IDs, dynamic state updates, function codes `0x01`–`0x06`, `0x0F`, `0x10`, and standard exception codes (`0x01`–`0x04`, `0x06`, `0x0B`). Verified against independent `pymodbus` async and sync clients. See [`docs/protocols/MODBUS_TCP.md`](docs/protocols/MODBUS_TCP.md).
  - **`mt_sics`** — Virtual industrial weighing scale implementing verified METTLER TOLEDO MT-SICS Level 0 & core Level 1 commands (`I0`–`I4`, `S`, `SI`, `SIR` continuous streaming, `Z`, `ZI`, `T`, `TI`, `TA`, `TAC`, `@`, `ES`/`ET`/`EL`), gross/net/tare/zero state, overload/underload, and 10-character right-aligned precision formatting. See [`docs/protocols/MT_SICS.md`](docs/protocols/MT_SICS.md).
- **Unified Fault Injection (Transport, Protocol & Device Layers):**
  - **Transport layer:** `delay` (fixed + seeded jitter), `timeout`, `drop_response`, `disconnect` (before/after response), `partial_response` (chunked or truncated), `unavailable` (reject after accept), and true OS-level `connection_refused` (listener closed -> genuine `ConnectionRefusedError`) with automatic same-port recovery.
  - **Protocol layer:** `malformed_payload` (seeded byte corruption, truncation, raw replacement) and `protocol_error` (Modbus `ExceptionResponse`, MT-SICS `ET`/`EL`/`S I`).
  - **Device layer:** `state_change` (atomic state mutation on trigger).
- **Declarative YAML Scenarios:** Multi-device initial states, scheduled state/fault steps, request-triggered hooks (`triggers`), `wait_for_event`, and built-in declarative assertions (`state`, `event_count`, `fault_triggered`, `protocol_interaction`).
- **Community Adapter SDK & Contract Suite:** Add a new protocol adapter without modifying the engine and verify it in one call with `verify_adapter_contract(...)`.

---

## Quick Start

### 1. Install (Development)

```bash
uv sync --dev
```

Or with `pip`:

```bash
pip install -e ".[dev]"
```

### 2. Run the Multi-Device Reference Integration (No Physical Hardware)

An independent controller ([`examples/factory_station/controller.py`](examples/factory_station/controller.py) — zero VirtRig imports) communicates over real TCP sockets with a **Modbus TCP PLC**, an **MT-SICS weighing scale**, and a **Generic TCP label printer**, exercising normal operation, overload rejection, real OS-level `ConnectionRefusedError`, MT-SICS `ET` errors, abrupt TCP disconnects, retries, recovery, and automated assertions:

```bash
uv run python examples/factory_station/run_station.py
```

### 3. Validate & Run Profiles from the CLI

```bash
# Validate a multi-device YAML profile and scenario
virtrig validate examples/scenarios/weighing_line_scenario.yaml

# Start virtual devices and stream structured communication logs
virtrig run examples/failure_recovery/profile.yaml

# Execute a named scenario to completion
virtrig scenario examples/failure_recovery/profile.yaml --name outage_and_recovery

# List built-in and discovered entry-point plugins
virtrig plugins
```

### 4. Use in Automated Integration Tests (`pytest`)

```python
import pytest
from pymodbus.client import AsyncModbusTcpClient
from virtrig import EngineConfig, FaultRuleConfig, SimulationHarness, build_modbus_tcp_device_config


@pytest.mark.asyncio
async def test_modbus_client_recovers_from_connection_refusal() -> None:
    plc = build_modbus_tcp_device_config("plc-1", holding_registers={0: 42})
    async with SimulationHarness(EngineConfig(devices=[plc])) as harness:
        host, port = harness.get_address("plc-1")

        # Close listener -> genuine OS-level ConnectionRefusedError
        await harness.inject_fault(
            FaultRuleConfig(id="plc-down", device_id="plc-1", kind="connection_refused")
        )
        client = AsyncModbusTcpClient(host=host, port=port, timeout=0.5, retries=0)
        assert await client.connect() is False

        # Recover listener on the exact same (host, port)
        await harness.remove_fault("plc-down")
        assert await client.connect() is True
        res = await client.read_holding_registers(0, count=1, device_id=1)
        assert res.registers == [42]
        client.close()
```

---

## Documentation

- [`STATUS.md`](STATUS.md) — Current progress, verified test results, and platform status.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Headless modular architecture and request pipeline.
- [`docs/protocols/GENERIC_TCP.md`](docs/protocols/GENERIC_TCP.md) | [`MODBUS_TCP.md`](docs/protocols/MODBUS_TCP.md) | [`MT_SICS.md`](docs/protocols/MT_SICS.md) — Verified protocol subsets and explicit exclusions.
- [`docs/PLUGIN_DEVELOPMENT.md`](docs/PLUGIN_DEVELOPMENT.md) — Adapter development guide, lifecycle contract, and reusable contract test suite.
- [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) — Measured startup latency, memory footprint, and 100-device concurrency benchmarks.
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — Milestone progress and planned future work.
- [`docs/research/`](docs/research/MARKET_RESEARCH.md) — Evidence-based ecosystem research and primary protocol sources.
- [`docs/adr/`](docs/adr/0001-licensing-evaluation.md) — Architecture Decision Records (`0001`–`0004`).

---

## Explicitly Unsupported Functionality (`v0.2.0`)

- **Transports:** Serial/PTY, UDP, TLS/mTLS, USB, Bluetooth, and RFID are not implemented in `v0.2.0`.
- **Protocols:** OPC UA, S7comm, Modbus RTU/ASCII, Modbus file records (`0x14`/`0x15`) / FIFO (`0x18`) / MEI (`0x2B`), and MT-SICS Level 2/3 vendor-specific commands are explicitly out of scope.
- **Graphical UI:** Intentionally excluded from Milestone 2; the platform remains strictly headless-first.

---

## License

Licensed under the **Apache License, Version 2.0**. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
