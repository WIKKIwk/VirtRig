# Verified Solutions, Engineering Hierarchy & Feasibility Evaluations (Phases 3, 5 & 6)

> **Engineering hierarchy applied:** (1) Reuse maintained libraries -> (2) Integrate verified implementations -> (3) Adapt license-compatible references -> (4) Upstream contributions -> (5) Custom code only when strictly justified.

---

## 1. Proven Solution Mapping for Phase 2 Real-World Problems

| Problem Category | Evidence (from `REAL_WORLD_ISSUES.md`) | Proven Solution / Reference | Decision in VirtRig |
| :--- | :--- | :--- | :--- |
| **Modbus TCP/RTU Framing, CRC-16 & Typed Endianness** | `pymodbus#2706`, `aldas#71`, `libmodbus#192`, `HA#99784` | `pymodbus==3.16.3` (`FramerSocket`, `FramerRTU`, `ModbusClientMixin.convert_*`, BSD-3-Clause) | **REUSED** — zero custom CRC-16 or binary packing; supports `ABCD`/`CDAB`/`BADC`/`DCBA`. |
| **Temporary Outage, TCP RST & Reconnect Testing** | `node-red-modbus#6`, `toxiproxy#465`, `toxiproxy#479`, `pyserial#887` | Real OS loopback sockets (`asyncio`) with distinct `disconnect` (RST), `unavailable` (post-accept abort), `connection_refused` (listener closed + same-port rebind) | **INTEGRATED** — verified across Linux, macOS, Windows CI. |
| **Partial, Truncated & Non-Standard Modbus Frames** | `pymodbus#2193`, `pymodbus#2371`, `aldas#61`, `node-red-modbus#541`, `HA#138077` | `partial_response` (chunked/truncated) + `malformed_payload` (`corrupt_bytes`/`truncate`/`replace` with `match_hex`) + `delay`/`timeout` | **INTEGRATED** — converted into reproducible regression scenarios (Phase 4). |
| **POSIX Virtual Serial / PTY Testing** | `pyserial#59`, `node-red-nodes#537`, `HA#170257`, `umockdev#221` | Python stdlib `pty.openpty()` + `tty.setraw()` + `asyncio` (zero external deps, non-root, no `LD_PRELOAD`) | **INTEGRATED (Linux/macOS)** — explicitly documents no RTS/CTS/DTR or baud-timing emulation. |
| **Windows Virtual COM Ports (`COMx`)** | `pyserial#597` (open since 2021), Windows WHQL driver signing | No reliable open-source unsigned kernel driver on Windows 10/11 | **HONESTLY UNSOLVED** — do not write a kernel driver; direct Windows users to `modbus_rtu` over `tcp` or Linux/WSL. |
| **RFC 2217 Serial-over-Network** | `pyserial#412`, RFC 2217 (IETF), `ser2net` | Mature external `ser2net` daemon (or PySerial's `rfc2217_server.py`) bridged to VirtRig's POSIX PTY on `127.0.0.1` | **EVALUATED — DEFER CORE IMPLEMENTATION** (see Section 2 below). |
| **Physical-Device Traffic Capture & Authorized Import** | `tshark`/`tcpdump`, `socat -v -x`, `mitmproxy` | Reuse `tshark -T json` for authorized external capture; import into VirtRig JSONL trace schema for bounded replay | **EVALUATED — ADOPT ZERO-DEP `tshark` JSON IMPORTER** (see Section 3 below). |

---

## 2. Phase 5 Feasibility Evaluation: RFC 2217 Serial-over-Network

### 2.1 Official Specification & Reference Implementations Reviewed
- **Specification:** IETF **RFC 2217** (*Telnet Com Port Control Option*, October 1997) — multiplexes Telnet IAC (`0xFF`) sub-negotiation commands (`SET-BAUDRATE`, `SET-DATASIZE`, `SET-PARITY`, `SET-STOPSIZE`, `SET-CONTROL`, `NOTIFY-LINESTATE`, `NOTIFY-MODEMSTATE`) in-band with raw serial data over TCP.
- **PySerial (`rfc2217.py` / `examples/rfc2217_server.py`):** Last PyPI release `pyserial==3.5` was **2020-11-23** (6+ years stale); documented interoperability issues (`pyserial#412` with `ser2net`, `NotImplementedError: write_timeout`, `pyserial-asyncio` gaps).
- **`ser2net` (Linux daemon, GPL-2.0):** Production-grade C implementation supporting RFC 2217 (`remctl`), widely deployed on Linux and OpenWRT; GPL-2.0 license makes embedding into Apache-2.0 Python code incompatible, though external CLI composition is completely compatible.

### 2.2 Security & Functional Limitations
1. **No encryption (cleartext):** RFC 2217 runs over plain Telnet/TCP with zero native TLS. Credentials, telemetry, and control commands are transmitted in plaintext.
2. **No built-in authentication:** Standard RFC 2217 endpoints accept unauthenticated TCP connections unless wrapped in `127.0.0.1` binding + SSH local port forwarding or VPN.
3. **Not a native Windows virtual COM port:** RFC 2217 requires clients that explicitly understand `rfc2217://` URLs (like PySerial) or a separate client-side virtual-COM-to-RFC2217 kernel driver; it does **not** magically create `COM3` on Windows.
4. **No electrical physics:** A simulated RFC 2217 endpoint still does not emulate real RS-485 bus collisions, electrical parity bit flips, or hardware UART timing.

### 2.3 Verdict: Do NOT Build a Custom RFC 2217 Server Inside VirtRig Core
- Adding stale `pyserial==3.5` as a runtime dependency violates VirtRig's dependency hygiene.
- Hand-rolling a partial Telnet IAC / RFC 2217 state machine would re-introduce subtle negotiation bugs (`pyserial#412`) without solving Windows native `COMx` needs.
- **Recommended verified workaround (Linux/macOS, localhost-only):** Run VirtRig with `transport.type: pty` (`symlink: /tmp/virtrig-dev0`) and attach an external `ser2net` instance bound strictly to `127.0.0.1`:
  ```yaml
  # External ser2net.yaml example (LOCALHOST ONLY — no auth, no TLS)
  connection: &virtrig-rfc2217
    accepter: telnet(rfc2217),tcp,localhost,2217
    enable: on
    connector: serialdev,/tmp/virtrig-dev0,9600n81,local
  ```
- **Recommended cross-platform approach (including Windows):** Use VirtRig's built-in `modbus_rtu` over `tcp` (`127.0.0.1:<port>`), which works natively with `AsyncModbusTcpClient(..., framer=FramerType.RTU)` and `pyserial`'s `socket://127.0.0.1:<port>` without RFC 2217 overhead.

---

## 3. Phase 6 Feasibility Evaluation: Physical-Device Capture & Authorized Import

### 3.1 Clear Distinction: Virtual-Device Recording vs. Physical-Device Capture

| Dimension | VirtRig `TrafficRecorder` (`--record`) | Physical-Device Capture (External Tools) |
| :--- | :--- | :--- |
| **Traffic observed** | Client <-> **VirtRig simulated device** (`EventBus`) | Client <-> **Real physical hardware** (wire / NIC / serial) |
| **Mechanism** | In-process `EventBus` subscriber | Dedicated capture tools: `tshark` / `tcpdump` (pcap), `socat -v -x`, `mitmproxy` |
| **Risk surface** | Localhost test environment only | Production OT/ICS network; requires explicit authorization & sanitization |

VirtRig must **not** reinvent `tcpdump`, `tshark`, or `mitmproxy` by embedding a production MITM TCP proxy.

### 3.2 Verified Zero-Dependency Bridge: Authorized `tshark -T json` Import
Engineers who have **explicit authorization** to capture traffic from a lab or physical test device using `tshark` can export TCP payloads cleanly:

```bash
# Capture / convert authorized pcap with tshark (standard Wireshark CLI)
tshark -r authorized_lab_capture.pcap -Y "tcp.payload && tcp.port == 502" \
  -T json -e frame.time_epoch -e tcp.stream -e tcp.srcport -e tcp.dstport -e tcp.payload \
  > authorized_capture.json
```

VirtRig can import that standard `tshark -T json` array directly into VirtRig's `schema_version: "1.0"` JSONL trace format using **pure Python stdlib (`json`)** with:
1. Direction classification by `--device-port` (packets with `tcp.dstport == device_port` -> `frame.received`; `tcp.srcport == device_port` -> `frame.sent`).
2. Mandatory resource caps (`max_input_bytes`, `max_records`, `max_frame_bytes`) and optional `--redact` rules applied **before** writing the output `.jsonl`.
3. Honest replay boundaries documented alongside the importer: imported traces work for deterministic golden-trace replay (`protocol: replay`, including `modbus_mbap_echo_tid: true`), NOT for encrypted TLS sessions, dynamic auth nonces, or stateful write-then-read device emulation.

**Verdict:** **ADOPT** a minimal, zero-dependency, strictly bounded `import_tshark_json()` + `virtrig import-trace` converter in Phase 6 (reusing `tshark`/Wireshark for capture, adding zero new runtime dependencies, and keeping physical capture strictly external and user-authorized).
