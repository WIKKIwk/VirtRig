---
description: "PWG ippsample (ippeveprinter) Virtual IPP Printer (pwg-ippsample): PARTIALLY VERIFIED virtual industrial & laboratory peripherals provider for linux, macos, windows (L1, L2, L3, Apache-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# PWG ippsample (ippeveprinter) Virtual IPP Printer

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** recommended external Apache-2.0 virtual IPP printer

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `pwg-ippsample` |
| **Category** | [Industrial & Laboratory Peripherals](../categories/industrial.md) (`industrial`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux, macos, windows` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `ipp`, `mdns`, `airprint` |
| **Official Upstream Project** | [https://github.com/istopwg/ippsample](https://github.com/istopwg/ippsample) |
| **Upstream Implementation** | istopwg/ippsample (ippeveprinter) |
| **Latest Verified Version** | `2026.04` |
| **License** | `Apache-2.0` |
| **Redistribution Policy** | Permissive Apache-2.0. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Runs an OS-discoverable IPP Everywhere virtual printer compatible with CUPS, macOS, and Windows

## Prerequisites & Installation

**Required Dependencies:**

- `ippeveprinter binary`

**Installation Guidance:**

> Build or install from https://github.com/istopwg/ippsample.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('ippeveprinter').

**Reproducible Test Procedure:**

```bash
ippeveprinter --version
```

**Independent Test Evidence:**

> Upstream v2026.04 audited.

## Known Limitations

- Separate native C tool; VirtRig handles raw port-9100/serial thermal label printers directly via generic_tcp

## Related Contribution Opportunities

- [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4) — Add synthetic Modbus energy meter YAML device profile
- [Issue #7](https://github.com/WIKKIwk/VirtRig/issues/7) — Add SCPI-1999 / IEEE 488.2 virtual instrument protocol adapter plugin
- [Issue #10](https://github.com/WIKKIwk/VirtRig/issues/10) — Add declarative YAML profile for an RS-232 / TCP barcode scanner
- [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) — Add declarative YAML profile for a ZPL TCP port-9100 host-status printer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Industrial & Laboratory Peripherals](../categories/industrial.md)
