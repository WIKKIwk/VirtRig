# Real Developer Pain Points — Evidence Audit (V2)

> **Methodology:** Every pain point below is backed by verifiable public GitHub issues, official documentation, release histories, or VirtRig's own independent PyPI `0.3.0rc1` acceptance test ([`docs/audits/PYPI_ACCEPTANCE_REPORT.md`](../audits/PYPI_ACCEPTANCE_REPORT.md)). Verified facts are separated from VirtRig design recommendations.

---

## 1. Multi-Register Byte Order & Word Order Mismatches (Modbus)

- **Verified Facts:**
  - Modbus registers are strictly 16-bit unsigned words; vendors encode 32-bit/64-bit types (`FLOAT32`, `INT32`, `UINT32`, `FLOAT64`) across multiple registers using four incompatible byte/word orders (`ABCD`, `CDAB`, `BADC`, `DCBA`).
  - **PyModbus Issues:** `#2214` (vendor DWORD register reversal across Keyence/Schneider/Siemens) and `#2675` (`word_order="big" | "little"` confusion in `convert_from_registers` / `convert_to_registers`). PyModbus deprecated `BinaryPayloadBuilder`/`BinaryPayloadDecoder` in favor of `ModbusClientMixin.convert_to_registers` / `convert_from_registers`.
  - **Home Assistant Core:** Issue `#44553` and ongoing `integration: modbus` reports document scrambled sensor values (e.g., 340 W read as millions) when hardware uses non-default byte/word swap combinations.
  - **Node-RED (`BiancoRoyal/node-red-contrib-modbus`):** Developers routinely resort to custom `DataView` JavaScript Function nodes to decode multi-register buffers; Issue `#537` also exposed register index offset bugs in its built-in simulator buffer.
  - **Independent confirmation:** `steitec/modbus-sim` (MIT) explicitly built native `ABCD`/`CDAB`/`BADC`/`DCBA` typed register support because static 16-bit integer grids fail to catch client decoding bugs.
- **Affected Scope:** All industrial Modbus TCP and RTU client applications.

---

## 2. Virtual Serial Ports & Modbus RTU Testing Friction

- **Verified Facts:**
  - **POSIX (Linux & macOS):** Developers commonly use `socat -d -d pty,raw,echo=0 pty,raw,echo=0` or Python `pty.openpty()` to test serial clients (`pyserial`, `ModbusSerialClient`) without physical USB-RS485 dongles.
  - **Documented failure modes:**
    1. Forgetting raw terminal mode (`tty.setraw()` / `echo=0`) corrupts binary protocols via OS line-discipline echo and `\n`->`\r\n` translation.
    2. **PyModbus `#2193` & `#2597`:** Standard Modbus RTU framing relies on a 3.5-character silent inter-frame interval; PTY pipes transfer bytes instantaneously in user space without physical UART baud pacing, causing frame coalescing or `Incomplete message received` errors under bursty polling. Multipoint RS-485 server arbitration cannot be modeled accurately over PTY.
    3. **PyModbus `#2181` & `#2307`:** Misconfiguring `rfc2217://` or `ser2net` URI strings vs. local serial paths causes transport initialization errors (`AttributeError`) or socket/baud mismatch resets.
  - **Windows Kernel Driver Signing Wall:** Classic open-source `com0com` lacks modern Microsoft WHQL signatures required by Windows 10 (1607+) and Windows 11, causing Windows to block virtual COM port creation unless insecure Test Signing Mode is enabled or paid commercial signed drivers (e.g., Eltima) are purchased.
  - **PySerial Async Maintenance Gap:** `pyserial` (`3.5`, last released `2020-11-23`) is in low-activity maintenance; `pyserial-asyncio` (`0.6`, last released `2021-09-30`) is effectively unmaintained upstream, prompting Home Assistant to maintain a fork (`pyserial-asyncio-fast==0.16`, `2025-03-27`, BSD-3-Clause).

---

## 3. Connection Drops, Socket Recycling, and Reconnection Loops

