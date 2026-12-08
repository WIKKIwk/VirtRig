---
description: "Linux USB Raw Gadget (linux-raw-gadget): PARTIALLY VERIFIED virtual usb devices provider for linux (L1, L2, L3, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux USB Raw Gadget

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** reference for low-level USB fuzzing and packet proxying

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-raw-gadget` |
| **Category** | [USB Devices](../categories/usb.md) (`usb`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `/dev/raw-gadget`, `ioctl` |
| **Official Upstream Project** | [https://github.com/xairy/raw-gadget](https://github.com/xairy/raw-gadget) |
| **Upstream Implementation** | Linux kernel raw_gadget + xairy/raw-gadget |
| **Latest Verified Version** | `mainline >= 5.7` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 kernel module; reference/user-space ioctl client only. |
| **Required Privileges** | `root` |
| **Driver Signing** | `distro-kernel-module` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Delivers raw USB SETUP, control, bulk, and interrupt packets directly to user space

## Prerequisites & Installation

**Required Dependencies:**

- `Linux kernel >= 5.7 with CONFIG_USB_RAW_GADGET and dummy_hcd`

**Installation Guidance:**

> sudo modprobe dummy_hcd && sudo modprobe raw_gadget

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only check for /dev/raw-gadget character device.

**Reproducible Test Procedure:**

```bash
modinfo raw_gadget
```

**Independent Test Evidence:**

> Upstream xairy/raw-gadget and kernel docs audited 2026-12-07.

## Known Limitations

- Linux-only; requires root and dummy_hcd/raw_gadget modules; user space must implement full USB enumeration

## Related Contribution Opportunities

- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [USB Devices](../categories/usb.md)
