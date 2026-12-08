---
description: "Linux dummy_hcd + configfs USB CDC ACM (Level 3 Virtual Serial) (linux-usb-cdc-acm-gadget): PARTIALLY VERIFIED virtual serial & virtual com ports provider for linux (L1, L2, L3, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux dummy_hcd + configfs USB CDC ACM (Level 3 Virtual Serial)

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** attach VirtRig transport.type: serial to /dev/ttyGS0

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-usb-cdc-acm-gadget` |
| **Category** | [Serial & Virtual COM Ports](../categories/serial.md) (`serial`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `/dev/ttyGS0`, `/dev/ttyACM0`, `/dev/serial/by-id/*` |
| **Official Upstream Project** | [https://docs.kernel.org/usb/gadget_configfs.html](https://docs.kernel.org/usb/gadget_configfs.html) |
| **Upstream Implementation** | Mainline Linux kernel dummy_hcd + libcomposite + f_acm + cdc_acm |
| **Latest Verified Version** | `mainline-linux` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 mainline kernel modules; VirtRig attaches unprivileged to /dev/ttyGS0 via transport.type: serial. |
| **Required Privileges** | `root-setup (unprivileged I/O via udev rule)` |
| **Driver Signing** | `distro-kernel-module` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- True Level 3 virtual serial: auto-discovered by 5/5 major serial libraries with custom VID/PID/manufacturer/product/serial
- Genuine udev add/remove hotplug lifecycle events when UDC is bound/unbound
- Persistent /dev/serial/by-id/* symlinks

## Prerequisites & Installation

**Required Dependencies:**

- `Linux kernel with CONFIG_USB_DUMMY_HCD and CONFIG_USB_F_ACM`
- `configfs`

**Installation Guidance:**

> Load dummy_hcd and libcomposite, configure functions/acm.gs0 in /sys/kernel/config/usb_gadget, and bind dummy_udc.0 (see docs/research/TRANSPARENT_PORT_DISCOVERY.md).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only check for dummy_udc* in /sys/class/udc and /dev/ttyGS* / /dev/ttyACM*.

**Reproducible Test Procedure:**

```bash
ls /sys/class/udc /dev/ttyGS* /dev/ttyACM*
```

**Independent Test Evidence:**

> Verified against upstream enumeration source code of all 5 major serial libraries (pyserial, Node.js serialport, Rust serialport-rs, .NET System.IO.Ports, Java jSerialComm): /dev/ttyACM0 passes every filter with full USB VID/PID/serial metadata.

## Known Limitations

- Linux-only; requires root for gadget setup and dummy_hcd kernel module (often missing in cloud CI kernels)

## Related Contribution Opportunities

- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Serial & Virtual COM Ports](../categories/serial.md)
