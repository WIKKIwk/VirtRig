---
description: "Shopify Toxiproxy (shopify-toxiproxy): VERIFIED virtual ethernet & virtual networking provider for linux, macos, windows (L1, MIT)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Shopify Toxiproxy

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--verified">VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** complementary Layer-4 TCP chaos proxy

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `shopify-toxiproxy` |
| **Category** | [Ethernet & Virtual Networking](../categories/network.md) (`network`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `VERIFIED` |
| **Supported Operating Systems** | `linux, macos, windows` |
| **Capability Levels** | `L1` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `tcp-proxy` |
| **Official Upstream Project** | [https://github.com/Shopify/toxiproxy](https://github.com/Shopify/toxiproxy) |
| **Upstream Implementation** | Shopify/toxiproxy L4 TCP fault-injection proxy |
| **Latest Verified Version** | `2.13.0` |
| **License** | `MIT` |
| **Redistribution Policy** | Permissive MIT license. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Deterministic seeded TCP latency, bandwidth, slicer, and timeout fault injection in front of existing servers

## Prerequisites & Installation

**Required Dependencies:**

- `toxiproxy-server`
- `toxiproxy-cli`

**Installation Guidance:**

> Install via OS package manager or https://github.com/Shopify/toxiproxy/releases.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('toxiproxy-cli').

**Reproducible Test Procedure:**

```bash
toxiproxy-cli --version
```

**Independent Test Evidence:**

> Upstream v2.13.0 audited; complementary L4 TCP chaos proxy.

## Known Limitations

- Layer-4 proxy only; cannot emulate stateful device protocols or protocol-layer exceptions

## Related Contribution Opportunities

- [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4) — Add synthetic Modbus energy meter YAML device profile
- [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5) — Implement optional localhost HTTP/JSON Control API (`virtrig[api]`)
- [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) — Add declarative YAML profile for a ZPL TCP port-9100 host-status printer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Ethernet & Virtual Networking](../categories/network.md)
