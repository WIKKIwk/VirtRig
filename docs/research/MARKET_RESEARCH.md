# Market & Ecosystem Research

> **Project working name:** VirtRig (Open-Source Hardware Integration Testing Platform)
> **Scope:** Evidence-based landscape analysis of virtual hardware simulation, industrial/laboratory protocol emulation, TCP fault injection, and hardware-in-the-loop (HIL) testing tools.

## 1. Executive Summary

Software engineers building applications that communicate with physical devices—industrial PLCs, laboratory balances, sensors, medical/lab instruments, warehouse scales, and custom embedded TCP controllers—face a fragmented tooling landscape. Existing solutions cluster into four disconnected silos:

1. **Single-protocol libraries & emulators** (e.g., PyModbus, `mt-sics-emulator`, `diagslave`, Prosys OPC UA Simulation Server) that implement one protocol well but offer no unified multi-device orchestration, shared scenario runner, or cross-protocol test SDK.
2. **Domain-specific instrument frameworks** (e.g., `sinstruments`, `PyVISA-sim`) built for synchrotron/SCPI labs, often tied to legacy concurrency models (`gevent`), copyleft licenses (`GPL-3.0`), or VISA-only abstractions without first-class deterministic fault injection.
3. **Layer-4 network chaos proxies** (e.g., Shopify `Toxiproxy`) that provide reliable TCP fault injection but require an existing upstream device/server and are intentionally protocol-blind (cannot corrupt a specific command response, alter device register state, or simulate protocol-level framing failures).
4. **Firmware / board-level HIL stacks** (e.g., `Renode`, `Labgrid`) that emulate silicon/MCUs or orchestrate physical test benches—powerful for embedded firmware teams, but far too heavy for application-layer software teams integrating external devices over TCP/Modbus/serial protocols.

Meanwhile, HTTP API testing enjoys an ergonomic, declarative developer experience (Postman, WireMock, Mountebank), yet HTTP-first mocking tools break down on binary framing, TCP stream segmentation, and stateful hardware registers.

**Market gap:** There is no permissively licensed, Python-native, headless-first, multi-protocol virtual hardware integration testing platform that combines:
- Declarative device profiles (YAML/JSON + Pydantic validation),
- Stateful multi-device simulation over real local sockets,
- First-class **protocol-aware and transport-level deterministic fault injection** (explicit random seeds and controllable clocks),
- A clean plugin SDK for community-contributed protocols and device profiles, and
- First-class `pytest` integration testing ergonomics.

---

## 2. Ecosystem Segments Analyzed

### 2.1 Industrial & Fieldbus Protocol Simulators

