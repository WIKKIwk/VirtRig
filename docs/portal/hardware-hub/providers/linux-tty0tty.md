---
description: "Linux tty0tty Kernel Null-Modem (linux-tty0tty): PARTIALLY VERIFIED virtual serial & virtual com ports provider for linux (L1, L2, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux tty0tty Kernel Null-Modem

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** external user-managed OS facility only

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-tty0tty` |
| **Category** | [Serial & Virtual COM Ports](../categories/serial.md) (`serial`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `/dev/tnt0-7`, `/sys/class/tty` |
| **Official Upstream Project** | [https://github.com/lcgamboa/tty0tty](https://github.com/lcgamboa/tty0tty) |
| **Upstream Implementation** | lcgamboa/tty0tty out-of-tree Linux kernel module |
| **Latest Verified Version** | `1.4` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 kernel module; user-managed external OS facility only. |
| **Required Privileges** | `root` |
| **Driver Signing** | `mok-if-secure-boot` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Creates paired /dev/tnt* character devices visible under /sys/class/tty
- Cross-wires DTR/DSR and RTS/CTS control lines in kernel space

## Prerequisites & Installation

**Required Dependencies:**

- `linux-headers`
- `dkms`
- `gcc/make`

**Installation Guidance:**

> Build/install out-of-tree kernel module from https://github.com/lcgamboa/tty0tty (requires root and MOK signing if Secure Boot enabled).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only check for /dev/tnt* character devices and /proc/tty/drivers 'serial' entry.

**Reproducible Test Procedure:**

```bash
ls /dev/tnt* (after user-managed DKMS module install)
```

**Independent Test Evidence:**

> Upstream module/tty0tty.c source inspected (2026-12-07): registers TTY_DRIVER_TYPE_SERIAL (discovered by pyserial) with NULL parent (filtered out by Node.js serialport, Rust serialport-rs, and .NET).

## Known Limitations

- Linux-only out-of-tree kernel module requiring kernel headers, root, and MOK signing under Secure Boot

## Related Contribution Opportunities

- [Issue #3](https://github.com/WIKKIwk/VirtRig/issues/3) — Add `virtrig init modbus_rtu` starter YAML profile template
- [Issue #6](https://github.com/WIKKIwk/VirtRig/issues/6) — Add zero-dependency `socat -v -x` hexadecimal capture importer
- [Issue #10](https://github.com/WIKKIwk/VirtRig/issues/10) — Add declarative YAML profile for an RS-232 / TCP barcode scanner
- [Issue #17](https://github.com/WIKKIwk/VirtRig/issues/17) — Add independent C++ / Qt (`QSerialPort`) transparent serial client example
- [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19) — Verify Microsoft-signed Windows 11 virtual COM providers (Secure Boot + HVCI)
- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Serial & Virtual COM Ports](../categories/serial.md)
