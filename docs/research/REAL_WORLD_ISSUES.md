# Real-World Hardware & Industrial Protocol Issues (Phase 2 Research)

> **Evidence policy:** Every issue below was verified directly against the live GitHub REST API on **2026-12-07**. No issues, URLs, states, or maintainer conclusions are extrapolated or fabricated. Historical closed issues are explicitly marked with their resolution status rather than assumed to affect current releases.

---

## Summary Across 7 Ecosystems (23 Distinct Verified Issues)

| Ecosystem / Repository | Verified Issues | Dominant Failure Themes |
| :--- | :---: | :--- |
| `pymodbus-dev/pymodbus` | 5 | Incomplete/fragmented frames, non-standard vendor lengths, concurrent async timeouts, bit/word ordering, RTU buffer/reconnect |
| `pyserial/pyserial` | 4 | RFC 2217 + `ser2net` negotiation, PTY/socat `termios` ioctl errors, Windows virtual COM discovery, hardcoded `socket://` timeout |
| `Shopify/toxiproxy` | 3 | Asymmetric server->client disconnect, peer-reset reconnect semantics, proxy control hangs under testcontainers |
| `martinpitt/umockdev` | 2 | Linux-only `LD_PRELOAD`/sysfs/libusb coupling, unprivileged container ownership & non-execution of udev rules |
| `aldas/modbus-tcp-client` (PHP) & `stephane/libmodbus` | 3 | Truncated packet byte-count mismatch, RTU-over-TCP timeouts & float register decoding, cross-platform RTU-over-TCP demand |
| `home-assistant/core` (Modbus & Serial) | 3 | Desynchronized Modbus responses mixing sensor values (`2025.2.x`), RTU-over-TCP availability drops, serial integration hangs (`2026.5.x`) |
| `BiancoRoyal/node-red-contrib-modbus` & `node-red/node-red-nodes` | 3 | Failure to recover after temporary TCP slave outage, mismatched Modbus response lengths (`2025`), long-running serial port silent stalls |

---

## Detailed Issue Catalogue (23 Verified Developer Problems)

### 1. `pymodbus-dev/pymodbus#2193` — Intermittent Incomplete Modbus Messages When Polling a Slave Device
- **Source:** https://github.com/pymodbus-dev/pymodbus/issues/2193
- **Status:** `closed` (`completed`, 2024-05-12 to 2024-07-18)
- **Affected versions / environment:** PyModbus 3.x polling a physical slave at ~1 Hz on Linux.
- **Reproduction conditions:** High-rate polling where the slave or link occasionally returns partial/truncated Modbus frames or delays across read windows.
- **Maintainer conclusion & workaround:** Closed after user environment upgrades/diagnostics (`janiversen`); PyModbus expects complete standard frames within timeout windows and recommends tuning `timeout`/`retries` and verifying framing.
- **VirtRig relevance:** **Can reproduce communication failure** via `partial_response` (`partial_truncate_to` / chunked `partial_delay_ms`) and `malformed_payload` (`truncate`). Cannot reproduce specific user OS/Python build quirks.

### 2. `pymodbus-dev/pymodbus#2371` — Non-Standard Vendor Response Length (`No Response / Unable to decode`)
- **Source:** https://github.com/pymodbus-dev/pymodbus/issues/2371
- **Status:** `closed` (`completed`, 2024-10-11)
- **Affected versions / environment:** PyModbus 3.x against a non-compliant Modbus RTU device returning a 2-byte length field (`01 03 00 02 23 2C FC E7`) instead of the standard 1-byte byte-count field (`01 03 02 23 2C ...`).
- **Reproduction conditions:** Request `01 03 FA 0C 00 01 74 D1` receives an 8-byte non-standard RTU reply instead of a 7-byte standard reply.
- **Maintainer conclusion:** `janiversen` explicitly confirmed: *"Pymodbus supports the Modbus standard, and not vendor-specific deviations."* Users must write a custom framer or pre-process frames for non-compliant hardware.
- **VirtRig relevance:** **Can reproduce failure** via `malformed_payload` (`malformed_mode: replace`, `malformed_payload_hex: "01030002232cfce7"`) or `ReplayProtocolAdapter` to test how client applications fail gracefully against non-compliant devices.

