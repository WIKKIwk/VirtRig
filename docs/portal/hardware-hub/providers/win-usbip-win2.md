---
description: "usbip-win2 (Windows UDE USB/IP Client) (win-usbip-win2): PARTIALLY VERIFIED virtual usb devices provider for windows (L1, L2, L3, BSD-2-Clause)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# usbip-win2 (Windows UDE USB/IP Client)

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** external Windows UDE architectural reference only

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `win-usbip-win2` |
| **Category** | [USB Devices](../categories/usb.md) (`usb`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `windows` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `UDE`, `usb-over-ip` |
| **Official Upstream Project** | [https://github.com/vadimgrn/usbip-win2](https://github.com/vadimgrn/usbip-win2) |
| **Upstream Implementation** | vadimgrn/usbip-win2 Windows UDE (UdeCx) USB/IP client driver |
| **Latest Verified Version** | `0.9.8.1` |
| **License** | `BSD-2-Clause` |
| **Redistribution Policy** | BSD-2-Clause permissive; VirtRig does not bundle Windows kernel drivers. |
| **Required Privileges** | `administrator` |
| **Driver Signing** | `microsoft-whlk-via-ossign` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Open-source BSD-2-Clause Windows UDE (UdeCx) client attaching USB/IP devices as real Windows USB devices
- Release v.0.9.8.1 ships Microsoft WHLK-signed x64 & ARM64 drivers via OSSign (Secure Boot & HVCI compatible)

## Prerequisites & Installation

**Required Dependencies:**

- `Windows 10/11 (x64 or ARM64)`
- `Official signed USBip installer`

**Installation Guidance:**

> Install official Microsoft WHLK-signed USBip-0.9.8.1-{x64,arm64}.exe from https://github.com/vadimgrn/usbip-win2/releases as Administrator.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check Windows Device Manager for 'USBip 3.X Emulated Host Controller' or usbip.exe on PATH.

**Reproducible Test Procedure:**

```bash
Inspect upstream releases at vadimgrn/usbip-win2
```

**Independent Test Evidence:**

> Verified v.0.9.8.1 release notes (2026-09-27) linking Microsoft Hardware Certification Report (WHLK via OSSign); live Windows 11 Secure Boot bench verification pending.

## Known Limitations

- Requires Administrator privileges to install/uninstall; upstream notes v.0.9.8.1 underwent a large refactor and recommends a Windows restore point
- Not yet independently executed by VirtRig on a live Windows 11 Secure Boot host

## Related Contribution Opportunities

- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [USB Devices](../categories/usb.md)
