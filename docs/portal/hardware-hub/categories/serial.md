---
description: "Compare 9 audited serial & virtual com ports virtualization providers in VirtRig's Hardware Hub: POSIX pseudo-terminals, external serial port attachments, Linux USB CDC ACM gadgets, and Microsoft-signed Windows virtual COM architecture."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Serial & Virtual COM Ports

POSIX pseudo-terminals, external serial port attachments, Linux USB CDC ACM gadgets, and Microsoft-signed Windows virtual COM architecture.

**Cataloged providers in `serial`:** `9`

| Provider | Operating Systems | Levels | Verification | Maturity | Privileges |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [VirtRig PosixPtyTransport](../providers/virtrig-pty.md) (`virtrig-pty`) | `linux, macos` | `L1` | `VERIFIED` | Implemented & Independently Verified | `unprivileged` |
| [VirtRig SerialPortTransport (External OS Port Attachment)](../providers/virtrig-serial.md) (`virtrig-serial`) | `linux, macos, windows` | `L1, L2, L3` | `VERIFIED` | Implemented (Platform Verification In Progress) | `unprivileged-port-access` |
| [socat Virtual PTY Relay](../providers/socat-pty.md) (`socat-pty`) | `linux, macos` | `L1` | `VERIFIED` | External Provider Integration | `unprivileged` |
| [Linux tty0tty Kernel Null-Modem](../providers/linux-tty0tty.md) (`linux-tty0tty`) | `linux` | `L1, L2` | `PARTIALLY VERIFIED` | External Provider Integration | `root` |
| [Linux dummy_hcd + configfs USB CDC ACM (Level 3 Virtual Serial)](../providers/linux-usb-cdc-acm-gadget.md) (`linux-usb-cdc-acm-gadget`) | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | External Provider Integration | `root-setup (unprivileged I/O via udev rule)` |
| [com0com Windows Null-Modem Emulator](../providers/win-com0com.md) (`win-com0com`) | `windows` | `—` | `UNSUPPORTED` | Unsupported / Not Applicable | `administrator` |
| [Microsoft VirtualSerial2 (UMDF2 Sample)](../providers/win-virtualserial2.md) (`win-virtualserial2`) | `windows` | `L1, L2` | `PARTIALLY VERIFIED` | Research-Only Capability | `administrator` |
| [SerialLoom Windows Virtual COM (via WHLK-signed usbip-win2 + usbser.sys)](../providers/win-serialloom.md) (`win-serialloom`) | `windows` | `L1, L2, L3` | `PARTIALLY VERIFIED` | External Provider Integration | `administrator-install-and-rename` |
| [ser2net RFC 2217 Serial-over-TCP Daemon](../providers/ser2net-rfc2217.md) (`ser2net-rfc2217`) | `linux, macos` | `L1` | `PARTIALLY VERIFIED` | External Provider Integration | `unprivileged` |

## Related Open Community Issues

- [Issue #3](https://github.com/WIKKIwk/VirtRig/issues/3) — Add `virtrig init modbus_rtu` starter YAML profile template
- [Issue #6](https://github.com/WIKKIwk/VirtRig/issues/6) — Add zero-dependency `socat -v -x` hexadecimal capture importer
- [Issue #10](https://github.com/WIKKIwk/VirtRig/issues/10) — Add declarative YAML profile for an RS-232 / TCP barcode scanner
- [Issue #17](https://github.com/WIKKIwk/VirtRig/issues/17) — Add independent C++ / Qt (`QSerialPort`) transparent serial client example
- [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19) — Verify Microsoft-signed Windows 11 virtual COM providers (Secure Boot + HVCI)
- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [How to Add a Provider](../../contributing/hardware-hub.md)
