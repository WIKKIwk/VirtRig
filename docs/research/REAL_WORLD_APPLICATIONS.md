# Real-World Industrial & Hardware Application Survey

**Research Date:** 2026-12-09  
**VirtRig Baseline:** `v0.6.0` (published on PyPI: `pip install virtrig`)  
**Engineering Principle:** Discover -> Research -> Verify -> Reuse -> Integrate -> Standardize -> Document.

---

## 1. Objective

Move beyond self-authored protocol clients (`pymodbus`, `libmodbus`, `tokio-modbus`, `pyserial`, `jSerialComm`) and evaluate **existing, maintained, third-party open-source applications** that communicate with industrial and serial hardware. Identify candidates that:

1. Support protocols and transports already implemented and verified in VirtRig `v0.6.0` (`modbus_tcp`, `modbus_rtu`, `mt_sics`, `generic_tcp`, `tcp`, `pty`, `serial`, Linux `socketcan`).
2. Can be configured through their own standard configuration interfaces (YAML, JSON flows, REST API, CLI flags) with **zero source-code modifications**, **zero VirtRig imports**, and **no monkey-patching**.
3. Expose real-world developer pain points documented in upstream issue trackers (word-order/endianness mismatches, coalesced vs. sparse register reads, serial line framing, timeouts, forced disconnects, and automatic reconnection).

---

## 2. Candidate Application Evaluation Matrix

All upstream versions, licenses, star counts, and issue references below were verified directly against upstream GitHub repositories and package registries on `2026-12-09`.

