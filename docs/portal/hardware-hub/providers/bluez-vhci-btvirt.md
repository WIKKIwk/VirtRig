---
description: "Linux BlueZ /dev/vhci & btvirt (bluez-vhci-btvirt): PARTIALLY VERIFIED virtual bluetooth & ble provider for linux (L1, L2, L3, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux BlueZ /dev/vhci & btvirt

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** external Linux virtual Bluetooth HCI provider

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `bluez-vhci-btvirt` |
| **Category** | [Bluetooth & BLE](../categories/bluetooth.md) (`bluetooth`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `/dev/vhci`, `hci`, `org.bluez` |
| **Official Upstream Project** | [https://github.com/bluez/bluez](https://github.com/bluez/bluez) |
| **Upstream Implementation** | Linux kernel hci_vhci + BlueZ btvirt & bluetoothd |
| **Latest Verified Version** | `5.88` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0; external Linux OS service only. |
| **Required Privileges** | `root-or-bluetooth-udev` |
| **Driver Signing** | `distro-kernel-module` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Creates paired virtual HCI controllers visible to unmodified BlueZ D-Bus and bleak clients

## Prerequisites & Installation

**Required Dependencies:**

- `Linux kernel CONFIG_BT_HCIVHCI`
- `bluez`
- `bluetoothd`

**Installation Guidance:**

> sudo modprobe hci_vhci && install BlueZ tools (btvirt).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only check for /dev/vhci existence and R/W access via `virtrig hardware doctor`.

**Reproducible Test Procedure:**

```bash
ls -l /dev/vhci && which btvirt
```

**Independent Test Evidence:**

> BlueZ 5.88 & kernel drivers/bluetooth/hci_vhci.c audited; enables Level 3 unmodified BlueZ/bleak discovery on Linux.

## Known Limitations

- Linux-only; requires hci_vhci kernel module, /dev/vhci permissions, and bluetoothd

## Related Contribution Opportunities

- [Issue #21](https://github.com/WIKKIwk/VirtRig/issues/21) — Prototype optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Bumble)

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Bluetooth & BLE](../categories/bluetooth.md)
