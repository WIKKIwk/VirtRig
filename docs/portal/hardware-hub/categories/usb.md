---
description: "Compare 6 audited usb devices virtualization providers in VirtRig's Hardware Hub: Linux kernel USB gadget frameworks, USB/IP, umockdev, Windows UDE references, and honest macOS DriverKit limitations."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# USB Devices

Linux kernel USB gadget frameworks, USB/IP, umockdev, Windows UDE references, and honest macOS DriverKit limitations.

**Cataloged providers in `usb`:** `6`

| Provider | Operating Systems | Levels | Verification | Maturity | Privileges |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Linux USB Gadget (dummy_hcd + configfs + FunctionFS)](../providers/linux-usb-gadget.md) (`linux-usb-gadget`) | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability | `root` |
| [Linux USB Raw Gadget](../providers/linux-raw-gadget.md) (`linux-raw-gadget`) | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability | `root` |
| [Linux USB/IP (vhci_hcd + User-Space Server)](../providers/linux-usbip.md) (`linux-usbip`) | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability | `root` |
| [umockdev Userspace Device Mocking](../providers/linux-umockdev.md) (`linux-umockdev`) | `linux` | `—` | `PARTIALLY VERIFIED` | Research-Only Capability | `unprivileged` |
| [usbip-win2 (Windows UDE USB/IP Client)](../providers/win-usbip-win2.md) (`win-usbip-win2`) | `windows` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability | `administrator` |
| [macOS DriverKit IOUserUSBHostDevice](../providers/macos-driverkit-usb.md) (`macos-driverkit-usb`) | `macos` | `—` | `UNSUPPORTED` | Unsupported / Not Applicable | `system-extension-consent` |

## Related Open Community Issues

- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [How to Add a Provider](../../contributing/hardware-hub.md)
