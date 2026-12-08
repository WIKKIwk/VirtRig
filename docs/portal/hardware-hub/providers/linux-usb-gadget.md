---
description: "Linux USB Gadget (dummy_hcd + configfs + FunctionFS) (linux-usb-gadget): PARTIALLY VERIFIED virtual usb devices provider for linux (L1, L2, L3, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux USB Gadget (dummy_hcd + configfs + FunctionFS)

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** future P2 Linux-only provider

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-usb-gadget` |
| **Category** | [USB Devices](../categories/usb.md) (`usb`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `usb-vid-pid`, `cdc-acm`, `hid`, `functionfs` |
| **Official Upstream Project** | [https://docs.kernel.org/usb/gadget_configfs.html](https://docs.kernel.org/usb/gadget_configfs.html) |
| **Upstream Implementation** | Linux kernel dummy_hcd + configfs + FunctionFS (f_fs) |
| **Latest Verified Version** | `mainline-linux` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 mainline kernel subsystem; user-space configfs/FunctionFS I/O has no copyleft propagation. |
| **Required Privileges** | `root` |
| **Driver Signing** | `distro-kernel-module` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Real kernel-enumerated USB devices with custom VID/PID, descriptors, CDC ACM, HID, bulk/interrupt endpoints, and virtual attach/detach

## Prerequisites & Installation

**Required Dependencies:**

- `Linux kernel with CONFIG_USB_DUMMY_HCD, CONFIG_USB_CONFIGFS, CONFIG_USB_FUNCTIONFS`

**Installation Guidance:**

> sudo modprobe dummy_hcd && sudo modprobe libcomposite (requires kernel with dummy_hcd built).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only check of /sys/class/udc for dummy_udc* and /sys/kernel/config/usb_gadget.

**Reproducible Test Procedure:**

```bash
modinfo dummy_hcd && ls /sys/kernel/config/usb_gadget
```

**Independent Test Evidence:**

> Kernel documentation (docs.kernel.org/usb/gadget_configfs.html, functionfs.html) audited; P2 integration proposal.

## Known Limitations

- Linux-only; requires root/CAP_SYS_ADMIN and dummy_hcd kernel module (often omitted in cloud CI kernels)

## Related Contribution Opportunities

- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [USB Devices](../categories/usb.md)