### 3. `pymodbus-dev/pymodbus#1784` — Multiple Concurrent Async Calls Resulting in Timeout
- **Source:** https://github.com/pymodbus-dev/pymodbus/issues/1784
- **Status:** `closed` (`completed`, 2023-09-20 to 2023-10-02)
- **Affected versions / environment:** PyModbus 3.x async/sync clients issuing rapid overlapping reads against devices with slow response latency or single-request serial gateways.
- **Reproduction conditions:** Issuing concurrent `read_holding_registers` calls faster than a slow device responds, exhausting client timeouts/retries.
- **Maintainer conclusion:** `janiversen` noted Modbus serial/many PLCs are strictly half-duplex / single-transaction; concurrent requests require client-side serialization or separate connections/devices.
- **VirtRig relevance:** **Already addresses & reproduces** via `delay` + `timeout` faults and multi-client concurrent TCP testing (`tests/test_stability_and_stress.py`).

### 4. `pymodbus-dev/pymodbus#2706` — Discrete Input / Coil Bit Ordering Confusion
- **Source:** https://github.com/pymodbus-dev/pymodbus/issues/2706 (follow-up discussion `#2713`)
- **Status:** `closed` (`completed`, 2025-08-05)
- **Affected versions / environment:** PyModbus `3.9.2` -> `3.10`/`3.11` documentation and bit-order interpretation for `0x00 0x01` discrete input bytes.
- **Reproduction conditions:** Reading discrete inputs / coils spanning multiple bytes and validating LSB-first bit unpacking per MODBUS V1.1b3 §6.2.
- **Maintainer conclusion:** Clarified bit-order semantics across versions; bit/register ordering remains a recurring source of silent data corruption for integrators.
- **VirtRig relevance:** **Already addresses** via `ModbusTcpAdapter` / `ModbusRtuAdapter` reusing `pymodbus` PDU codecs + `TypedModbusRegister` (`ABCD`/`CDAB`/`BADC`/`DCBA`).

### 5. `pymodbus-dev/pymodbus#629` — Modbus RTU Serial Connection Fails After First Command
- **Source:** https://github.com/pymodbus-dev/pymodbus/issues/629
- **Status:** `closed` (`completed`, 2021-05-11 to 2021-05-13; fixed in `v2.5.2`)
- **Affected versions / environment:** Historical PyModbus `2.5.1` (fixed in `2.5.2`; does not affect `3.16.3`).
- **Reproduction conditions:** Sending sequential RTU commands over serial/PTY where the second command fails due to stale framing state or broken port re-open.
- **Maintainer conclusion:** Fixed in `v2.5.2` (`dhoomakethu`); underscores the need for automated multi-command & multi-session RTU regression tests.
- **VirtRig relevance:** **Can reproduce test pattern** via `modbus_rtu` over TCP or POSIX PTY with sequential multi-command / multi-client tests.

### 6. `pyserial/pyserial#412` — RFC 2217 Interoperability Problem with `ser2net`
- **Source:** https://github.com/pyserial/pyserial/issues/412
- **Status:** `closed` (`completed`, 2019-02-05 to 2019-02-08; follow-up comment 2019-08-04 regarding `pyserial-asyncio`)
- **Affected versions / environment:** `pyserial` `rfc2217://` client talking to `ser2net v3.5` (and `pyserial-asyncio`).
- **Reproduction conditions:** Opening a remote `rfc2217://` port with `ser2net` when Telnet option negotiation or unsupported `write_timeout` (`NotImplementedError`) triggers handshake failures.
- **Maintainer conclusion & workaround:** Resolved via configuration flags (`ign_set_control` / proper `ser2net` `remctl` config), while `pyserial-asyncio` RFC 2217 limitations remained unresolved.
- **VirtRig relevance:** Directly informed Phase 5 RFC 2217 feasibility: do **not** embed a brittle custom RFC 2217 server or depend on stale `pyserial`; document `ser2net` + VirtRig PTY composition with honest limitations.

