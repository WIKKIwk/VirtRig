---
description: "Compare 4 audited can bus & socketcan virtualization providers in VirtRig's Hardware Hub: Linux SocketCAN (AF_CAN), mainline vcan/vxcan virtual interfaces, can-utils CLI verifiers, and python-can interoperability."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# CAN Bus & SocketCAN

Linux SocketCAN (AF_CAN), mainline vcan/vxcan virtual interfaces, can-utils CLI verifiers, and python-can interoperability.

**Cataloged providers in `can`:** `4`

| Provider | Operating Systems | Levels | Verification | Maturity | Privileges |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [VirtRig SocketCanTransport (Linux AF_CAN)](../providers/virtrig-socketcan.md) (`virtrig-socketcan`) | `linux` | `L1, L2` | `VERIFIED` | Implemented & Independently Verified | `unprivileged-use (user creates vcan0 with CAP_NET_ADMIN once)` |
| [Linux SocketCAN vcan / vxcan](../providers/linux-vcan.md) (`linux-vcan`) | `linux` | `L1, L2` | `VERIFIED` | External Provider Integration | `cap_net_admin-setup-unprivileged-use` |
| [Linux can-utils (candump / cansend / cangen)](../providers/linux-can-utils.md) (`linux-can-utils`) | `linux` | `L1, L2` | `VERIFIED` | External Provider Integration | `unprivileged` |
| [python-can Library](../providers/python-can.md) (`python-can`) | `linux, macos, windows` | `L1, L2` | `VERIFIED` | External Provider Integration | `unprivileged` |

## Related Open Community Issues

- [Issue #14](https://github.com/WIKKIwk/VirtRig/issues/14) — Add live Linux SocketCAN CAN FD (64-byte) and `vxcan` interoperability tests
- [Issue #15](https://github.com/WIKKIwk/VirtRig/issues/15) — Add virtual CAN ECU profile and `cantools` DBC integration example over `vcan0`
- [Issue #16](https://github.com/WIKKIwk/VirtRig/issues/16) — Add zero-dependency `candump -l` CAN log capture importer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [How to Add a Provider](../../contributing/hardware-hub.md)
