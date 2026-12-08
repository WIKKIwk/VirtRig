---
description: "Containerlab Network Topology Orchestrator (srl-containerlab): PARTIALLY VERIFIED virtual ethernet & virtual networking provider for linux (L1, L2, BSD-3-Clause)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Containerlab Network Topology Orchestrator

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** external orchestrator for multi-container VirtRig topologies

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `srl-containerlab` |
| **Category** | [Ethernet & Virtual Networking](../categories/network.md) (`network`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `veth`, `docker-containers` |
| **Official Upstream Project** | [https://github.com/srl-labs/containerlab](https://github.com/srl-labs/containerlab) |
| **Upstream Implementation** | srl-labs/containerlab container topology orchestrator |
| **Latest Verified Version** | `0.83.0` |
| **License** | `BSD-3-Clause` |
| **Redistribution Policy** | Permissive BSD-3-Clause. |
| **Required Privileges** | `container-runtime` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Wires containerized VirtRig instances onto separate virtual Ethernet interfaces and IP subnets

## Prerequisites & Installation

**Required Dependencies:**

- `Docker or Podman`
- `containerlab`

**Installation Guidance:**

> Install from https://containerlab.dev/install/.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('containerlab').

**Reproducible Test Procedure:**

```bash
containerlab version
```

**Independent Test Evidence:**

> Upstream v0.83.0 audited.

## Known Limitations

- Requires Linux container runtime (or VM on macOS/WSL2 on Windows)

## Related Contribution Opportunities

- [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4) — Add synthetic Modbus energy meter YAML device profile
- [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5) — Implement optional localhost HTTP/JSON Control API (`virtrig[api]`)
- [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) — Add declarative YAML profile for a ZPL TCP port-9100 host-status printer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Ethernet & Virtual Networking](../categories/network.md)
