---
description: "VirtRig SocketCanTransport (Linux AF_CAN) (virtrig-socketcan): VERIFIED virtual can bus & socketcan provider for linux (L1, L2, Apache-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# VirtRig SocketCanTransport (Linux AF_CAN)

<span class="vr-badge vr-badge--verified">Implemented & Independently Verified</span> <span class="vr-badge vr-badge--verified">VERIFIED</span>

!!! tip "Integration Boundary"
    **VirtRig Integration:** built-in (transport.type: socketcan)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `virtrig-socketcan` |
| **Category** | [CAN Bus & SocketCAN](../categories/can.md) (`can`) |
| **Maturity Classification** | Implemented & Independently Verified |
| **Verification Status** | `VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `AF_CAN`, `vcan0`, `vxcan0` |
| **Official Upstream Project** | [https://github.com/WIKKIwk/VirtRig](https://github.com/WIKKIwk/VirtRig) |
| **Upstream Implementation** | Python stdlib socket.AF_CAN / CAN_RAW (virtrig.transport.socketcan) |
| **Latest Verified Version** | `0.6.0` |
| **License** | `Apache-2.0` |
| **Redistribution Policy** | Permissive Apache-2.0 / PSF-2.0; zero external runtime dependencies. |
| **Required Privileges** | `unprivileged-use (user creates vcan0 with CAP_NET_ADMIN once)` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Preserves discrete 16-byte Classical CAN and 72-byte CAN FD frames with optional kernel CAN_RAW_FILTER
- Refuses non-virtual physical CAN adapters (can0) by default unless allow_physical=true
- Never executes modprobe, ip link, or privilege escalation

## Prerequisites & Installation

**Required Dependencies:**

- `python>=3.11 (stdlib socket.AF_CAN)`
- `user-configured Linux vcan/vxcan interface`

**Installation Guidance:**

> Built into VirtRig; create vcan0 first (`sudo modprobe vcan && sudo ip link add dev vcan0 type vcan && sudo ip link set up vcan0`).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only /sys/class/net/*/type == 280 + virtual check + IFF_UP + live non-mutating AF_CAN socket bind probe.

**Reproducible Test Procedure:**

```bash
uv run pytest tests/test_socketcan_transport.py -v
```

**Independent Test Evidence:**

> Verified live on Linux 7.0.0 vcan0 (Run #47833091933): virtrig hardware doctor reported verified_in_environment, tests/test_socketcan_transport.py passed 6/6, can-utils (cansend/candump) passed CAN_UTILS_VCAN_OK, and python-can 4.6.1 passed bind check.

## Known Limitations

- Linux-only (macOS and Windows lack native AF_CAN)
- Simulates CAN frames only, not electrical bus voltages, bit timing, or transceiver bus-off silicon

## Related Contribution Opportunities

- [Issue #14](https://github.com/WIKKIwk/VirtRig/issues/14) — Add live Linux SocketCAN CAN FD (64-byte) and `vxcan` interoperability tests
- [Issue #15](https://github.com/WIKKIwk/VirtRig/issues/15) — Add virtual CAN ECU profile and `cantools` DBC integration example
- [Issue #16](https://github.com/WIKKIwk/VirtRig/issues/16) — Add zero-dependency `candump -l` CAN log capture importer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [CAN Bus & SocketCAN](../categories/can.md)
