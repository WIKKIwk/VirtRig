---
description: "Linux USB/IP (vhci_hcd + User-Space Server) (linux-usbip): PARTIALLY VERIFIED virtual usb devices provider for linux (L1, L2, L3, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux USB/IP (vhci_hcd + User-Space Server)

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** top future Apache-2.0 user-space virtual USB server path on Linux

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-usbip` |
| **Category** | [USB Devices](../categories/usb.md) (`usb`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `usb-over-ip`, `vhci_hcd` |
| **Official Upstream Project** | [https://docs.kernel.org/usb/usbip_protocol.html](https://docs.kernel.org/usb/usbip_protocol.html) |
| **Upstream Implementation** | Linux kernel USB/IP (vhci_hcd) + documented TCP protocol |
| **Latest Verified Version** | `mainline-linux` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 kernel client; an independent Apache-2.0 user-space USB/IP TCP server on 127.0.0.1 is license-clean. |
| **Required Privileges** | `root` |
| **Driver Signing** | `distro-kernel-module` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Allows an Apache-2.0 user-space TCP server on 127.0.0.1 to expose virtual USB devices to Linux vhci_hcd

## Prerequisites & Installation

**Required Dependencies:**

- `Linux kernel vhci-hcd module`
- `usbip userspace utility`

**Installation Guidance:**

> sudo modprobe vhci-hcd && sudo apt install linux-tools-generic (attach via 127.0.0.1 only).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('usbip') and /sys/devices/platform/vhci_hcd.0.

**Reproducible Test Procedure:**

```bash
which usbip && modinfo vhci-hcd
```

**Independent Test Evidence:**

> Kernel USB/IP protocol specification audited; top P2 Apache-2.0 virtual USB server proposal.

## Known Limitations

- Requires root and vhci_hcd kernel module to attach; cleartext protocol (localhost only)

## Related Contribution Opportunities

- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [USB Devices](../categories/usb.md)
