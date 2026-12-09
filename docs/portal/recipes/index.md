---
description: "Eight verified VirtRig v0.6.0 device recipes covering Generic TCP, Modbus TCP PLC, Modbus RTU, MT-SICS weighing scale over PTY, External Serial, SocketCAN vcan0, Replay, and Fault Injection."
---
# Verified Device Recipes

Every recipe below is backed by an **existing, automated, verified VirtRig implementation**—no speculative examples or unverified drivers. Each recipe specifies the exact VirtRig version required, supported operating systems, minimal YAML profile, an independent zero-VirtRig-import client, expected output, deterministic failure simulation, and honest limitations.

| Recipe | Protocol / Transport | Min Version | Supported OS |
| :--- | :--- | :--- | :--- |
| [Generic TCP Device](generic-tcp.md) | `generic_tcp` over `tcp` | `v0.5.0` | Linux, macOS, Windows |
| [Modbus TCP Virtual PLC](modbus-tcp.md) | `modbus_tcp` over `tcp` | `v0.5.0` | Linux, macOS, Windows |
| [Modbus RTU (TCP & POSIX PTY)](modbus-rtu.md) | `modbus_rtu` over `tcp` / `pty` | `v0.5.0` | Linux, macOS, Windows (`tcp`); Linux, macOS (`pty`) |
| [MT-SICS Weighing Scale (POSIX PTY)](mt-sics-scale.md) | `mt_sics` over `pty` (or `tcp`) | `v0.5.0` | Linux, macOS (`pty`); all OSes (`tcp`) |
| [External Serial Port Attachment](external-serial.md) | `mt_sics` / `modbus_rtu` over `serial` | `v0.6.0` | Linux, macOS *(Windows signed VCOM experimental)* |
| [Linux SocketCAN (`vcan0`)](socketcan-vcan.md) | `generic_tcp` (`raw`) over `socketcan` | `v0.6.0` | Linux (`vcan0` provisioned) |
| [Record, Redact & Replay](record-and-replay.md) | `replay` + `--record` / `import-trace` | `v0.5.0` | Linux, macOS, Windows |
| [Fault Injection Scenarios](fault-injection.md) | Transport, Protocol & State Faults | `v0.5.0` | Linux, macOS, Windows |

!!! tip "Connecting Existing Industrial Software?"
    See **[Real-World Application Compatibility](../hardware-hub/applications.md)** for verified zero-code-change recipes connecting unmodified **Node-RED `5.0.10`**, **Home Assistant Core `2026.12.1`**, and **FUXA SCADA `v1.3.6`** to published `virtrig==0.6.0`.

!!! note "Looking for More Device Profiles?"
    Additional community profiles (Modbus energy meter [#4](https://github.com/WIKKIwk/VirtRig/issues/4), RS-232 barcode scanner [#10](https://github.com/WIKKIwk/VirtRig/issues/10), ZPL port-9100 printer [#11](https://github.com/WIKKIwk/VirtRig/issues/11), virtual CAN ECU with DBC [#15](https://github.com/WIKKIwk/VirtRig/issues/15)) are intentionally reserved for external contributors. See [Contribute to Hardware Hub](../contributing/hardware-hub.md).