| Application | Upstream Repository | Verified Version | License | Relevant Protocols / Transports | Hardware Dependency & Test Pain Point | Status in Milestone 15 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Node-RED** + `node-red-contrib-modbus` + `node-red-node-serialport` | [node-red/node-red](https://github.com/node-red/node-red), [BiancoRoyal/node-red-contrib-modbus](https://github.com/BiancoRoyal/node-red-contrib-modbus), [node-red/node-red-nodes](https://github.com/node-red/node-red-nodes) | `5.0.10` / `5.62.1` / `2.1.1` | Apache-2.0 / BSD-3-Clause / Apache-2.0 | Modbus TCP, Modbus RTU, Serial (ASCII/MT-SICS) | Industrial IIoT flow orchestrator; documented reconnect/timeout issues (`#586`, `#599`, `#602`) and serial framing nuances | **Selected & Live-Verified** (Modbus TCP + MT-SICS PTY) |
| **Home Assistant Core** (`modbus` integration) | [home-assistant/core](https://github.com/home-assistant/core) | `2026.12.1` (`pymodbus==3.13.1`, `modbus-connection==4.12.8`, `tmodbus==1.1.0`) | Apache-2.0 | Modbus TCP, Modbus RTU-over-TCP, Modbus Serial | Widely deployed home/building automation platform; solar inverters, HVAC, PLCs; documented reconnect/unavailable & swap issues (`#182426`, `#186044`, `#190475`, `#195797`, `#128554`) | **Selected & Live-Verified** (Modbus TCP: `FLOAT32` CDAB, `UINT16`, `switch` coil, faults) |
| **FUXA** (Web SCADA / HMI) | [frangoteam/FUXA](https://github.com/frangoteam/FUXA) | `v1.3.6-3098` (`modbus-serial@8.0.19`) | MIT | Modbus TCP, Modbus RTU (Serial) | Full open-source Web SCADA/HMI server with tag historian & REST API; documented Modbus TCP/RTU polling and disconnect issues (`#2395`, `#1670`, `#211`) | **Selected & Live-Verified** (Modbus TCP + Modbus RTU over POSIX PTY) |
| **InfluxData Telegraf** (`inputs.modbus`) | [influxdata/telegraf](https://github.com/influxdata/telegraf) | `v1.39+` (Go) | MIT | Modbus TCP, Modbus RTU (Serial) | Time-series telemetry agent; documented Modbus transaction-ID desync & timeout recovery (`#14317`, `#20091`) | Deferred (Go toolchain absent on macOS test host; drafted as community task `docs/issues/20-*`) |
| **Prometheus `modbus_exporter`** | [RichiH/modbus_exporter](https://github.com/RichiH/modbus_exporter) | `v0.4.0` (Go) | Apache-2.0 | Modbus TCP, Modbus RTU | Prometheus metrics exporter for industrial Modbus devices | Deferred (Go toolchain absent on host; strong community/CI candidate) |
| **ThingsBoard IoT Gateway** | [thingsboard/thingsboard-gateway](https://github.com/thingsboard/thingsboard-gateway) | `3.8.7` (Python) | Apache-2.0 | Modbus TCP/RTU, Serial, CAN | Edge IoT connector requiring a ThingsBoard broker/server for end-to-end telemetry | Not selected for M15 (requires separate ThingsBoard server/MQTT broker stack) |
| **`mbpoll`** | [epsilonrt/mbpoll](https://github.com/epsilonrt/mbpoll) | `1.5.x` (C, `libmodbus`) | GPL-3.0 | Modbus TCP, Modbus RTU (Serial) | CLI diagnostic tool (already superseded by direct C `libmodbus` interop in Milestone 7) | Not selected (CLI utility rather than long-running multi-scenario app) |
| **`cantools` / `can-utils`** | [cantools/cantools](https://github.com/cantools/cantools), [linux-can/can-utils](https://github.com/linux-can/can-utils) | `45.3.1` / Linux distro | MIT / GPL-2.0 | Linux SocketCAN (`vcan0`, `vxcan0`) | DBC signal monitoring and CAN bus CLI tools; Linux-only (`AF_CAN` kernel required) | `can-utils` & `python-can` already verified on Linux `vcan0` (M10); DBC ECU reserved in [Issue #15](https://github.com/WIKKIwk/VirtRig/issues/15) |
| **Serial Studio** | [Serial-Studio/Serial-Studio](https://github.com/Serial-Studio/Serial-Studio) | `3.x` (C++/Qt) | GPL-3.0 / Commercial | Serial, TCP | Desktop telemetry dashboard; Qt GUI automation less suitable for headless CI | Not selected (Qt serial interop reserved in [Issue #17](https://github.com/WIKKIwk/VirtRig/issues/17)) |
| **`tio`** | [tio/tio](https://github.com/tio/tio) | `3.x` (C) | GPL-2.0 | POSIX Serial / PTY | Interactive serial terminal emulator | Not selected (interactive TTY tool rather than automated industrial client) |
| **openHAB** (`modbus` binding) | [openhab/openhab-addons](https://github.com/openhab/openhab-addons) | `5.x` (Java/OSGi) | EPL-2.0 | Modbus TCP, Modbus Serial | Heavyweight Java/OSGi runtime; viable future community verification target | Deferred (heavyweight OSGi provisioning; Home Assistant + FUXA + Node-RED cover automation, SCADA, and IIoT) |

---

## 3. Verified Upstream Developer Pain Points

Inspecting live upstream GitHub issues revealed recurring, hardware-dependent testing pain points that map directly onto VirtRig's deterministic simulation capabilities:

1. **Node-RED (`BiancoRoyal/node-red-contrib-modbus`):**
   - [`#586`](https://github.com/BiancoRoyal/node-red-contrib-modbus/issues/586) — Disabling "Reconnect on timeout" still tears down and rebuilds client connections after a timeout.
   - [`#599`](https://github.com/BiancoRoyal/node-red-contrib-modbus/issues/599), [`#602`](https://github.com/BiancoRoyal/node-red-contrib-modbus/issues/602) — Connection recovery, queue behavior, and timeout handling across long-running flows.
   - **Serial framing (`node-red-node-serialport`):** Real serial instruments such as MT-SICS balances terminate responses with `CRLF` (`\r\n`). Misconfiguring the split delimiter (`\r\n` vs `\n`) causes frame desynchronization across consecutive weighing requests.
2. **Home Assistant Core (`home-assistant/core` `modbus` integration):**
   - [`#182426`](https://github.com/home-assistant/core/issues/182426), [`#186044`](https://github.com/home-assistant/core/issues/186044), [`#190475`](https://github.com/home-assistant/core/issues/190475), [`#195797`](https://github.com/home-assistant/core/issues/195797), [`#128554`](https://github.com/home-assistant/core/issues/128554) — Real-world Modbus entity unavailability, timeout/retry loops, reconnect cycles, coil verification (`verify`), and multi-register endianness (`swap: word` vs. `swap: byte` vs. unswapped `ABCD`).
   - Developers editing `configuration.yaml` for solar inverters, heat pumps, or PLCs rarely have a spare physical device on their laptop to test failure recovery or `swap` settings safely.
3. **FUXA Web SCADA/HMI (`frangoteam/FUXA`):**
   - [`#2395`](https://github.com/frangoteam/FUXA/issues/2395), [`#1670`](https://github.com/frangoteam/FUXA/issues/1670), [`#211`](https://github.com/frangoteam/FUXA/issues/211) — Modbus TCP connection stability, Modbus RTU serial communication, and coalesced block reads across non-contiguous register maps.
   - SCADA engineers building HMI views, DAQ historians, and alarm rules benefit directly from a deterministic virtual PLC + virtual RTU serial device that can inject repeatable timeouts and socket drops.
4. **InfluxData Telegraf (`influxdata/telegraf`):**
   - [`#14317`](https://github.com/influxdata/telegraf/issues/14317), [`#20091`](https://github.com/influxdata/telegraf/issues/20091) — Modbus TCP transaction ID desynchronization after transient timeouts and coalesced register optimization edge cases.

---

## 4. Selection Summary for Independent Execution

To cover **three distinct architectural domains** (IIoT flow orchestration, home/building automation core, and full Web SCADA/HMI) across **three protocols** (`modbus_tcp`, `modbus_rtu`, `mt_sics`) and **two real OS transports** (`tcp` and POSIX `pty`) on the available macOS `arm64` verification host (`Python 3.12`/`3.14` + `Node.js v22.23.1`), Milestone 15 selected and executed:

1. **Node-RED `5.0.10`** (`node-red-contrib-modbus@5.62.1` + `node-red-node-serialport@2.1.1`) — Modbus TCP + MT-SICS over real POSIX PTY.
2. **Home Assistant Core `2026.12.1`** (`homeassistant.components.modbus`) — Modbus TCP (`FLOAT32` `CDAB`, `UINT16`, `switch` coil with `verify: {}`).
3. **FUXA `v1.3.6-3098`** (`modbus-serial@8.0.19`) — Modbus TCP (`Float32` `ABCD`, `UInt16`, `Bool` coil) + Modbus RTU over real POSIX PTY.

All three applications were installed from upstream releases in isolated directories outside this repository and executed unmodified against the **published PyPI `virtrig==0.6.0`** package. Full execution logs, outputs, and evidence-driven gap analysis are recorded in [`docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`](../audits/APPLICATION_COMPATIBILITY_REPORT.md).
