---
description: "Linux Network Namespaces, veth & tc netem (linux-netns-veth): PARTIALLY VERIFIED virtual ethernet & virtual networking provider for linux (L1, L2, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux Network Namespaces, veth & tc netem

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** external OS-level topology and packet-loss layer

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-netns-veth` |
| **Category** | [Ethernet & Virtual Networking](../categories/network.md) (`network`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `netns`, `veth`, `tun-tap`, `tc-netem` |
| **Official Upstream Project** | [https://docs.kernel.org/networking/](https://docs.kernel.org/networking/) |
| **Upstream Implementation** | Linux kernel network namespaces, veth, and tc netem (iproute2) |
| **Latest Verified Version** | `mainline-linux` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 kernel & iproute2; external OS orchestration only. |
| **Required Privileges** | `cap_net_admin-or-userns` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Distinct virtual NICs, virtual IPs, routing tables, and kernel-level packet loss/reordering
- Unprivileged isolated namespaces possible via unshare --user --map-root-user --net

## Prerequisites & Installation

**Required Dependencies:**

- `iproute2 (ip, tc)`

**Installation Guidance:**

> Preinstalled on standard Linux distributions (iproute2).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('ip') and kernel namespace support.

**Reproducible Test Procedure:**

```bash
ip -V
```

**Independent Test Evidence:**

> Mainline Linux networking docs audited.

## Known Limitations

- Linux-only; host-wide namespace changes require CAP_NET_ADMIN

## Related Contribution Opportunities

- [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4) — Add synthetic Modbus energy meter YAML device profile
- [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5) — Implement optional localhost HTTP/JSON Control API (`virtrig[api]`)
- [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) — Add declarative YAML profile for a ZPL TCP port-9100 host-status printer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Ethernet & Virtual Networking](../categories/network.md)
