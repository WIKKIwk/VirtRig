---
description: "Compare 3 audited human interface devices (hid) virtualization providers in VirtRig's Hardware Hub: Linux /dev/uhid raw HID-POS research, macOS DriverKit HID references, and archived Windows virtual gamepad status."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Human Interface Devices (HID)

Linux /dev/uhid raw HID-POS research, macOS DriverKit HID references, and archived Windows virtual gamepad status.

**Cataloged providers in `hid`:** `3`

| Provider | Operating Systems | Levels | Verification | Maturity | Privileges |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Linux /dev/uhid User-Space HID](../providers/linux-uhid.md) (`linux-uhid`) | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability | `root-or-udev-group` |
| [Karabiner DriverKit VirtualHIDDevice](../providers/macos-karabiner-vhid.md) (`macos-karabiner-vhid`) | `macos` | `L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability | `system-extension-consent` |
| [nefarius/ViGEmBus (Archived/EOL)](../providers/win-vigembus.md) (`win-vigembus`) | `windows` | `—` | `NOT APPLICABLE` | Unsupported / Not Applicable | `administrator` |

## Related Open Community Issues

- [Issue #18](https://github.com/WIKKIwk/VirtRig/issues/18) — Expand read-only `virtrig hardware doctor` probes (including `/dev/uhid`)

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [How to Add a Provider](../../contributing/hardware-hub.md)
