---
description: "Google Bumble Python Bluetooth Stack (google-bumble): PARTIALLY VERIFIED virtual bluetooth & ble provider for linux, macos, windows (L1, L3, Apache-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Google Bumble Python Bluetooth Stack

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** top P2 optional extra candidate (virtrig[bluetooth], Apache-2.0)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `google-bumble` |
| **Category** | [Bluetooth & BLE](../categories/bluetooth.md) (`bluetooth`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux, macos, windows` |
| **Capability Levels** | `L1, L3` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `ble-gatt`, `vhci`, `rootcanal`, `tcp-hci` |
| **Official Upstream Project** | [https://github.com/google/bumble](https://github.com/google/bumble) |
| **Upstream Implementation** | google/bumble Python Bluetooth stack |
| **Latest Verified Version** | `0.0.237` |
| **License** | `Apache-2.0` |
| **Redistribution Policy** | Permissive Apache-2.0 (directly compatible with optional VirtRig extra). |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Full Python BLE GATT server/client and HCI controller bridging to Linux /dev/vhci or rootcanal

## Prerequisites & Installation

**Required Dependencies:**

- `python>=3.10`
- `bumble (PyPI)`

**Installation Guidance:**

> pip install bumble (optional future virtrig[bluetooth] extra).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check Python importability of `bumble` (and /dev/vhci on Linux for OS-level discovery).

**Reproducible Test Procedure:**

```bash
python -c 'import bumble'
```

**Independent Test Evidence:**

> Upstream v0.0.237 audited; P2 integration proposal (no custom Bluetooth stack in M10).

## Known Limitations

- Unmodified OS Bluetooth app discovery requires Linux /dev/vhci + BlueZ (no macOS/Windows software HCI loopback)

## Related Contribution Opportunities

- [Issue #21](https://github.com/WIKKIwk/VirtRig/issues/21) — Prototype optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Bumble)

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Bluetooth & BLE](../categories/bluetooth.md)
