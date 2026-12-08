---
description: "Linux SocketCAN vcan / vxcan (linux-vcan): VERIFIED virtual can bus & socketcan provider for linux (L1, L2, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux SocketCAN vcan / vxcan

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--verified">VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** built-in transport (transport.type: socketcan attaches unprivileged to user-configured vcan0)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-vcan` |
| **Category** | [CAN Bus & SocketCAN](../categories/can.md) (`can`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `AF_CAN`, `vcan0`, `vxcan` |
| **Official Upstream Project** | [https://docs.kernel.org/networking/can.html](https://docs.kernel.org/networking/can.html) |
| **Upstream Implementation** | Linux kernel mainline SocketCAN vcan / vxcan drivers |
| **Latest Verified Version** | `mainline-linux` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 kernel subsystem; user-space AF_CAN socket usage has zero copyleft propagation. |
| **Required Privileges** | `cap_net_admin-setup-unprivileged-use` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Genuine OS SocketCAN interfaces supporting CAN 2.0 and CAN FD transparently for C/Rust/Go/Python clients
- Completely unprivileged once vcan0 is created by the developer or CI job

## Prerequisites & Installation

**Required Dependencies:**

- `Linux kernel vcan/vxcan module`
- `iproute2`

**Installation Guidance:**

> sudo modprobe vcan && sudo ip link add dev vcan0 type vcan && sudo ip link set up vcan0

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only /sys/class/net/*/type == 280 + IFF_UP + non-mutating AF_CAN bind probe via `virtrig hardware doctor`.

**Reproducible Test Procedure:**

```bash
ip -details link show type vcan
```

**Independent Test Evidence:**

> Verified live on Linux 7.0.0 vcan0 (mtu=2060) in CI Run #47833091933 with VirtRig SocketCanTransport, can-utils (cansend/candump), and python-can 4.6.1.

## Known Limitations

- Linux-only; does not emulate physical CAN bus electrical voltage levels or transceiver bus-off silicon

## Related Contribution Opportunities

- [Issue #14](https://github.com/WIKKIwk/VirtRig/issues/14) — Add live Linux SocketCAN CAN FD (64-byte) and `vxcan` interoperability tests
- [Issue #15](https://github.com/WIKKIwk/VirtRig/issues/15) — Add virtual CAN ECU profile and `cantools` DBC integration example over `vcan0`
- [Issue #16](https://github.com/WIKKIwk/VirtRig/issues/16) — Add zero-dependency `candump -l` CAN log capture importer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [CAN Bus & SocketCAN](../categories/can.md)