### 7. `pyserial/pyserial#59` — `pyserial` with `socat` Virtual Serial Port Raises `IOError` on `open()`
- **Source:** https://github.com/pyserial/pyserial/issues/59
- **Status:** `closed` (`completed`, 2016-01-05 to 2016-05-28; fixed in `pyserial 3.1`)
- **Affected versions / environment:** Historical `pyserial 3.0` on Linux with `socat` PTYs (`TIOCMBIS`/`TIOCMGET` modem control ioctl unsupported on PTYs).
- **Reproduction conditions:** Opening a POSIX PTY via a serial client that issues hardware modem-line `ioctl` calls (RTS/DTR) unsupported by kernel PTYs.
- **Maintainer conclusion:** `pyserial 3.1` began ignoring control-line errors during `open()` (not in later explicit calls).
- **VirtRig relevance:** **Explains a core PTY boundary** — VirtRig's `PosixPtyTransport` uses real kernel PTYs and explicitly documents that hardware modem lines (RTS/CTS/DTR) are NOT emulated.

### 8. `pyserial/pyserial#597` — `pyserial` Cannot Discover Windows Virtual Serial Ports
- **Source:** https://github.com/pyserial/pyserial/issues/597
- **Status:** `open` (2021-07-26, active comments through 2026-09-01)
- **Affected versions / environment:** Windows 10/11 with virtual serial port drivers (VSPD / `com0com`) and `serial.tools.list_ports`.
- **Reproduction conditions:** Virtual COM ports visible in Windows Device Manager are missed by `list_ports_windows` registry/SetupAPI queries.
- **Maintainer conclusion & workaround:** Still `open`; community PR `pyserial#725` remains unmerged on stale PyPI `pyserial 3.5`.
- **VirtRig relevance:** Reinforces VirtRig's Milestone 4/5 decision: **never** claim Windows virtual COM support; use cross-platform `modbus_rtu` over `tcp` or Linux/WSL containers on Windows.

### 9. `pyserial/pyserial#887` — `socket://` Handler Hardcodes 5-Second Connect Timeout
- **Source:** https://github.com/pyserial/pyserial/issues/887
- **Status:** `open` (2026-11-03)
- **Affected versions / environment:** `pyserial` `socket://` URL handler (all platforms).
- **Reproduction conditions:** Connecting `serial_for_url("socket://host:port", timeout=0.5)` to an unreachable/refused endpoint ignores user `timeout` and uses hardcoded `POLL_TIMEOUT = 5`.
- **Maintainer conclusion:** Open issue (no PyPI release of `pyserial` since 2020).
- **VirtRig relevance:** **Can reproduce failure** via VirtRig's OS-level `connection_refused` or `timeout` faults on local TCP endpoints to test client connect-timeout handling.

### 10. `Shopify/toxiproxy#479` — Asymmetric Server-to-Client (`downstream`) Connection Loss
- **Source:** https://github.com/Shopify/toxiproxy/issues/479
- **Status:** `closed` (`completed`, 2023-02-15 to 2023-02-27)
- **Affected versions / environment:** Toxiproxy TCP proxy users attempting to simulate dropped responses without dropping client requests.
- **Reproduction conditions:** Testing how a client handles silent downstream drops vs. full proxy disable.
- **Maintainer conclusion:** Clarified proxy vs. toxic configuration; Toxiproxy operates purely at Layer 4 TCP bytes without protocol/request awareness.
- **VirtRig relevance:** **Already addresses cleanly** — VirtRig separates `drop_response`, `timeout`, `disconnect` (`before_response` vs `after_response`), `unavailable`, and `connection_refused` per request/payload.

