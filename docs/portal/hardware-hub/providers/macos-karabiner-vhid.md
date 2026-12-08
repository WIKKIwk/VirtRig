---
description: "Karabiner DriverKit VirtualHIDDevice (macos-karabiner-vhid): PARTIALLY VERIFIED virtual human interface devices (hid) provider for macos (L2, L3, Unlicense)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Karabiner DriverKit VirtualHIDDevice

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** external reference for macOS DriverKit virtual keyboard/pointing devices

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `macos-karabiner-vhid` |
| **Category** | [Human Interface Devices (HID)](../categories/hid.md) (`hid`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `macos` |
| **Capability Levels** | `L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `DriverKit`, `HID-keyboard-pointer` |
| **Official Upstream Project** | [https://github.com/pqrs-org/Karabiner-DriverKit-VirtualHIDDevice](https://github.com/pqrs-org/Karabiner-DriverKit-VirtualHIDDevice) |
| **Upstream Implementation** | pqrs-org/Karabiner-DriverKit-VirtualHIDDevice |
| **Latest Verified Version** | `8.9.0` |
| **License** | `Unlicense` |
| **Redistribution Policy** | Unlicense; external notarized DriverKit extension only. |
| **Required Privileges** | `system-extension-consent` |
| **Driver Signing** | `notarized-driverkit` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Signed macOS DriverKit virtual keyboard and pointing device

## Prerequisites & Installation

**Required Dependencies:**

- `macOS System Extension approval`

**Installation Guidance:**

> Install notarized package from https://github.com/pqrs-org/Karabiner-DriverKit-VirtualHIDDevice/releases.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Inspect macOS systemextensionsctl list (external reference).

**Reproducible Test Procedure:**

```bash
Inspect pqrs-org/Karabiner-DriverKit-VirtualHIDDevice releases
```

**Independent Test Evidence:**

> Upstream v8.9.0 audited; scoped to keyboard/pointing devices.

## Known Limitations

- Requires macOS System Extension user approval; scoped to keyboard/pointing HID rather than arbitrary vendor HID-POS

## Related Contribution Opportunities

- [Issue #18](https://github.com/WIKKIwk/VirtRig/issues/18) — Expand read-only `virtrig hardware doctor` probes (including `/dev/uhid`)

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Human Interface Devices (HID)](../categories/hid.md)
