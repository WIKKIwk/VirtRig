---
description: "Compare 3 audited bluetooth & ble virtualization providers in VirtRig's Hardware Hub: Software Bluetooth LE stacks (Google Bumble), virtual HCI controllers (RootCanal), and Linux BlueZ VHCI research."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Bluetooth & BLE

Software Bluetooth LE stacks (Google Bumble), virtual HCI controllers (RootCanal), and Linux BlueZ VHCI research.

**Cataloged providers in `bluetooth`:** `3`

| Provider | Operating Systems | Levels | Verification | Maturity | Privileges |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Linux BlueZ /dev/vhci & btvirt](../providers/bluez-vhci-btvirt.md) (`bluez-vhci-btvirt`) | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability | `root-or-bluetooth-udev` |
| [Google Bumble Python Bluetooth Stack](../providers/google-bumble.md) (`google-bumble`) | `linux, macos, windows` | `L1, L3` | `PARTIALLY VERIFIED` | Research-Only Capability | `unprivileged` |
| [Google rootcanal Virtual Bluetooth Controller](../providers/google-rootcanal.md) (`google-rootcanal`) | `linux, macos` | `L1` | `PARTIALLY VERIFIED` | Research-Only Capability | `unprivileged` |

## Related Open Community Issues

- [Issue #21](https://github.com/WIKKIwk/VirtRig/issues/21) — Prototype optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Bumble)

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [How to Add a Provider](../../contributing/hardware-hub.md)
