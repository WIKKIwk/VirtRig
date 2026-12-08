---
description: "Microsoft VirtualSerial2 (UMDF2 Sample) (win-virtualserial2): PARTIALLY VERIFIED virtual serial & virtual com ports provider for windows (L1, L2, MS-PL)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Microsoft VirtualSerial2 (UMDF2 Sample)

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** architectural reference only (source-only sample, no pre-signed binaries)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `win-virtualserial2` |
| **Category** | [Serial & Virtual COM Ports](../categories/serial.md) (`serial`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `windows` |
| **Capability Levels** | `L1, L2` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `COMx`, `UMDF2` |
| **Official Upstream Project** | [https://github.com/microsoft/Windows-driver-samples](https://github.com/microsoft/Windows-driver-samples) |
| **Upstream Implementation** | Microsoft Windows-driver-samples serial/VirtualSerial2 (UMDF 2) |
| **Latest Verified Version** | `main (2026-12-03)` |
| **License** | `MS-PL` |
| **Redistribution Policy** | MS-PL source sample; Microsoft provides no pre-signed binaries for redistribution. |
| **Required Privileges** | `administrator` |
| **Driver Signing** | `ev-and-whql-required` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- User-Mode Driver Framework 2 virtual COM driver sample avoiding kernel BSODs

## Prerequisites & Installation

**Required Dependencies:**

- `Visual Studio`
- `Windows Driver Kit (WDK)`
- `EV certificate + Partner Center signing`

**Installation Guidance:**

> Reference source only: clone microsoft/Windows-driver-samples, compile with WDK, and sign via Microsoft Partner Center.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Documented architectural reference only (no automated host probe).

**Reproducible Test Procedure:**

```bash
Inspect serial/VirtualSerial2 in microsoft/Windows-driver-samples
```

**Independent Test Evidence:**

> Official Microsoft Learn documentation and Windows-driver-samples source inspected 2026-12-07.

## Known Limitations

- Microsoft provides source code only; requires WDK compilation and EV + WHQL attestation signing for Windows 11

## Related Contribution Opportunities

- [Issue #3](https://github.com/WIKKIwk/VirtRig/issues/3) — Add `virtrig init modbus_rtu` starter YAML profile template
- [Issue #6](https://github.com/WIKKIwk/VirtRig/issues/6) — Add zero-dependency `socat -v -x` hexadecimal capture importer
- [Issue #10](https://github.com/WIKKIwk/VirtRig/issues/10) — Add declarative YAML profile for an RS-232 / TCP barcode scanner
- [Issue #17](https://github.com/WIKKIwk/VirtRig/issues/17) — Add independent C++ / Qt (`QSerialPort`) transparent serial client example
- [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19) — Verify Microsoft-signed Windows 11 virtual COM providers (Secure Boot + HVCI)
- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Serial & Virtual COM Ports](../categories/serial.md)