- **Verified Facts:**
  - **Home Assistant `integration: modbus`:** Persistent TCP sockets lock out single-client devices or hang polling loops after transient timeouts, requiring `timeout`, `delay`, `retries`, and `close_comm_on_error: true` tuning.
  - **Node-RED (`BiancoRoyal/node-red-contrib-modbus` `#236`, `#451`):** Clients historically stalled after PLC offline/online cycles until maintainers refactored connection recovery into an XState FSM in v5 LTS (`5.60.2` / `5.61.0`).
  - **PyModbus `#1654` & `#2326`:** Read timeouts and USB-RS485 unplug/reconnect events expose fragile client recovery state machines.
- **Status in VirtRig:** Already directly addressed in VirtRig `v0.3.0rc1` via deterministic `timeout`, `disconnect`, `unavailable`, and true OS-level `connection_refused` + same-port recovery.

---

## 4. Binary TCP Traffic Record & Replay Limitations

- **Verified Facts:**
  - HTTP record/replay tools (`VCR.py`, `WireMock`, `Hoverfly`) cannot capture or match arbitrary raw binary TCP streams.
  - `mitmproxy` supports raw `TCPFlow` capture, but records unframed socket chunks rather than discrete protocol messages, breaking under TCP segmentation/coalescing unless custom `mitmdump` framing scripts are written.
  - `umockdev` (`martinpitt/umockdev`, LGPL-2.1) records and replays Linux `tty`/USB/SPI `read`/`write` streams with fuzzing, but relies strictly on Linux `sysfs`, `udev`, and `LD_PRELOAD` — it cannot run natively on macOS or Windows.
  - **Fundamental protocol limits of naive replay:** Recorded binary frames break when protocols require dynamic **Transaction IDs** (e.g., Modbus TCP MBAP TID), recalculated **checksums/CRCs** (e.g., Modbus RTU CRC-16), **timestamps/nonces**, or **stateful responses** that depend on prior writes.

---

## 5. External-User Adoption Friction (Discovered in VirtRig PyPI `0.3.0rc1` Audit)

- **Verified Facts (from `docs/audits/PYPI_ACCEPTANCE_REPORT.md`):**
  1. **`pytest-asyncio` `Mode.STRICT` incompatibility:** Outside VirtRig's own `pyproject.toml`, `pytest-asyncio` defaults to `Mode.STRICT`. Async fixtures decorated with plain `@pytest.fixture` fail setup with `requested an async fixture ... with no plugin or hook that handled it` (confirmed in `pytest 9.2.0` + `pytest-asyncio 1.5.0`).
  2. **Missing out-of-repo Quick Start profiles:** Installing `virtrig==0.3.0rc1` via `pip` does not provide `examples/profiles/*.yaml`, causing README Quick Start commands to fail with `FileNotFoundError`.
  3. **Missing `virtrig --version`:** Standard CLI version inspection exits with code `2`.

---

## Primary Sources

- PyModbus Issues `#1654`, `#2181`, `#2193`, `#2214`, `#2307`, `#2326`, `#2597`, `#2675` — `https://github.com/pymodbus-dev/pymodbus`
- Home Assistant Core Modbus Issues (`#44553` & `integration: modbus`) — `https://github.com/home-assistant/core`
- Node-RED `node-red-contrib-modbus` Issues `#236`, `#451`, `#537` — `https://github.com/BiancoRoyal/node-red-contrib-modbus`
- `steitec/modbus-sim` (MIT) — `https://github.com/steitec/modbus-sim`
- `martinpitt/umockdev` (LGPL-2.1) — `https://github.com/martinpitt/umockdev`
- `pyserial` / `pyserial-asyncio` / `home-assistant-libs/pyserial-asyncio-fast` — `https://pypi.org/`
- `pytest-asyncio` Modes Documentation — `https://pytest-asyncio.readthedocs.io/en/latest/concepts.html`
- VirtRig Independent PyPI Acceptance Audit — [`docs/audits/PYPI_ACCEPTANCE_REPORT.md`](../audits/PYPI_ACCEPTANCE_REPORT.md)
