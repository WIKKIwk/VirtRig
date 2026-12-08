---
description: "SerialLoom Windows Virtual COM (via WHLK-signed usbip-win2 + usbser.sys) (win-serialloom): PARTIALLY VERIFIED virtual serial & virtual com ports provider for windows (L1, L2, L3, MIT)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# SerialLoom Windows Virtual COM (via WHLK-signed usbip-win2 + usbser.sys)

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** external user-installed Windows COM pair (attach VirtRig transport.type: serial) or COM<->TCP bridge (VirtRig tcp)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `win-serialloom` |
| **Category** | [Serial & Virtual COM Ports](../categories/serial.md) (`serial`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `windows` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `COMx`, `USB-CDC-ACM`, `COM-to-TCP` |
| **Official Upstream Project** | [https://github.com/RahulP5/SerialLoom](https://github.com/RahulP5/SerialLoom) |
| **Upstream Implementation** | RahulP5/SerialLoom (MIT) + vadimgrn/usbip-win2 (BSD-2-Clause WHLK) + Windows inbox usbser.sys |
| **Latest Verified Version** | `0.5.0 (2026-11-28)` |
| **License** | `MIT` |
| **Redistribution Policy** | MIT (SerialLoom) + BSD-2-Clause (usbip-win2); external user-installed provider only (VirtRig never bundles Windows drivers). |
| **Required Privileges** | `administrator-install-and-rename` |
| **Driver Signing** | `microsoft-whlk-via-usbip-win2-and-inbox-usbser` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Creates genuine Windows 10/11 COMx ports with Secure Boot & HVCI enabled (no Test Signing Mode)
- Appears in Device Manager, SetupAPI, and SERIALCOMM across pyserial, .NET, Node.js, Rust, and Java
- Supports virtual null-modem pairs, COM<->TCP bridges, and CLI automation

## Prerequisites & Installation

**Required Dependencies:**

- `Windows 10/11 x64`
- `SerialLoom installer (bundles WHLK-signed usbip-win2)`

**Installation Guidance:**

> Download SerialLoom_0.5.0_x64-setup.exe from https://github.com/RahulP5/SerialLoom/releases; create a COM pair (e.g., COM20 <-> COM21) or COM<->TCP bridge to VirtRig.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only check for serialloom-cli on PATH and COM ports in HKLM\HARDWARE\DEVICEMAP\SERIALCOMM.

**Reproducible Test Procedure:**

```bash
serialloom-cli pair COM41 COM42 (after external user installation on Windows 10/11 x64)
```

**Independent Test Evidence:**

> Upstream repository, MIT license, v0.5.0 release artifact, and docs/USB_PORTS.md audited directly 2026-12-07; live Windows 11 Secure Boot bench testing remains open.

## Known Limitations

- Young project (created 2026-10-26, x64 installer only, pending dedicated pid.codes PID)
- Inherits Windows inbox usbser.sys quirks: no CTS reporting, no DSR write throttling, no Break/RI propagation, and ReadIntervalTimeout issues (use inter_byte_timeout=None)

## Related Contribution Opportunities

- [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19) — Verify Microsoft-signed Windows 11 virtual COM providers (Secure Boot + HVCI)

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Serial & Virtual COM Ports](../categories/serial.md)
