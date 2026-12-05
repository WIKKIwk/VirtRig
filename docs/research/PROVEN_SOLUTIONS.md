# Proven Solutions & Solution Archaeology

> Every solution below was investigated across its repository history, release status, license, maintenance health, and real limitations before deciding whether to reuse, integrate, adapt, or reject it.

---

## 1. PyModbus Built-In Register Conversion (`convert_to_registers` / `convert_from_registers`)

- **Problem:** Multi-register Modbus data types (`INT16`, `UINT16`, `INT32`, `UINT32`, `INT64`, `UINT64`, `FLOAT32`, `FLOAT64`, `STRING`) and vendor byte/word order mismatches (`ABCD`, `CDAB`, `BADC`, `DCBA`).
- **Original issues:** `pymodbus-dev/pymodbus` `#2214`, `#2675`; `home-assistant/core` `#44553`; `BiancoRoyal/node-red-contrib-modbus` buffer/endianness threads.
- **Maintainer conclusion & merged fix:** PyModbus deprecated `BinaryPayloadBuilder`/`BinaryPayloadDecoder` and standardized `ModbusClientMixin.convert_to_registers` and `convert_from_registers` with `DATATYPE` enum and `word_order="big" | "little"` (shipped and verified in `pymodbus==3.16.3`, released `2026-12-04`).
- **License & Compatibility:** `BSD-3-Clause` (already a VirtRig runtime dependency; Apache-2.0 compatible; 0 OSV vulnerabilities).
- **Remaining limitation:** PyModbus's helper handles standard big-endian byte order within each 16-bit register (`ABCD` and `CDAB`), while rare byte-swapped (`BADC`, `DCBA`) devices require swapping the two bytes inside each 16-bit word before/after conversion.
- **Evidence classification:** **VERIFIED**.
- **VirtRig Decision (Priority A — Reuse):** Reuse `ModbusClientMixin.convert_to_registers` / `convert_from_registers` directly in `ModbusTcpAdapter` for declarative `typed_registers`, with an optional 2-line per-word byte swap for `byte_order="little"` (`BADC`/`DCBA`).

---

## 2. PyModbus `FramerRTU` + CRC-16 Codec

- **Problem:** Modbus RTU framing, CRC-16 computation/validation, and RTU-over-TCP (common on Moxa/Ethernet-to-RS485 gateways) as well as virtual serial RTU testing.
- **Original issues:** `pymodbus-dev/pymodbus` `#2193`, `#2597` (RTU silent-gap framing sensitivity and multipoint RS-485 limits).
- **Maintainer conclusion & release:** `pymodbus.framer.FramerRTU` provides spec-compliant CRC-16 (`compute_CRC`, `check_CRC`), `handleFrame`, and `buildFrame` in `pymodbus==3.16.3`.
- **License & Compatibility:** `BSD-3-Clause` (already installed; zero extra dependencies).
- **Remaining limitation:** `FramerRTU` cannot emulate physical RS-485 electrical bus turnaround, half-duplex collisions, or hardware UART 3.5-character silence timers over TCP/PTY.
- **Evidence classification:** **VERIFIED** (for point-to-point RTU-over-TCP and single-master POSIX PTY); **NOT APPLICABLE / UNSOLVED** for electrical RS-485 bus physics.
- **VirtRig Decision (Priority A — Reuse):** Reuse `pymodbus.framer.FramerRTU` cleanly for **Modbus RTU-over-TCP** (cross-platform Linux/macOS/Windows) and **Modbus RTU over POSIX PTY** (Linux/macOS), explicitly documenting non-emulation of electrical RS-485 timing.

---

## 3. Python Standard Library POSIX `pty` + `termios` (`tty.setraw`)

