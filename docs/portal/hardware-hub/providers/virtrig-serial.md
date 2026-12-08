---
description: "VirtRig SerialPortTransport (External OS Port Attachment) (virtrig-serial): VERIFIED virtual serial & virtual com ports provider for linux, macos, windows (L1, L2, L3, Apache-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# VirtRig SerialPortTransport (External OS Port Attachment)

<span class="vr-badge vr-badge--partial">Implemented (Platform Verification In Progress)</span> <span class="vr-badge vr-badge--verified">VERIFIED</span>

!!! info "Integration Boundary"
    **VirtRig Integration:** built-in (transport.type: serial)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `virtrig-serial` |
| **Category** | [Serial & Virtual COM Ports](../categories/serial.md) (`serial`) |
| **Maturity Classification** | Implemented (Platform Verification In Progress) |
| **Verification Status** | `VERIFIED` |
| **Supported Operating Systems** | `linux, macos, windows` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `/dev/ttyGS*`, `/dev/tnt*`, `/dev/pts/*`, `COMx` |
| **Official Upstream Project** | [https://github.com/WIKKIwk/VirtRig](https://github.com/WIKKIwk/VirtRig) |
| **Upstream Implementation** | Python stdlib POSIX termios / Win32 ctypes (virtrig.transport.serial_port) |
| **Latest Verified Version** | `0.6.0` |
| **License** | `Apache-2.0` |
| **Redistribution Policy** | Permissive Apache-2.0 / PSF-2.0; freely redistributable. |
| **Required Privileges** | `unprivileged-port-access` |
| **Driver Signing** | `none (reuses OS or user-installed signed driver)` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Attaches VirtRig unprivileged to any existing user-configured OS serial port without bundling drivers
- Enables Level 3 Linux USB CDC ACM (/dev/ttyGS0 -> /dev/ttyACM0) and Level 2/3 Windows virtual COM pairs (e.g., COM20 <-> COM21)
- Avoids Windows inbox usbser.sys ReadIntervalTimeout quirk by using ReadTotalTimeoutConstant only

## Prerequisites & Installation

**Required Dependencies:**

- `python>=3.11 (stdlib termios on POSIX; stdlib ctypes on Windows)`

**Installation Guidance:**

> Built into VirtRig; configure transport.type: serial with an explicit existing port path.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only check of user-provisioned /dev/ttyGS*, /dev/tnt* (POSIX) or HKLM\HARDWARE\DEVICEMAP\SERIALCOMM (Windows).

**Reproducible Test Procedure:**

```bash
uv run pytest tests/test_serial_port_transport.py -v
```

**Independent Test Evidence:**

> Verified on POSIX against independent PTY pairs with unmodified serial clients; Windows path normalization & Win32 timeout safety tested on Windows CI (live Windows COM pair test pending external provider bench).

## Known Limitations

- Requires the user or OS to provision the underlying paired serial port or virtual COM pair beforehand
- Capability level (L1 vs L2 vs L3) is determined by the underlying OS endpoint

## Related Contribution Opportunities

- [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19) — Verify Windows 11 signed virtual COM providers with `transport.type: serial`
- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux `dummy_hcd` Level 3 CDC ACM with `transport.type: serial`

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Serial & Virtual COM Ports](../categories/serial.md)
