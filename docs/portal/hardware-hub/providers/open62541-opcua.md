---
description: "open62541 / opcua-asyncio OPC UA Stacks (open62541-opcua): PARTIALLY VERIFIED virtual industrial & laboratory peripherals provider for linux, macos, windows (L1, MPL-2.0 / LGPL-3.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# open62541 / opcua-asyncio OPC UA Stacks

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** external OPC UA server reference (out of VirtRig core scope)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `open62541-opcua` |
| **Category** | [Industrial & Laboratory Peripherals](../categories/industrial.md) (`industrial`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux, macos, windows` |
| **Capability Levels** | `L1` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `opc.tcp` |
| **Official Upstream Project** | [https://github.com/open62541/open62541](https://github.com/open62541/open62541) |
| **Upstream Implementation** | open62541 (C) / FreeOpcUa opcua-asyncio (Python) |
| **Latest Verified Version** | `1.5.10 / 2.2.0` |
| **License** | `MPL-2.0 / LGPL-3.0` |
| **Redistribution Policy** | MPL-2.0 (open62541) / LGPL-3.0 (opcua-asyncio); keep outside VirtRig core. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Complete OPC UA TCP server/client implementations for industrial PLC/SCADA testing

## Prerequisites & Installation

**Required Dependencies:**

- `open62541 or asyncua`

**Installation Guidance:**

> Install externally via OS package manager or pip install asyncua.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> External reference only.

**Reproducible Test Procedure:**

```bash
Inspect open62541/open62541 or FreeOpcUa/opcua-asyncio examples
```

**Independent Test Evidence:**

> Upstream v1.5.10 / v2.2.0 audited.

## Known Limitations

- Large protocol surface and copyleft/weak-copyleft licenses; keep outside VirtRig's minimal core

## Related Contribution Opportunities

- [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4) — Add synthetic Modbus energy meter YAML device profile
- [Issue #7](https://github.com/WIKKIwk/VirtRig/issues/7) — Add SCPI-1999 / IEEE 488.2 virtual instrument protocol adapter plugin
- [Issue #10](https://github.com/WIKKIwk/VirtRig/issues/10) — Add declarative YAML profile for an RS-232 / TCP barcode scanner
- [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) — Add declarative YAML profile for a ZPL TCP port-9100 host-status printer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Industrial & Laboratory Peripherals](../categories/industrial.md)
