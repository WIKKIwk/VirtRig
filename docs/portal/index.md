---
description: "VirtRig v0.6.0: open-source headless hardware simulation platform and 35-provider Hardware Hub for testing Modbus, MT-SICS scales, virtual serial ports, and Linux SocketCAN without physical hardware."
---
# VirtRig — Real protocols. Virtual devices.

**VirtRig** is an open-source (Apache-2.0), headless **hardware simulation platform** and **verified virtual hardware knowledge base**. Test real industrial and embedded software against stateful virtual PLCs, weighing scales, serial devices, and Linux virtual CAN nodes—over real OS sockets, POSIX pseudo-terminals, and SocketCAN—without physical hardware.

!!! success "Current Published Stable Release on PyPI"
    - **Stable (`v0.6.0`):** `pip install virtrig` — includes `tcp`, `pty`, `serial`, and Linux `socketcan` transports; `generic_tcp`, `modbus_tcp`, `modbus_rtu`, `mt_sics`, and `replay` adapters; `virtrig hardware list|doctor|show` (35-provider schema `2.0` catalog); deterministic fault injection; JSONL recording/redaction; and the `pytest11` plugin.
    - **Previous Stable (`v0.5.0`):** `pip install "virtrig==0.5.0"` (`v0.6.0-rc.1` is superseded by stable `v0.6.0`).

---

## Five Answers in 60 Seconds

### 1. What problem does VirtRig solve?
Hardware-dependent test suites usually break down into fragile physical test benches (unusable in parallel CI) or in-process mocks (which hide wire framing, CRC, byte-order, and socket-disconnect bugs). VirtRig exposes **real local OS endpoints** (`127.0.0.1:<port>`, `/dev/pts/N`, `/dev/ttysNNN`, `socketcan://vcan0`) backed by deterministic state and seeded failure injection, so unmodified applications in **Python, Rust, Go, Node.js, C, C#, or Java** run real integration tests in milliseconds.

### 2. Is my hardware or virtual port supported?
Check the **[Hardware Hub](hardware-hub/index.md)** to search and filter **35 audited virtual hardware solutions** across Serial/COM, CAN, Ethernet, USB, Bluetooth/BLE, HID, GPIO/I2C/SPI, and Industrial peripherals—with honest separation between **implemented VirtRig transports**, **external OS integrations**, **research-only references**, and **explicitly unsupported tools**.

### 3. Which operating systems are compatible?
| Capability | Linux | macOS | Windows | Minimum Version |
| :--- | :---: | :---: | :---: | :--- |
| Local TCP (`tcp`: Modbus TCP/RTU, MT-SICS, Generic TCP, Replay) | Verified | Verified | Verified | `v0.5.0` |
| POSIX Virtual Serial (`pty`: `/dev/pts/*`, `/dev/ttys*`) | Verified | Verified | Unsupported | `v0.5.0` |
| External OS Serial Attachment (`serial`: `/dev/ttyGS*`, `COMx`) | Verified | Verified | Experimental *(signed driver required; [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19))* | `v0.6.0` |
| Virtual CAN Bus (`socketcan`: `vcan0`, `vxcan0`) | Verified (`vcan0`) | Unsupported | Unsupported | `v0.6.0` |
| Hardware Catalog & Diagnostics (`virtrig hardware`) | Verified | Verified | Verified | `v0.6.0` |

See [Platform Compatibility](getting-started/platform-compatibility.md) for full OS boundaries.

### 4. How do I install and run my first virtual device?

```bash
pip install virtrig
virtrig init modbus_tcp -o plc.yaml
virtrig validate plc.yaml
virtrig run plc.yaml
```

Continue with [Quick Start](getting-started/index.md) or jump straight into executable [Device Recipes](recipes/index.md).

### 5. How can I contribute missing hardware or protocols?
You do not need to modify VirtRig's core engine to contribute. Add a declarative YAML device profile, a verified entry to the 35-provider Hardware Hub, platform verification evidence, or an independent client example—see the [Contributor Guide](contributing/index.md) and [Contribute to Hardware Hub](contributing/hardware-hub.md).

---

## Explore the Portal

- **[Hardware Hub (35 Providers)](hardware-hub/index.md)** — Filter by category, OS, capability level (`L1`/`L2`/`L3`), verification status, and privileges.
- **[Real-World Application Compatibility](hardware-hub/applications.md)** — Reproducible automated suites for unmodified Node-RED `5.0.10`, Home Assistant Core `2026.12.1`, and FUXA SCADA `v1.3.6-3098` against published `virtrig==0.6.0`.
- **[Virtual Printing Lab (`virtrig[printing]`)](hardware-hub/virtual-printing-lab.md)** — Optional offline ZPL II & Epson ESC/POS virtual printers with exact physical media dimensions, PNG/PDF/SVG rendering, independent `zxing-cpp` barcode decoding, and fault simulation.
- **[Verified Device Recipes](recipes/index.md)** — Copy-paste YAML profiles, independent clients, and failure simulations for Modbus TCP/RTU, MT-SICS scales, POSIX PTY, External Serial, Linux SocketCAN, and Replay.
- **[Guides & Reference](reference/protocols.md)** — Protocols, transports, fault injection, `pytest` fixtures, CLI, Python SDK, cross-language interop, and industrial ERP/MES integration.
- **[Community & Project](contributing/index.md)** — Open issues, architecture ADRs, security boundaries, release notes, and local preview instructions.
