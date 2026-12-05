# Competitor & Ecosystem Matrix

> Every entry below is verified against public repository metadata, official documentation, or vendor product pages as of this research phase. No features or limitations have been fabricated.

## 1. Feature & Architecture Comparison Matrix

| Tool | Primary Language | License | Protocols / Transports | Multi-Device Orchestration | Stateful Device Model | Fault Injection | Deterministic Seed / Clock | Extension Mechanism | Primary Limitation for Hardware Integration Testing |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **PyModbus (Simulator)** | Python (`asyncio`) | BSD-3-Clause | Modbus TCP, RTU, ASCII, TLS | Partial (unit IDs / contexts) | Yes (coils & registers) | Partial (HTTP/Web API for broken frames & errors; marked WIP) | No unified scenario clock | Python custom datablocks & callbacks | Single protocol (Modbus only); breaking API changes across versions; no cross-protocol scenario/test SDK. |
| **Sinstruments** | Python (`gevent`) | GPL-3.0 | TCP, UDP, Serial PTY (custom `MessageProtocol`) | Yes (YAML/TOML/JSON server) | Yes (`BaseDevice` subclasses) | None built-in | No | Python `BaseDevice` + entry points | **GPL-3.0** copyleft friction; `gevent` cooperative blocking hazards; no declarative fault-injection or scenario engine. |
| **MT-SICS Emulator** (`mdcurt/mt-sics-emulator`) | Python | MIT | MT-SICS (Level 0/1) over TCP & RS-232/Serial | Single device focus | Yes (weight physics, noise, tare, zero) | Minimal (noise/instability via HTTP API) | Partial (physical model) | Fork / Python code | Purpose-built for weighing scales only; no generic multi-protocol framework or CI fault scenario runner. |
| **ICS Mockery** (`jami/ics-mockery`) | Go | **None** (All rights reserved) | OPC UA, Modbus TCP, ADS/TwinCAT 3, S7/ISO-on-TCP | Yes (single YAML file) | Yes (YAML nodes) | None documented | No | Go source modification | **No open-source license**; cannot safely embed/redistribute; no Python SDK or fault injection engine. |
| **Toxiproxy** (`Shopify/toxiproxy`) | Go (HTTP API + polyglot clients) | MIT | Raw TCP proxy (Layer 4 only) | Multiple proxies on separate ports | **No** (requires real upstream server) | **Strong L4** (latency, down, bandwidth, timeout, slicer, limit_data, slow_close) | Seed added (PR #610); real-time clock | Custom Go toxics via `Pipe()` | Does not simulate devices; intentionally protocol-blind ([Issue #50](https://github.com/Shopify/toxiproxy/issues/50)); cannot correlate faults with protocol frames or device state. |
| **PyVISA-sim** | Python | MIT | VISA message-based (SCPI) in-process backend | Multiple virtual VISA resources | Basic YAML state/property maps | None built-in | No | YAML device files | In-process PyVISA backend only; cannot test non-PyVISA clients over real TCP sockets; no fault/timing engine. |
| **Mountebank** | Node.js (JS) | MIT | HTTP, HTTPS, TCP, SMTP | Multiple imposters | Via JS injection scripts | Basic latency/wait/close behaviors | No | JS predicate/response injection | Defaults to 1 TCP packet = 1 message; UTF-8/base64 string payload model requires manual JS `endOfRequestResolver` for binary framing. |
| **WireMock** | Java | Apache-2.0 | HTTP, HTTPS, WebSockets | Stub mappings | Stateful scenarios (HTTP) | HTTP faults (delays, malformed HTTP, resets) | No | Java extensions | HTTP-centric; no native raw TCP binary hardware socket server. |
| **Renode** | C# (.NET/Mono) | MIT | Full MCU/SoC emulation (UART, CAN, Ethernet, etc.) | Multi-node virtual networks | Cycle/firmware-accurate | Network/peripheral scripting | **Strong** (virtual time) | C# peripherals / Python hooks | Requires target **firmware binary** (ELF); overkill when testing host apps against off-the-shelf vendor hardware. |
| **Labgrid** | Python | LGPL-2.1+ | Physical HIL (serial, SSH, power, flashers) or Renode | Lab coordinator + targets | Physical/virtual DUT state | Power cycling / physical resets | No | Python drivers & `pytest` plugin | Designed for managing physical test benches; requires real boards or an external emulator like Renode. |
| **Conpot** | Python | GPL-2.0 | Modbus, S7comm, SNMP, IEC-104 | Honeypot templates | Low-interaction templates | None (attack logging) | No | XML/Python templates | Security honeypot, not a deterministic CI test simulator; GPL-2.0; simplified state model. |
| **diagslave** | C/C++ (binary) | Proprietary Freeware | Modbus TCP, RTU, ASCII | Single process per instance | Basic register table | None | No | None (closed binary) | Closed-source binary; no fault injection, scripting, or multi-protocol support. |
| **Modbus Slave** (Witte) | Windows Desktop | Commercial (Per-seat) | Modbus TCP/RTU/ASCII | Multi-window GUI | Registers + manual edits | Manual error toggles | No | Proprietary scripting | Paid per-seat Windows desktop tool; trial timeouts block unattended Linux CI. |
| **Prosys OPC UA Sim Server** | Java | Commercial / Tiered Free | OPC UA | Address space nodes | Simulated signals | Limited | No | NodeSet XML (Pro only) | Free edition disables custom models; headless Docker CI requires paid Professional license. |

---

## 2. Key Architectural Lessons Learned

1. **Adopt Sinstruments' separation of Transport, Framing, and Device—but use `asyncio` and a permissive license.**
   Sinstruments proved that YAML-configured multi-device servers + Python entry-point plugins + `pytest` helpers match hardware developers' workflows. Replacing `gevent` with standard-library `asyncio` eliminates monkey-patching hazards and lowers the contributor barrier.
2. **Adopt Toxiproxy's clean fault taxonomy—but fuse it with protocol & device state awareness.**
   Toxiproxy's toxics (`latency`, `timeout`, `slicer`, `down`, `limit_data`) represent real failure modes engineers need, and PR #610 proved deterministic seeding matters for CI. Bringing these primitives *inside* the virtual device transport + protocol pipeline removes the extra proxy hop and unlocks **command-specific** and **state-correlated** faults (e.g., "drop the 2nd response after command `READ`, then transition scale to unstable").
3. **Reuse mature protocol libraries (e.g., PyModbus) rather than re-implementing complex stacks.**
   Writing a compliant Modbus server from scratch duplicates years of edge-case hardening in BSD-3-Clause PyModbus. VirtRig should wrap and adapt established libraries where license-compatible, keeping core framing/generic TCP lightweight and dependency-minimal.
4. **Never rely on in-process client mocking alone (PyVISA-sim lesson).**
   Exposing real local TCP sockets (`127.0.0.1:<ephemeral_port>`) guarantees that real socket framing, partial reads, reconnection loops, and non-Python client applications are exercised end-to-end.
5. **Avoid ambiguous licensing (ICS Mockery lesson) and CI-unfriendly commercial gates.**
   An explicit, OSI-approved permissive license (MIT or Apache-2.0—evaluated in `docs/adr/0001-licensing-evaluation.md`) is mandatory for open-source ecosystem adoption.

---

## 3. Verifiable Sources

- PyModbus: `https://github.com/pymodbus-dev/pymodbus`, `https://pymodbus.readthedocs.io/en/latest/source/simulator.html`
- Sinstruments: `https://github.com/tiagocoutinho/sinstruments`
- MT-SICS Emulator: `https://github.com/mdcurt/mt-sics-emulator`
- ICS Mockery: `https://github.com/jami/ics-mockery`
- Toxiproxy: `https://github.com/Shopify/toxiproxy`, `https://github.com/Shopify/toxiproxy/issues/50`, `https://github.com/Shopify/toxiproxy/pull/610`
- PyVISA-sim: `https://github.com/pyvisa/pyvisa-sim`
- Mountebank: `https://www.mbtest.org/docs/protocols/tcp`
- WireMock: `https://wiremock.org/docs/`
- Renode: `https://github.com/renode/renode`
- Labgrid: `https://github.com/labgrid-project/labgrid`
- Conpot: `https://github.com/mushorg/conpot`
- FieldTalk `diagslave`: `https://www.modbusdriver.com/diagslave.html`
- Witte Software Modbus Slave: `https://www.modbustools.com/modbus_slave.html`
- Prosys OPC UA Simulation Server: `https://prosysopc.com/products/opc-ua-simulation-server/`
