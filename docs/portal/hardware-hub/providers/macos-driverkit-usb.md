---
description: "macOS DriverKit IOUserUSBHostDevice (macos-driverkit-usb): UNSUPPORTED virtual usb devices provider for macos (None (N/A), Proprietary-OS-API)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# macOS DriverKit IOUserUSBHostDevice

<span class="vr-badge vr-badge--unsupported">Unsupported / Not Applicable</span> <span class="vr-badge vr-badge--unsupported">UNSUPPORTED</span>

!!! danger "Integration Boundary"
    **VirtRig Integration:** not applicable for arbitrary synthetic USB devices on macOS

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `macos-driverkit-usb` |
| **Category** | [USB Devices](../categories/usb.md) (`usb`) |
| **Maturity Classification** | Unsupported / Not Applicable |
| **Verification Status** | `UNSUPPORTED` |
| **Supported Operating Systems** | `macos` |
| **Capability Levels** | `None (N/A)` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `USBDriverKit`, `dext` |
| **Official Upstream Project** | [https://developer.apple.com/documentation/usbdriverkit](https://developer.apple.com/documentation/usbdriverkit) |
| **Upstream Implementation** | Apple USBDriverKit (IOUserUSBHostDevice) |
| **Latest Verified Version** | `macOS DriverKit` |
| **License** | `Proprietary-OS-API` |
| **Redistribution Policy** | Proprietary macOS SDK/entitlements; cannot create arbitrary synthetic USB host controllers. |
| **Required Privileges** | `system-extension-consent` |
| **Driver Signing** | `apple-entitlement-per-vid` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- User-space driver framework for physical USB devices matching Apple-approved Vendor IDs

## Prerequisites & Installation

**Required Dependencies:**

- `Xcode`
- `Apple Developer ID`
- `Apple per-VID DriverKit entitlement`

**Installation Guidance:**

> Unsupported for arbitrary synthetic virtual USB devices on macOS.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Documented OS platform boundary.

**Reproducible Test Procedure:**

```bash
Documented OS platform boundary
```

**Independent Test Evidence:**

> Apple USBDriverKit official documentation audited.

## Known Limitations

- Requires Apple Developer ID, per-VID Apple entitlement approval, and does not provide an unprivileged synthetic USB host controller

## Related Contribution Opportunities

- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [USB Devices](../categories/usb.md)
