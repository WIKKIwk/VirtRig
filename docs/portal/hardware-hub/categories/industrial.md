---
description: "Compare 3 audited industrial & laboratory peripherals virtualization providers in VirtRig's Hardware Hub: Virtual IPP printers (PWG ippsample), SCPI instrument tooling, and OPC UA server references."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Industrial & Laboratory Peripherals

Virtual IPP printers (PWG ippsample), SCPI instrument tooling, and OPC UA server references.

**Cataloged providers in `industrial`:** `3`

| Provider | Operating Systems | Levels | Verification | Maturity | Privileges |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [PWG ippsample (ippeveprinter) Virtual IPP Printer](../providers/pwg-ippsample.md) (`pwg-ippsample`) | `linux, macos, windows` | `L1, L2, L3` | `PARTIALLY VERIFIED` | External Provider Integration | `unprivileged` |
| [PyVISA-sim In-Process SCPI Backend](../providers/pyvisa-sim.md) (`pyvisa-sim`) | `linux, macos, windows` | `—` | `PARTIALLY VERIFIED` | External Provider Integration | `unprivileged` |
| [open62541 / opcua-asyncio OPC UA Stacks](../providers/open62541-opcua.md) (`open62541-opcua`) | `linux, macos, windows` | `L1` | `PARTIALLY VERIFIED` | Research-Only Capability | `unprivileged` |

## Related Open Community Issues

- [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4) — Add synthetic Modbus energy meter YAML device profile
- [Issue #7](https://github.com/WIKKIwk/VirtRig/issues/7) — Add SCPI-1999 / IEEE 488.2 virtual instrument protocol adapter plugin
- [Issue #10](https://github.com/WIKKIwk/VirtRig/issues/10) — Add declarative YAML profile for an RS-232 / TCP barcode scanner
- [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) — Add declarative YAML profile for a ZPL TCP port-9100 host-status printer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [How to Add a Provider](../../contributing/hardware-hub.md)
