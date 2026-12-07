# Developer Demand & Search Terminology Research

**Date:** 2026-12-07 (UTC)  
**Baseline Release:** `v0.5.0` (`main` @ `4ba77dd`)  
**Methodology:** Analysis of verified GitHub issues, Stack Overflow questions, upstream library documentation, and industrial automation discussions. Zero fabricated benchmarks or unverified claims.

---

## 1. Executive Summary

Developers searching for ways to test hardware-dependent software without physical test benches rarely search for "hardware simulation platform" first. Instead, they search by **specific OS interface**, **protocol**, or **CI pain point** (for example: *"virtual serial port testing in CI"*, *"Modbus TCP simulator pytest"*, *"virtual COM port Windows 11"*, or *"SocketCAN vcan GitHub Actions"*).

VirtRig's value proposition is strongest when documentation uses the exact engineering vocabulary developers search for while remaining strictly transparent about what is built-in, what relies on external OS providers, and what is unsupported.

---

## 2. Verified Developer Search Terminology & Problem Evidence

| Search Intent / Developer Phrase | Verified Upstream Evidence | Primary Pain Point | VirtRig Fit & Capability Tier |
| :--- | :--- | :--- | :--- |
| **Hardware testing without physical devices / hardware integration testing in CI** | [`hbldh/bleak#207`](https://github.com/hbldh/bleak/issues/207), [`serialport/node-serialport#2327`](https://github.com/serialport/node-serialport/issues/2327), [`Shopify/toxiproxy#254`](https://github.com/Shopify/toxiproxy/issues/254) | Physical benches cannot scale in parallel CI, hang runners, and cannot reproduce rare disconnects/corruption on demand. | **Fully Implemented & Independently Verified** for TCP (`127.0.0.1`), POSIX PTY, and Linux SocketCAN (`vcan0`). |
| **Modbus simulator / PLC simulation** | [`pymodbus-dev/pymodbus#3105`](https://github.com/pymodbus-dev/pymodbus/issues/3105), [`pymodbus-dev/pymodbus/discussions/3024`](https://github.com/pymodbus-dev/pymodbus/discussions/3024), [`stephane/libmodbus#192`](https://github.com/stephane/libmodbus/issues/192), [SO #34463687](https://stackoverflow.com/questions/34463687/nmodbus-tcpclient-connection-closed-on-timeout-error-from-modbus-enabled-device) | Testing PLC polling, `FLOAT32` word-swap (`CDAB`/`ABCD`), register boundary limits, silent timeouts, and mid-frame disconnects without a physical PLC. | **Fully Implemented & Independently Verified** across 5 external clients (Python `pymodbus`, C `libmodbus`, Rust `tokio-modbus`, Go `simonvetter/modbus`, Node.js `modbus-serial`). |
| **Virtual serial port testing / serial device emulator** | [SO #2291772](https://stackoverflow.com/questions/2291772/virtual-serial-device-in-python), [SO #47765822](https://stackoverflow.com/questions/47765822/unit-testing-with-pyserial-asyncio), [`pyserial/pyserial#457`](https://github.com/pyserial/pyserial/issues/457), [`Fazecast/jSerialComm#484`](https://github.com/Fazecast/jSerialComm/issues/484), [`serialport/node-serialport#1580`](https://github.com/serialport/node-serialport/issues/1580) | Needing a real OS serial endpoint (`/dev/pts/N` or `/dev/ttysNNN`) in Linux/macOS CI without root privileges, brittle `socat` shell wrappers, or FD leaks. | **Fully Implemented & Independently Verified (Level 1)** via `PosixPtyTransport` across 7 languages (Python, C11, Rust, Go, Node.js, C#, Java). Automatic `list_ports` discovery (Level 2/3) requires OS-level providers via `transport.type: serial`. |
| **Virtual COM port (Windows 11)** | [`pyserial/pyserial#895`](https://github.com/pyserial/pyserial/issues/895), [`pymodbus-dev/pymodbus#3109`](https://github.com/pymodbus-dev/pymodbus/issues/3109), [`RahulP5/SerialLoom`](https://github.com/RahulP5/SerialLoom), [`vadimgrn/usbip-win2`](https://github.com/vadimgrn/usbip-win2) | Legacy `com0com` fails with Error Code 52 under Windows 11 Secure Boot + HVCI; developers seek signed user-mode/WHLK alternatives or TCP fallbacks. | **External Provider Integration (`transport.type: serial` / `tcp`)** — VirtRig does not bundle kernel drivers (`com0com` marked `UNSUPPORTED`); Windows 11 signed provider bench testing is tracked as an external community verification task. |
| **Linux USB CDC ACM / `dummy_hcd` virtual serial** | [`serialport/serialport-rs#243`](https://github.com/serialport/serialport-rs/issues/243), [`pyserial/pyserial#893`](https://github.com/pyserial/pyserial/pull/893) | Testing USB-serial device discovery (`/dev/ttyACM0`, `/dev/serial/by-id/*`), `udev` hotplug, and VID/PID matching without physical USB adapters. | **External Provider Integration (Partially Verified)** — Upstream source audited (`docs/research/TRANSPARENT_PORT_DISCOVERY.md`); requires local Linux host with `dummy_hcd.ko` (omitted from Azure cloud CI kernels). |
| **Virtual CAN bus / SocketCAN `vcan`** | [`hardbyte/python-can#474`](https://github.com/hardbyte/python-can/issues/474), [`hardbyte/python-can#1538`](https://github.com/hardbyte/python-can/issues/1538), [`canopen-python/canopen#670`](https://github.com/canopen-python/canopen/issues/670), [`linux-can/can-utils#511`](https://github.com/linux-can/can-utils/issues/511) | Testing automotive, robotics, and industrial CAN applications against real `AF_CAN` sockets in Linux CI without physical USB-CAN dongles. | **Fully Implemented & Independently Verified (Classical CAN on Linux `vcan0`)** via stdlib `SocketCanTransport`, verified against `can-utils` and `python-can 4.6.1`. CAN FD 64-byte live round-trip and `vxcan` tests are open contributor opportunities. |
| **Hardware traffic recording and replay** | [`docs/research/VERIFIED_SOLUTIONS.md`](VERIFIED_SOLUTIONS.md), [`docs/TRAFFIC_RECORDING_AND_REPLAY.md`](../TRAFFIC_RECORDING_AND_REPLAY.md) | Capturing authorized device traffic (`tshark`, `socat`, `candump`), redacting sensitive fields, and replaying deterministic sessions in CI. | **Fully Implemented** for simulated-device JSONL recording, regex/hex redaction, `tshark -T json` TCP import, and bounded `ReplayProtocolAdapter`. `socat -v -x` (Issue `#6`) and `candump -l` importers are open contributor tasks. |
| **Virtual weighing scale / barcode scanner / label printer / RFID** | [`python-escpos/python-escpos#507`](https://github.com/python-escpos/python-escpos/issues/507), [`python-escpos/python-escpos#637`](https://github.com/python-escpos/python-escpos/issues/637), [`sllurp/sllurp#115`](https://github.com/sllurp/sllurp/issues/115), [`istopwg/ippsample`](https://github.com/istopwg/ippsample) | Warehouse, retail, and manufacturing software depends on multi-peripheral chains (scales, serial barcode scanners, ZPL/ESC-POS printers, RFID readers). | **Implemented for MT-SICS scales & Generic TCP/PTY profiles**; declarative serial barcode scanner and ZPL host-status profiles are beginner contributor tasks; full visual printer rendering (`escpresso`, `ippsample`) and LLRP (`pyllrp`) are documented external solutions. |
| **BLE / Bluetooth virtualization without hardware** | [`hbldh/bleak#207`](https://github.com/hbldh/bleak/issues/207), [`google/bumble#476`](https://github.com/google/bumble/issues/476) | Testing `bleak` and BLE peripheral clients in CI without physical Bluetooth dongles or privileged BlueZ setups. | **Research-Only / External Provider Candidate** — Apache-2.0 `google/bumble` + RootCanal/VHCI is cataloged as the top future optional extra (`virtrig[bluetooth]`), with an advanced contributor draft prepared. |

---

## 3. Honest Capability Classification Matrix

To prevent misleading marketing or inflated expectations, all public VirtRig documentation (`README.md`, `pyproject.toml`, tutorials, and issue drafts) must consistently separate five capability tiers:

1. **Fully Implemented:** Built into `virtrig` with automated unit and real-endpoint tests (`tcp`, `pty`, `serial`, `socketcan` transports; `generic_tcp`, `modbus_tcp`, `modbus_rtu`, `mt_sics`, `replay` adapters; deterministic fault injection; JSONL recording/redaction; `tshark` importer; `pytest11` plugin; `virtrig hardware` schema 2.0 catalog & doctor).
2. **Independently Verified:** Tested against unmodified external third-party clients with zero VirtRig imports over real OS endpoints (5-language Modbus TCP/RTU suite, 7-language POSIX PTY serial suite, Linux `vcan0` `can-utils` + `python-can 4.6.1` suite).
3. **External Provider Integrations:** Supported by attaching VirtRig's `transport.type: serial`, `socketcan`, or `tcp` to user-installed OS/third-party providers (`vcan`, `vxcan`, `tty0tty`, Linux `dummy_hcd` CDC ACM, Windows signed VSP / `SerialLoom`, `ser2net`, `ippsample`, `toxiproxy`, `containerlab`). VirtRig never bundles or silently installs kernel drivers.
4. **Research-Only:** Audited upstream technologies documented in `docs/hardware/` and `src/virtrig/hardware/catalog.json` (`google/bumble`, `RootCanal`, Linux `uhid`, `usbip`, `gpio-sim`, `i2c-stub`, `open62541`, `pyllrp`) without built-in VirtRig adapters yet.
5. **Explicitly Unsupported:** Unsigned Windows kernel drivers (`com0com` under Secure Boot/HVCI), macOS arbitrary synthetic USB via DriverKit (`macos-driverkit-usb`), archived `ViGEmBus`, electrical RS-232/RS-485 bus physics (`t3.5` timing, baud-rate framing errors, RTS/CTS voltage levels), physical-wire MITM proxying, and GUI dashboards.

---

## 4. Discoverability Audit & Concrete Recommendations

### Current Metadata Strengths
- PyPI package `virtrig==0.5.0` is live (`pip install virtrig` without `--pre`).
- GitHub repository already has 12 relevant topics (`hardware-simulation`, `hardware-testing`, `integration-testing`, `virtual-devices`, `modbus`, `fault-injection`, `python`, `asyncio`, `industrial-automation`, `developer-tools`, `simulator`, `testing-framework`).

### Observed Discoverability Gaps (Fixed in Milestone 11 or Queued for Maintainer Approval)
1. **`README.md` Transport & Capability Drift:** `README.md` still described only `tcp` and `pty` transports and listed "SocketCAN / CAN" nowhere in the main overview, even though `SocketCanTransport` (`transport.type: socketcan`) and `SerialPortTransport` (`transport.type: serial`) are implemented and verified in `main`.
2. **Missing End-to-End Task Tutorials:** Developers searching *"test Modbus without physical PLC"*, *"virtual serial scale test"*, or *"SocketCAN vcan pytest CI"* lacked dedicated step-by-step tutorials with executable minimal examples.
3. **Package Keywords (`pyproject.toml`):** Adding accurate terms (`virtual-serial-port`, `socketcan`, `plc-simulator`, `modbus-simulator`, `can-bus`, `serial-port`) improves PyPI search relevance on the next scheduled release without keyword stuffing.
4. **GitHub Topics (Requires Maintainer Approval):** GitHub allows up to 20 topics (VirtRig currently uses 12). Adding up to 6 accurate topics (`serial-port`, `socketcan`, `virtual-serial-port`, `plc`, `pytest`, `can-bus`) aligns with how developers browse `github.com/topics/*`.
