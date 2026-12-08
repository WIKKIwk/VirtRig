---
description: "python-can Library (python-can): VERIFIED virtual can bus & socketcan provider for linux, macos, windows (L1, L2, LGPL-3.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# python-can Library

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--verified">VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** independent CAN test client (LGPL-3.0, not a core dependency)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `python-can` |
| **Category** | [CAN Bus & SocketCAN](../categories/can.md) (`can`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `VERIFIED` |
| **Supported Operating Systems** | `linux, macos, windows` |
| **Capability Levels** | `L1, L2` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `socketcan`, `virtual`, `udp_multicast` |
| **Official Upstream Project** | [https://github.com/hardbyte/python-can](https://github.com/hardbyte/python-can) |
| **Upstream Implementation** | hardbyte/python-can |
| **Latest Verified Version** | `4.6.1` |
| **License** | `LGPL-3.0` |
| **Redistribution Policy** | LGPL-3.0 weak copyleft; use strictly as independent external test client, never a VirtRig core dependency. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Cross-platform CAN client supporting Linux socketcan (vcan0), in-process virtual, and udp_multicast buses

## Prerequisites & Installation

**Required Dependencies:**

- `python-can (PyPI, LGPL-3.0)`

**Installation Guidance:**

> pip install python-can (in independent client test environment).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check Python importability of `can` in client environment.

**Reproducible Test Procedure:**

```bash
python -c 'import can'
```

**Independent Test Evidence:**

> Upstream v4.6.1 socketcan.py & constants.py audited and verified live on Linux vcan0 in CI Run #47833091933 (PYTHON_CAN_VCAN_BIND_OK).

## Known Limitations

- LGPL-3.0 license; virtual/udp_multicast modes are library-level rather than OS-level CAN interfaces

## Related Contribution Opportunities

- [Issue #14](https://github.com/WIKKIwk/VirtRig/issues/14) — Add live Linux SocketCAN CAN FD (64-byte) and `vxcan` interoperability tests
- [Issue #15](https://github.com/WIKKIwk/VirtRig/issues/15) — Add virtual CAN ECU profile and `cantools` DBC integration example over `vcan0`
- [Issue #16](https://github.com/WIKKIwk/VirtRig/issues/16) — Add zero-dependency `candump -l` CAN log capture importer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [CAN Bus & SocketCAN](../categories/can.md)
