---
description: "com0com Windows Null-Modem Emulator (win-com0com): UNSUPPORTED virtual serial & virtual com ports provider for windows (None (N/A), GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# com0com Windows Null-Modem Emulator

<span class="vr-badge vr-badge--unsupported">Unsupported / Not Applicable</span> <span class="vr-badge vr-badge--unsupported">UNSUPPORTED</span>

!!! danger "Integration Boundary"
    **VirtRig Integration:** not bundled (use modbus_rtu over tcp or Linux/WSL instead)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `win-com0com` |
| **Category** | [Serial & Virtual COM Ports](../categories/serial.md) (`serial`) |
| **Maturity Classification** | Unsupported / Not Applicable |
| **Verification Status** | `UNSUPPORTED` |
| **Supported Operating Systems** | `windows` |
| **Capability Levels** | `None (N/A)` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `COMx`, `CNCA/CNCB` |
| **Official Upstream Project** | [https://sourceforge.net/projects/com0com/](https://sourceforge.net/projects/com0com/) |
| **Upstream Implementation** | SourceForge com0com kernel-mode null-modem driver (v3.0.0.0) |
| **Latest Verified Version** | `3.0.0.0` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0; incompatible with Apache-2.0 bundling and blocked by Windows 11 Secure Boot/HVCI. |
| **Required Privileges** | `administrator` |
| **Driver Signing** | `whql-required-missing` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Legacy kernel-mode virtual COM port pairs on Windows

## Prerequisites & Installation

**Required Dependencies:**

- `Windows kernel driver installer`

**Installation Guidance:**

> Unsupported under VirtRig security policy (do not disable Secure Boot or enable Test Signing Mode).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Documented unsupported platform boundary on Windows 10/11 Secure Boot/HVCI.

**Reproducible Test Procedure:**

```bash
Not supported under VirtRig security policy (do not disable Secure Boot)
```

**Independent Test Evidence:**

> Upstream SourceForge & GitHub forks (tanvir-ahmed-m4, paulakg4, vovsoft) audited 2026-12-07: no modern Microsoft WHQL/HVCI-compliant signed release exists; triggers Device Manager Code 52.

## Known Limitations

- Blocked by Windows 10/11 Driver Signature Enforcement / Secure Boot (Code 52) without modern WHQL signatures
- GPL-2.0 license incompatible with Apache-2.0 bundling

## Related Contribution Opportunities

- [Issue #3](https://github.com/WIKKIwk/VirtRig/issues/3) — Add `virtrig init modbus_rtu` starter YAML profile template
- [Issue #6](https://github.com/WIKKIwk/VirtRig/issues/6) — Add zero-dependency `socat -v -x` hexadecimal capture importer
- [Issue #10](https://github.com/WIKKIwk/VirtRig/issues/10) — Add declarative YAML profile for an RS-232 / TCP barcode scanner
- [Issue #17](https://github.com/WIKKIwk/VirtRig/issues/17) — Add independent C++ / Qt (`QSerialPort`) transparent serial client example
- [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19) — Verify Microsoft-signed Windows 11 virtual COM providers (Secure Boot + HVCI)
- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Serial & Virtual COM Ports](../categories/serial.md)