- **PyModbus** (`https://github.com/pymodbus-dev/pymodbus`, BSD-3-Clause):
  The de facto Python library for Modbus client/server development. Includes an experimental/active-development simulator server (`pymodbus.simulator`) with JSON configuration and an optional HTTP/Web interface for injecting broken frames and error codes ([PyModbus Simulator Documentation](https://pymodbus.readthedocs.io/en/latest/source/simulator.html)).
  *Strengths:* Mature Modbus protocol coverage, permissive license, active community.
  *Limitations:* Modbus-only; breaking API transitions across 2.x/3.x releases; simulator fault features are tied to Modbus internals and marked work-in-progress; mixing sync/async server handlers and socket recovery edge cases recur in issue reports (e.g., [pymodbus #1654](https://github.com/pymodbus-dev/pymodbus/issues/1654), [pymodbus #2326](https://github.com/pymodbus-dev/pymodbus/issues/2326)).

- **ICS Mockery** (`https://github.com/jami/ics-mockery`, Go, *no explicit LICENSE file*):
  Simulates industrial PLCs across OPC UA, Modbus TCP, ADS/TwinCAT 3, and S7/ISO-on-TCP from a single YAML configuration file.
  *Strengths:* Multi-protocol industrial focus, declarative YAML setup.
  *Limitations:* Absence of a `LICENSE` file in the repository defaults to "all rights reserved" under copyright law, blocking safe enterprise and open-source adoption/redistribution; Go binary lacks a Python testing SDK or deterministic fault-scenario runner.

- **Conpot** (`https://github.com/mushorg/conpot`, Python, GPL-2.0):
  Low-to-medium interaction ICS/SCADA honeypot supporting Modbus, S7comm, SNMP, and IEC 60870-5-104.
  *Limitations:* Purpose-built for threat intelligence rather than deterministic application integration testing; simplified state machines; copyleft license; security warning against non-isolated deployment.

- **Commercial & Freeware Industrial Simulators:**
  - **Modbus Slave** (Witte Software, `https://www.modbustools.com/modbus_slave.html`): Commercial per-seat Windows desktop tool; unlicensed mode imposes session timeouts, making parallel Linux/containerized CI pipelines impractical.
  - **diagslave** (FieldTalk, `https://www.modbusdriver.com/diagslave.html`): Freeware proprietary CLI binary for Modbus RTU/ASCII/TCP; reliable for basic smoke tests, but closed-source and lacks programmatic fault injection or dynamic state scenarios.
  - **Prosys OPC UA Simulation Server** (`https://prosysopc.com/products/opc-ua-simulation-server/`): Tiered Free / Evaluation / Professional commercial product; free tier disables custom NodeSet information model imports, and headless Docker CI automation requires a paid Professional license.

### 2.2 Laboratory & Instrument Simulators

- **Sinstruments** (`https://github.com/tiagocoutinho/sinstruments`, Python, GPL-3.0):
  Created for ALBA synchrotron beamline instrumentation. Orchestrates multiple virtual instruments over TCP, UDP, and serial PTYs from YAML/TOML/JSON configs, with Python entry-point plugin discovery and `pytest` helpers.
  *Strengths:* Proven multi-device architecture, custom `MessageProtocol` framing hooks, clean `BaseDevice` abstraction.
  *Limitations:* Licensed under **GPL-3.0** (copyleft friction for commercial/proprietary test suites or embedding); relies on **`gevent`** cooperative monkey-patching rather than standard library `asyncio`; lacks a built-in deterministic fault-injection or declarative scenario engine.

- **MT-SICS Emulator** (`https://github.com/mdcurt/mt-sics-emulator`, Python, MIT):
  Clean-room open-source server implementation of Mettler Toledo's MT-SICS Level 0 and Level 1 command set (`S`, `SI`, `SIR`, `Z`, `ZI`, `T`, `TI`, `TAR`, `TAC`, `@`, `I0–I4`) over TCP and serial, with weight settling curves, Gaussian noise, and an HTTP control API.
  *Strengths:* MIT license, realistic weighing physics, clean-room spec adherence.
  *Limitations:* Single-device-class tool (weighing scales only); not designed as a multi-protocol integration testing platform with shared scenario choreography or transport-layer fault orchestration.

- **PyVISA-sim** (`https://github.com/pyvisa/pyvisa-sim`, Python, MIT):
  Simulated backend for PyVISA supporting YAML-configured SCPI message-based queries.
  *Limitations:* Tied to the PyVISA API layer (client code must use PyVISA rather than raw sockets/third-party drivers); static rule tables without built-in fault injection, timing simulation, or raw network socket exposure for polyglot clients.

### 2.3 Network Fault Injection & API Mocking Tools

- **Toxiproxy** (`https://github.com/Shopify/toxiproxy`, Go, MIT):
  Industry-standard TCP proxy for automated resilience testing. Provides directional toxics (`latency`, `down`, `bandwidth`, `slow_close`, `timeout`, `slicer`, `limit_data`) controlled via HTTP API. Added deterministic PRNG seed support via [PR #610](https://github.com/Shopify/toxiproxy/pull/610).
  *Limitations:*
  1. **Requires an upstream server**—it does not simulate devices itself.
  2. **Intentionally protocol-blind** (Layer 4 byte stream only)—as documented in [Issue #50 ("Protocol aware toxics")](https://github.com/Shopify/toxiproxy/issues/50), core Toxiproxy does not parse application frames, cannot fault a specific request/command cleanly, and cannot mutate device state alongside a transport fault.
  3. Operating multi-device topologies requires juggling extra proxy port mappings in front of separate simulator processes.

- **WireMock** (`https://github.com/wiremock/wiremock`, Apache-2.0) & **Mountebank** (`https://github.com/bbyars/mountebank`, MIT):
  Widely loved for HTTP service virtualization.
  *Limitations for hardware:* WireMock is HTTP/WebSocket-centric and lacks native raw binary TCP server support. Mountebank has a TCP imposter ([Mountebank TCP docs](https://www.mbtest.org/docs/protocols/tcp)), but defaults to treating each TCP packet as one message, represents payloads via UTF-8/base64 strings, and requires custom JavaScript `endOfRequestResolver` scripts to handle binary framing or stateful registers.

### 2.4 Embedded Firmware Emulators & HIL Frameworks

- **Renode** (`https://github.com/renode/renode`, C#/Mono, MIT):
  Instruction-set and peripheral emulator for running unmodified embedded firmware binaries (ARM, RISC-V, etc.) in CI without physical boards.
- **Labgrid** (`https://github.com/labgrid-project/labgrid`, Python, LGPL-2.1+):
  Board-control and `pytest` automation framework targeting physical HIL benches or virtual targets (such as Renode).
- **LabWired** (`https://github.com/w1ne/labwired-core`):
  MCU firmware simulator targeting STM32/ESP32/RP2040 ELF binaries in CI.

*Why these do not replace VirtRig:* Application engineers integrating an off-the-shelf PLC, weighing scale, barcode scanner, or sensor gateway **do not possess the vendor's proprietary firmware ELF binary** to run in Renode, nor do they want to maintain physical power-switched Labgrid benches in CI. They need **wire-protocol-level virtual devices** that speak the exact external TCP/industrial/instrument protocol over real local sockets.

---

## 3. Product Positioning & Differentiation

### Positioning Statement
**VirtRig** is an open-source, headless-first hardware integration testing platform in Python that lets developers define stateful virtual devices, run them over real local network transports, inject deterministic transport- and protocol-level faults via declarative scenarios, and assert application resilience in local development and CI—without physical hardware.

### Core Differentiators

| Dimension | Existing Tools | VirtRig Approach |
| :--- | :--- | :--- |
| **Unified Simulation + Fault Injection** | Requires stitching a protocol simulator + Toxiproxy + custom scripts | Single platform: transport faults, protocol faults, and device state transitions run in one deterministic scenario timeline |
| **Real Wire Interoperability** | PyVISA-sim mocks inside client library; WireMock is HTTP-only | Real `asyncio` local sockets so **any language** (Python, Go, C#, Java, C++, Node.js) connects unmodified |
| **Determinism & Reproducibility** | Probabilistic faults without shared clock/seed coordination | Explicit RNG seed (`seed`) + injectable clock interface (`SystemClock` / `ManualClock`) + structured event log |
| **Modern Python & Licensing** | Sinstruments uses `gevent` + GPL-3.0; ICS Mockery has no license; commercial tools block CI | Pure Python 3.11+ `asyncio`, Pydantic v2, permissive license (MIT vs Apache-2.0 evaluated in ADR-0001) |
| **Extensibility** | Hardcoded protocol servers or JS-in-JSON injection hacks | Clean Python Plugin SDK (transports, protocol adapters, devices, faults) with template and entry-point discovery |
| **Honest Protocol Boundaries** | Vague "supports vendor X" marketing claims | Explicit, versioned protocol subset specs backed by primary specifications and real-client conformance tests |

---

## 4. Sources

1. PyModbus Repository & BSD-3-Clause License — `https://github.com/pymodbus-dev/pymodbus`
2. PyModbus Simulator Documentation — `https://pymodbus.readthedocs.io/en/latest/source/simulator.html`
3. PyModbus Issues `#1654` & `#2326` — `https://github.com/pymodbus-dev/pymodbus/issues/1654`, `https://github.com/pymodbus-dev/pymodbus/issues/2326`
4. Sinstruments Repository & GPL-3.0 License — `https://github.com/tiagocoutinho/sinstruments`
5. MT-SICS Emulator Repository & MIT License — `https://github.com/mdcurt/mt-sics-emulator`
6. ICS Mockery Repository (no LICENSE file) — `https://github.com/jami/ics-mockery`
7. Toxiproxy Repository, MIT License, Issue `#50`, PR `#610` — `https://github.com/Shopify/toxiproxy`, `https://github.com/Shopify/toxiproxy/issues/50`, `https://github.com/Shopify/toxiproxy/pull/610`
8. PyVISA-sim Repository & MIT License — `https://github.com/pyvisa/pyvisa-sim`
9. Renode Repository & MIT License — `https://github.com/renode/renode`
10. Labgrid Repository & LGPL-2.1 License — `https://github.com/labgrid-project/labgrid`
11. Conpot Repository & GPL-2.0 License — `https://github.com/mushorg/conpot`
12. Mountebank TCP Protocol Documentation — `https://www.mbtest.org/docs/protocols/tcp`
13. WireMock Documentation — `https://wiremock.org/docs/`
14. FieldTalk `diagslave` — `https://www.modbusdriver.com/diagslave.html`
15. Witte Software Modbus Slave — `https://www.modbustools.com/modbus_slave.html`
16. Prosys OPC UA Simulation Server Editions — `https://prosysopc.com/products/opc-ua-simulation-server/`