### 11. `Shopify/toxiproxy#465` — Client Fails to Reconnect After Peer-Reset (`reset_peer`)
- **Source:** https://github.com/Shopify/toxiproxy/issues/465
- **Status:** `closed` (`completed`, 2022-11-16 to 2022-11-22)
- **Affected versions / environment:** Toxiproxy users mixing `proxy.disable()` (which closes listener) with `reset_peer` toxic (which sends TCP RST).
- **Reproduction conditions:** Triggering TCP RST (`abrupt` disconnect) vs. listener closure (`ConnectionRefusedError`) and verifying client reconnect logic.
- **Maintainer conclusion:** User resolved after distinguishing `reset_peer` from `proxy.disable()`.
- **VirtRig relevance:** **Already addresses cleanly** — VirtRig explicitly models both abrupt `disconnect` (`transport.abort()` -> RST/EOF) and OS-level `connection_refused` (same-port rebind on recovery).

### 12. `Shopify/toxiproxy#254` — Proxy Control API Hangs Inside Containerized Test Runs
- **Source:** https://github.com/Shopify/toxiproxy/issues/254
- **Status:** `closed` (`completed`, 2019-06-19 to 2022-09-11)
- **Affected versions / environment:** Toxiproxy running inside Docker/Testcontainers across long test suites.
- **Reproduction conditions:** Running an external proxy sidecar container and orchestrating toxics over HTTP during CI.
- **Maintainer conclusion:** Closed after container/network diagnostics; demonstrates operational friction of managing external proxy sidecars for unit/integration tests.
- **VirtRig relevance:** **Already addresses architecturally** — VirtRig runs in-process on `asyncio` (or via `pytest11` plugin / `SyncSimulationHarness`) with `<30 ms` startup for 100 devices and zero container sidecar required.

### 13. `martinpitt/umockdev#115` — Test Suite Breaks Across `libusb` Versions
- **Source:** https://github.com/martinpitt/umockdev/issues/115
- **Status:** `closed` (`completed`, 2020-12-22 to 2020-12-24)
- **Affected versions / environment:** Linux (`NixOS` / `libusb 1.0.24`), `umockdev` `LD_PRELOAD` testbed.
- **Reproduction conditions:** Running `umockdev` USB emulation after a system `libusb` upgrade breaks `LD_PRELOAD` syscall interception assumptions.
- **Maintainer conclusion:** Fixed upstream, illustrating the inherent OS/library fragility of `LD_PRELOAD`-based hardware mocking.
- **VirtRig relevance:** **Validates VirtRig's OS-endpoint design** — binding standard TCP sockets and POSIX PTYs avoids `LD_PRELOAD` fragility and works across Linux, macOS, and Windows (TCP).

### 14. `martinpitt/umockdev#221` — Unprivileged User Ownership & No `udev` Rules Execution
- **Source:** https://github.com/martinpitt/umockdev/issues/221
- **Status:** `open` (2023-12-01, maintainer reply 2024-03-09)
- **Affected versions / environment:** Linux CI/containers running non-root tests with `umockdev`.
- **Reproduction conditions:** Expecting `umockdev` to run `udev` rules or grant custom non-root ownership to mocked `/dev` nodes.
- **Maintainer conclusion:** `martinpitt` confirmed: *"umockdev doesn't run udev rules at all, so I'm afraid no."*
- **VirtRig relevance:** **Already addresses for serial/TCP** — VirtRig runs 100% unprivileged (verified in non-root Docker CI) and creates user-owned PTY symlinks without root or `udev`.

