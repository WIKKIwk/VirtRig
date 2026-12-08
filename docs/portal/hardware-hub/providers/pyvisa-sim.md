---
description: "PyVISA-sim In-Process SCPI Backend (pyvisa-sim): PARTIALLY VERIFIED virtual industrial & laboratory peripherals provider for linux, macos, windows (None (N/A), MIT)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# PyVISA-sim In-Process SCPI Backend

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** complementary in-process Python SCPI mock (real TCP/PTY SCPI adapter open in Issue #7)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `pyvisa-sim` |
| **Category** | [Industrial & Laboratory Peripherals](../categories/industrial.md) (`industrial`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux, macos, windows` |
| **Capability Levels** | `None (N/A)` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `pyvisa-@sim` |
| **Official Upstream Project** | [https://github.com/pyvisa/pyvisa-sim](https://github.com/pyvisa/pyvisa-sim) |
| **Upstream Implementation** | pyvisa/pyvisa-sim in-process VISA backend |
| **Latest Verified Version** | `0.7.0` |
| **License** | `MIT` |
| **Redistribution Policy** | Permissive MIT. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Declarative YAML SCPI command simulation for Python PyVISA applications

## Prerequisites & Installation

**Required Dependencies:**

- `pyvisa`
- `pyvisa-sim`

**Installation Guidance:**

> pip install pyvisa pyvisa-sim

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check Python importability of `pyvisa_sim`.

**Reproducible Test Procedure:**

```bash
python -c 'import pyvisa_sim'
```

**Independent Test Evidence:**

> Upstream v0.7.0 audited; in-process Python only (real TCP/PTY SCPI adapter open in Issue #7).

## Known Limitations

- In-process Python only; cannot serve real TCP port 5025 or PTY connections to external apps

## Related Contribution Opportunities

- [Issue #7](https://github.com/WIKKIwk/VirtRig/issues/7) — Add SCPI-1999 / IEEE 488.2 virtual instrument protocol adapter plugin

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Industrial & Laboratory Peripherals](../categories/industrial.md)
