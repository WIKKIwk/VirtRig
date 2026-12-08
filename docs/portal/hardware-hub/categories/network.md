---
description: "Compare 4 audited ethernet & virtual networking virtualization providers in VirtRig's Hardware Hub: Local loopback TCP endpoints, Linux network namespaces / veth topologies, Layer-4 fault proxies, and container lab orchestration."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Ethernet & Virtual Networking

Local loopback TCP endpoints, Linux network namespaces / veth topologies, Layer-4 fault proxies, and container lab orchestration.

**Cataloged providers in `network`:** `4`

| Provider | Operating Systems | Levels | Verification | Maturity | Privileges |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [VirtRig AsyncioTcpTransport](../providers/virtrig-tcp.md) (`virtrig-tcp`) | `linux, macos, windows` | `L1` | `VERIFIED` | Implemented & Independently Verified | `unprivileged` |
| [Linux Network Namespaces, veth & tc netem](../providers/linux-netns-veth.md) (`linux-netns-veth`) | `linux` | `L1, L2` | `PARTIALLY VERIFIED` | External Provider Integration | `cap_net_admin-or-userns` |
| [Shopify Toxiproxy](../providers/shopify-toxiproxy.md) (`shopify-toxiproxy`) | `linux, macos, windows` | `L1` | `VERIFIED` | External Provider Integration | `unprivileged` |
| [Containerlab Network Topology Orchestrator](../providers/srl-containerlab.md) (`srl-containerlab`) | `linux` | `L1, L2` | `PARTIALLY VERIFIED` | External Provider Integration | `container-runtime` |

## Related Open Community Issues

- [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4) — Add synthetic Modbus energy meter YAML device profile
- [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5) — Implement optional localhost HTTP/JSON Control API (`virtrig[api]`)
- [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) — Add declarative YAML profile for a ZPL TCP port-9100 host-status printer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [How to Add a Provider](../../contributing/hardware-hub.md)
