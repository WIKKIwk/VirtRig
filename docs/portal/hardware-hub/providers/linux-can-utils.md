---
description: "Linux can-utils (candump / cansend / cangen) (linux-can-utils): VERIFIED virtual can bus & socketcan provider for linux (L1, L2, GPL-2.0 / BSD-3-Clause)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux can-utils (candump / cansend / cangen)

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--verified">VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** independent external CLI verifier for VirtRig SocketCanTransport

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-can-utils` |
| **Category** | [CAN Bus & SocketCAN](../categories/can.md) (`can`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `AF_CAN`, `vcan0`, `can0` |
| **Official Upstream Project** | [https://github.com/linux-can/can-utils](https://github.com/linux-can/can-utils) |
| **Upstream Implementation** | linux-can/can-utils |
| **Latest Verified Version** | `2025.01` |
| **License** | `GPL-2.0 / BSD-3-Clause` |
| **Redistribution Policy** | Mixed GPL-2.0 / BSD-3-Clause; external CLI utilities only. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Sends, dumps, replays, and generates Classical CAN and CAN FD frames on vcan0

## Prerequisites & Installation

**Required Dependencies:**

- `can-utils package (Linux)`

**Installation Guidance:**

> sudo apt install can-utils

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('cansend') via `virtrig hardware doctor` (reports 'installed').

**Reproducible Test Procedure:**

```bash
cansend vcan0 123#DEADBEEF
```

**Independent Test Evidence:**

> Verified live on Linux vcan0 in CI Run #47833091933 (CAN_UTILS_VCAN_OK against VirtRig SocketCanTransport).

## Known Limitations

- Linux-only external CLI utilities

## Related Contribution Opportunities

- [Issue #14](https://github.com/WIKKIwk/VirtRig/issues/14) — Add live SocketCAN CAN FD & `vxcan` tests
- [Issue #16](https://github.com/WIKKIwk/VirtRig/issues/16) — Add zero-dependency `candump -l` capture importer
- [Issue #18](https://github.com/WIKKIwk/VirtRig/issues/18) — Add `can-utils` detection probe to `virtrig hardware doctor`

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [CAN Bus & SocketCAN](../categories/can.md)