- **Problem:** Local virtual serial port testing on Linux and macOS without external daemons (`socat`) or stale third-party async serial wrappers.
- **Archaeology:**
  - `socat -d -d pty,raw,echo=0 pty,raw,echo=0` is the industry-standard Unix workaround, proving kernel PTYs in raw mode reliably connect `pyserial` / `ModbusSerialClient` clients to simulators.
  - `tiagocoutinho/sinstruments` (GPL-3.0) uses POSIX PTYs with optional symlinks for deterministic test paths.
  - `pyserial-asyncio` (`0.6`, 2021) is abandoned upstream; `pyserial` (`3.5`, 2020) is low-activity.
  - Python's standard library (`pty.openpty()`, `tty.setraw()`, `os.ttyname()`, `loop.add_reader()`) creates kernel PTY master/slave pairs directly with **zero external dependencies** and works cleanly on Python 3.11–3.13 on Linux and macOS.
- **Remaining limitations:**
  - **POSIX only (Linux & macOS):** Not available on Windows (`pty` module does not exist on Windows; Windows requires signed kernel drivers for virtual COM ports).
  - Does not emulate physical baud-rate bit pacing, parity bit errors, stop bits, or RS-485 RTS/CTS electrical signaling.
- **Evidence classification:** **VERIFIED** on Linux and macOS (POSIX); **UNSOLVED** natively on Windows without kernel drivers.
- **VirtRig Decision (Priority B — Minimal Stdlib Integration):** Integrate a focused `PosixPtyTransport` (`transport.type: "pty"`) backed purely by Python's stdlib `pty`/`tty`/`asyncio`, raising a clear `RuntimeError`/`NotImplementedError` on Windows with documented alternatives (`modbus_rtu` over TCP or Linux/WSL containers).

---

## 4. `pytest-asyncio` Dual-Mode Fixture Registration (`Mode.STRICT` + `Mode.AUTO`)

- **Problem:** VirtRig `0.3.0rc1` async pytest fixtures failed for external users because `pytest-asyncio` defaults to `Mode.STRICT`.
- **Official solution:** Per `pytest-asyncio` official documentation (`https://pytest-asyncio.readthedocs.io/en/latest/concepts.html`), plugin authors must decorate async fixtures with `@pytest_asyncio.fixture` so they work under both `Mode.STRICT` and `Mode.AUTO`.
- **Evidence classification:** **VERIFIED**.
- **VirtRig Decision (Priority A — Reuse Standard Pattern):** Use `pytest_asyncio.fixture` dynamically when `pytest_asyncio` is installed while keeping sync `virtrig_sync` decorated with `@pytest.fixture` (preserving zero-error usage in plain `pytest` environments without `pytest-asyncio`).

---

## 5. Structured JSON Lines (NDJSON) Frame Capture, Redaction & Bounded Replay

- **Problem:** Developers need reproducible traffic capture for debugging CI failures and lightweight replay of synthetic/authorized binary or ASCII exchanges without adopting GPL-2.0 (`scapy`) or unmaintained 2022 packet libraries (`dpkt`, `python-pcapng`) or Linux-only `umockdev`.
- **Archaeology:**
  - JSON Lines (`https://jsonlines.org/`) is a universal, language-agnostic, streamable, human-inspectable standard format supported directly by Python's stdlib `json`.
  - `EventBus` in VirtRig already captures discrete framed `frame.received` and `frame.sent` events with monotonic timestamps, connection IDs, and hex payloads.
  - Known replay limits (dynamic Transaction IDs, CRCs, nonces, hidden device state) cannot be solved generically for unknown proprietary protocols without protocol-specific dissectors.
- **Evidence classification:** **VERIFIED** for structured trace recording, redaction, and deterministic framed request-response replay of stateless/authorized exchanges; **PARTIALLY VERIFIED / LIMITED** for stateful undocumented binary devices.
- **VirtRig Decision (Priority B — Minimal Stdlib Integration):** Build a compact `virtrig.recording` module using standard JSONL (`TrafficRecorder` subscribing to `EventBus` with configurable regex/hex redaction, CLI `--record <path.jsonl>`, and `ReplayProtocolAdapter` supporting exact/hex match + optional Modbus MBAP transaction-ID echo), explicitly documenting that raw replay is **not** complete emulation of stateful undocumented devices.
