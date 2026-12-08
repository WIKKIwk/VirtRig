---
description: "Google rootcanal Virtual Bluetooth Controller (google-rootcanal): PARTIALLY VERIFIED virtual bluetooth & ble provider for linux, macos (L1, Apache-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Google rootcanal Virtual Bluetooth Controller

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** optional unprivileged virtual controller backend paired with Bumble

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `google-rootcanal` |
| **Category** | [Bluetooth & BLE](../categories/bluetooth.md) (`bluetooth`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux, macos` |
| **Capability Levels** | `L1` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `hci-tcp`, `ble-link-layer` |
| **Official Upstream Project** | [https://github.com/google/rootcanal](https://github.com/google/rootcanal) |
| **Upstream Implementation** | google/rootcanal virtual Bluetooth controller |
| **Latest Verified Version** | `1.13.0` |
| **License** | `Apache-2.0` |
| **Redistribution Policy** | Permissive Apache-2.0. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Simulates virtual Bluetooth Classic/BLE controllers and RF topology in user space

## Prerequisites & Installation

**Required Dependencies:**

- `rootcanal binary (Linux/macOS)`

**Installation Guidance:**

> Build or install from https://github.com/google/rootcanal.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('rootcanal').

**Reproducible Test Procedure:**

```bash
Inspect google/rootcanal CLI and Android Emulator HCI integration
```

**Independent Test Evidence:**

> Upstream v1.13.0 audited; unprivileged HCI loopback backend paired with Bumble.

## Known Limitations

- Does not inject virtual controllers into macOS CoreBluetooth or Windows Bluetooth stacks

## Related Contribution Opportunities

- [Issue #21](https://github.com/WIKKIwk/VirtRig/issues/21) — Prototype optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Bumble)

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Bluetooth & BLE](../categories/bluetooth.md)
