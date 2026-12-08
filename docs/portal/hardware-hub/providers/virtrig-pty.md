---
description: "VirtRig PosixPtyTransport (virtrig-pty): VERIFIED virtual serial & virtual com ports provider for linux, macos (L1, Apache-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# VirtRig PosixPtyTransport

<span class="vr-badge vr-badge--verified">Implemented & Independently Verified</span> <span class="vr-badge vr-badge--verified">VERIFIED</span>

!!! tip "Integration Boundary"
    **VirtRig Integration:** built-in (transport.type: pty)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `virtrig-pty` |
| **Category** | [Serial & Virtual COM Ports](../categories/serial.md) (`serial`) |
| **Maturity Classification** | Implemented & Independently Verified |
| **Verification Status** | `VERIFIED` |
| **Supported Operating Systems** | `linux, macos` |
| **Capability Levels** | `L1` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `posix-pty`, `/dev/pts/*`, `/dev/ttys*` |
| **Official Upstream Project** | [https://github.com/WIKKIwk/VirtRig](https://github.com/WIKKIwk/VirtRig) |
| **Upstream Implementation** | Python stdlib pty.openpty() + tty.setraw() (virtrig.transport.pty) |
| **Latest Verified Version** | `0.6.0` |
| **License** | `Apache-2.0` |
| **Redistribution Policy** | Permissive Apache-2.0 / PSF-2.0; freely redistributable. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Stdlib pty.openpty() + tty.setraw() with deterministic symlink and atomic rollback
- Transparently usable by unmodified pyserial, pymodbus ModbusSerialClient, C11 termios, and Node.js fs clients
- Works with modbus_rtu, mt_sics, generic_tcp, and replay protocols

## Prerequisites & Installation

**Required Dependencies:**

- `python>=3.11 (stdlib pty, tty, termios)`

**Installation Guidance:**

> pip install virtrig (Linux/macOS only)

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Live non-mutating pty.openpty() + tty.setraw() + close probe via `virtrig hardware doctor`.

**Reproducible Test Procedure:**

```bash
uv run pytest tests/test_modbus_rtu_and_pty.py tests/test_transparent_serial.py -v
```

**Independent Test Evidence:**

> Verified on Linux (ubuntu-latest Run #47833091933) across 7 languages (Python pyserial 3.5, C11 termios, Rust serialport 4.10.1, Go go.bug.st/serial v1.8.0, Node.js serialport 13.0.0, C# System.IO.Ports 8.0.0, Java jSerialComm 2.11.0) and on macOS arm64; 0/7 auto-discovered PTY (Level 1 confirmed), 0 FD leaks.

## Known Limitations

- Linux and macOS only (Windows virtual COMx requires WHQL-signed kernel drivers)
- Not listed by pyserial.tools.list_ports.comports() (applications must open the path or symlink)
- Does not emulate electrical RS-232/RS-485 physics, baud timing, parity errors, or t3.5 silence windows

## Related Contribution Opportunities

- [Issue #17](https://github.com/WIKKIwk/VirtRig/issues/17) — Add independent C++ / Qt (`QSerialPort`) transparent serial client example

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Serial & Virtual COM Ports](../categories/serial.md)
