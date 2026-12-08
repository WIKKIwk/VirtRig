---
description: "Comparison of VirtRig v0.6.0 transports (tcp, pty, serial, socketcan), L1-L3 OS discovery boundaries, safety guardrails, and cross-platform support."
---
# Virtual Ports & Transports

VirtRig's transport layer exposes virtual devices over real operating-system endpoints while strictly enforcing least-privilege resource ownership.

| Transport | `transport.type` | Min Version | Platforms | Capability Level | Security & Ownership Contract |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Local TCP** | `tcp` | `v0.5.0` | Linux, macOS, Windows | `L1` | Binds `127.0.0.1` by default; supports `port: 0` ephemeral binding and OS-level `connection_refused` |
| **POSIX PTY** | `pty` | `v0.5.0` | Linux, macOS | `L1` | Stdlib `pty.openpty()` + `tty.setraw()`; refuses to unlink non-symlink files; atomic FD rollback on error; clear `RuntimeError` on Windows |
| **External Serial Port** | `serial` | `v0.6.0` | Linux, macOS *(Windows experimental)* | `L1` / `L2` / `L3` *(depends on OS port)* | Attaches unprivileged to explicit user-provisioned path (`/dev/ttyGS0`, `/dev/tnt0`, `COM20`); never probes hardware, installs drivers, or unlinks external nodes; Win32 64-bit `CreateFileW` prototypes + `CancelIoEx` teardown |
| **Linux SocketCAN** | `socketcan` | `v0.6.0` | Linux only | `L1` / `L2` | Pure stdlib `socket.AF_CAN` / `CAN_RAW`; Classical CAN (`16` B) + CAN FD (`72` B) + `CAN_RAW_FILTER`; refuses physical CAN (`can0`) by default (`allow_physical: false`); never runs `modprobe` or `ip link` |

## Choosing the Right Transport

1. **Need cross-platform CI (Linux + macOS + Windows) with zero setup?** Use `transport.type: tcp` (`modbus_tcp`, `modbus_rtu` over TCP, `mt_sics` over TCP, `generic_tcp`).
2. **Testing POSIX serial code (`pyserial`, `serialport-rs`, `termios`, `node-serialport`) in Linux/macOS CI?** Use `transport.type: pty` — zero root privileges, zero external `socat` binaries.
3. **Need OS port auto-discovery (`list_ports`, USB VID/PID, `/dev/serial/by-id/*`) or Windows signed virtual COM?** Provision the OS provider explicitly and attach VirtRig via `transport.type: serial` (`v0.6.0+`). Explore audited providers in the [Hardware Hub](../hardware-hub/index.md).
4. **Testing Linux automotive or robotics CAN applications?** Provision `vcan0` and attach VirtRig via `transport.type: socketcan` (`v0.6.0+`).