### 15. `aldas/modbus-tcp-client#61` — Packet Byte-Count Mismatch (`expected 4, actual 3`)
- **Source:** https://github.com/aldas/modbus-tcp-client/issues/61
- **Status:** `closed` (`completed`, 2020-08-06 to 2020-10-04; confirmed working in `v2.1.1`)
- **Affected versions / environment:** PHP `aldas/modbus-tcp-client` reading an SMA solar inverter over Modbus TCP.
- **Reproduction conditions:** Server returns a truncated/malformed Modbus TCP PDU whose declared byte count (`4`) exceeds actual payload bytes (`3`).
- **Maintainer conclusion:** Fixed in `v2.1.1`; demonstrates real-world truncated PDU bugs on industrial inverters.
- **VirtRig relevance:** **Can reproduce failure** via `malformed_payload` (`malformed_mode: truncate` or `replace`) over `modbus_tcp`, verifiable by any language client (PHP, Python, Go, C#).

### 16. `aldas/modbus-tcp-client#71` — Modbus RTU-over-TCP Timeout & Float32 Register Decoding
- **Source:** https://github.com/aldas/modbus-tcp-client/issues/71
- **Status:** `closed` (`completed`, 2020-12-08 to 2020-12-24)
- **Affected versions / environment:** PHP Modbus client talking RTU-over-TCP to a simulator (`diagslave`) and real meter storing IEEE-754 `FLOAT32` across 2 registers.
- **Reproduction conditions:** Mixing Modbus TCP vs. RTU-over-TCP framing causes read timeouts; once framing matches, multi-register `FLOAT32` word order must be decoded accurately.
- **Maintainer conclusion:** Resolved by matching RTU-over-TCP framing and decoding 2-register `FLOAT32` values.
- **VirtRig relevance:** **Already addresses directly** — VirtRig provides `modbus_rtu` over `tcp` AND `TypedModbusRegister` (`float32`, `ABCD`/`CDAB`/`BADC`/`DCBA`).

### 17. `stephane/libmodbus#192` — Long-Standing Demand for Modbus RTU-over-TCP Support
- **Source:** https://github.com/stephane/libmodbus/issues/192
- **Status:** `open` (2014-01-21, still active through 2024-04-01)
- **Affected versions / environment:** C `libmodbus` across all platforms talking to serial-to-Ethernet gateways (WAGO, USR-TCP232, Moxa).
- **Reproduction conditions:** Industrial gateways encapsulate raw Modbus RTU (with CRC-16, no MBAP header) over plain TCP sockets.
- **Maintainer conclusion:** Remains `open` in `libmodbus` after 10+ years despite repeated user requests.
- **VirtRig relevance:** **Already addresses** — VirtRig's `modbus_rtu` over `tcp` supports RTU-over-TCP out of the box on Linux, macOS, and Windows.

### 18. `home-assistant/core#138077` — Modbus Value Spikes: Values Mixed from Wrong Sensor (`2025.2.x`)
- **Source:** https://github.com/home-assistant/core/issues/138077
- **Status:** `closed` (`completed`, 2025-02-09 to 2025-09-03, 85 comments)
- **Affected versions / environment:** Home Assistant `2025.2.x` Modbus integration (with updated `pymodbus`) polling multiple sensors/registers.
- **Reproduction conditions:** After a timeout, delayed response, or stale frame in the socket/serial receive buffer, the client associates a late response from Request N with Request N+1, causing huge erroneous sensor spikes.
- **Maintainer conclusion:** Extensive investigation across HA and PyModbus (`janiversen`); highlights why testing **late/delayed responses, timeouts, and Transaction ID mismatches** is critical for industrial clients.
- **VirtRig relevance:** **Can reproduce communication failure** — VirtRig can inject `delay` -> `timeout` -> recovery and mismatched MBAP Transaction IDs (`malformed_payload` `replace`) so clients can test stale-response rejection!

### 19. `home-assistant/core#99784` — Modbus `rtuovertcp` Registers Become Unavailable After ~5 Minutes
- **Source:** https://github.com/home-assistant/core/issues/99784
- **Status:** `closed` (`completed`, 2023-09-07 to 2023-09-09, 86 comments)
- **Affected versions / environment:** Home Assistant `2023.9.0` connecting to multiple Modbus `rtuovertcp` servers.
- **Reproduction conditions:** Multi-device `rtuovertcp` polling encountering configuration/register-count validation errors or transient connection drops that left entities permanently unavailable.
- **Maintainer conclusion:** Resolved in subsequent HA patch + config migration (`count` handling); proves high real-world prevalence of multi-device `rtuovertcp` setups.
- **VirtRig relevance:** **Can reproduce failure pattern** via multi-device `modbus_rtu` over `tcp` + `disconnect` / `connection_refused` + recovery scenarios.

### 20. `home-assistant/core#170257` — Serial Integration Stops Working / Hangs on Unplug (`2026.5.x`)
- **Source:** https://github.com/home-assistant/core/issues/170257
- **Status:** `closed` (`not_planned` via stale bot, 2026-05-10 to 2026-09-14)
- **Affected versions / environment:** Home Assistant `2026.5.x` serial integration with USB-to-serial adapters (Arduino / power meters).
- **Reproduction conditions:** Serial device stops sending data or USB-serial device disconnects abruptly, causing client read loop to spin/hang with high CPU.
- **Maintainer conclusion:** Linked to HA `2026.5` serial port changes; underscores the need to test serial EOF, sudden device disappearance, and silent stalls.
- **VirtRig relevance:** **Partially reproduces** on Linux/macOS via `PosixPtyTransport` (`set_available(False)`, `stop()`, `drop_response`/`timeout`), while physical USB hotplug kernel events remain out of scope.

### 21. `BiancoRoyal/node-red-contrib-modbus#6` — Modbus Reader Fails to Recover from Temporary TCP Slave Loss
- **Source:** https://github.com/BiancoRoyal/node-red-contrib-modbus/issues/6
- **Status:** `closed` (`completed`, 2017-02-01 to 2017-04-08; fixed in `v1.0.9`)
- **Affected versions / environment:** Historical `node-red-contrib-modbus < 1.0.9` polling a Modbus TCP slave at 1 s intervals.
- **Reproduction conditions:** Slave temporarily drops off the network (`ConnectionRefusedError` / TCP reset) and comes back online; client FSM gets stuck in `"FSM not ready to read"` instead of reconnecting.
- **Maintainer conclusion:** Fixed in `v1.0.9` via explicit reconnect FSM handling.
- **VirtRig relevance:** **Can reproduce failure directly** via `connection_refused` + `wait` + `clear_connection_refused` (same-port recovery) in YAML scenarios.

### 22. `BiancoRoyal/node-red-contrib-modbus#541` — `Error: Data length error, expected 7 got 9` (`2025`)
- **Source:** https://github.com/BiancoRoyal/node-red-contrib-modbus/issues/541
- **Status:** `closed` (`completed`, 2025-09-02 to 2025-09-17)
- **Affected versions / environment:** `node-red-contrib-modbus` reading a Schneid MR-12 district heating controller over Modbus TCP.
- **Reproduction conditions:** Device returns a Modbus TCP frame whose byte length (`9`) disagrees with expected response length (`7`) for a specific register (`730`), crashing or flooding logs in the client.
- **Maintainer conclusion:** Fixed warning/error handling (`grewek`, 2025-09-16).
- **VirtRig relevance:** **Can reproduce failure directly** via `malformed_payload` (`replace` with mismatched MBAP/PDU length on specific register request `match_hex`).

### 23. `node-red/node-red-nodes#537` — Serialport Node Hangs Silently After Extended Operation
- **Source:** https://github.com/node-red/node-red-nodes/issues/537
- **Status:** `open` (2019-04-28, still receiving user confirmations through 2025-09-28 on Node-RED 4.x)
- **Affected versions / environment:** `node-red-node-serialport` across Linux/Raspberry Pi/macOS with periodic serial sensors.
- **Reproduction conditions:** After extended continuous operation or brief serial silence/stalls, the serial node stops delivering incoming frames or sending outgoing frames without raising an error.
- **Maintainer conclusion:** Remains `open` due to difficulty reproducing intermittent long-running serial stalls without hardware.
- **VirtRig relevance:** **Can reproduce stall failure** on Linux/macOS via `PosixPtyTransport` + `drop_response` / `timeout` / `set_available(False)` -> recovery scenarios.
