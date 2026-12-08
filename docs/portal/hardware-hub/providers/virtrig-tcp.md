---
description: "VirtRig AsyncioTcpTransport (virtrig-tcp): VERIFIED virtual ethernet & virtual networking provider for linux, macos, windows (L1, Apache-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# VirtRig AsyncioTcpTransport

<span class="vr-badge vr-badge--verified">Implemented & Independently Verified</span> <span class="vr-badge vr-badge--verified">VERIFIED</span>

!!! tip "Integration Boundary"
    **VirtRig Integration:** built-in (transport.type: tcp)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `virtrig-tcp` |
| **Category** | [Ethernet & Virtual Networking](../categories/network.md) (`network`) |
| **Maturity Classification** | Implemented & Independently Verified |
| **Verification Status** | `VERIFIED` |
| **Supported Operating Systems** | `linux, macos, windows` |
| **Capability Levels** | `L1` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `tcp-loopback`, `127.0.0.1` |
| **Official Upstream Project** | [https://github.com/WIKKIwk/VirtRig](https://github.com/WIKKIwk/VirtRig) |
| **Upstream Implementation** | Python stdlib asyncio TCP server (virtrig.transport.tcp) |
| **Latest Verified Version** | `0.6.0` |
| **License** | `Apache-2.0` |
| **Redistribution Policy** | Permissive Apache-2.0; freely redistributable with attribution. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Real OS loopback TCP sockets across Linux, macOS, and Windows
- Ephemeral port: 0 binding and true OS-level connection_refused recovery
- Verified with Python pymodbus, C libmodbus, Node.js modbus-serial, Go simonvetter/modbus, Rust tokio-modbus

## Prerequisites & Installation

**Required Dependencies:**

- `python>=3.11 (stdlib asyncio)`

**Installation Guidance:**

> pip install virtrig

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Live ephemeral loopback bind check on 127.0.0.1:0 via `virtrig hardware doctor`.

**Reproducible Test Procedure:**

```bash
virtrig init generic_tcp -o s.yaml && virtrig run s.yaml --duration 0.5
```

**Independent Test Evidence:**

> Verified on Linux/macOS/Windows CI against Python pymodbus, C libmodbus 3.1.11, Node.js modbus-serial 8.0.25, Go simonvetter/modbus v1.6.4, Rust tokio-modbus 0.17.0, and 60m soaks.

## Known Limitations

- Application-level TCP stream simulation; does not create virtual NICs or L2/L3 network namespaces

## Related Contribution Opportunities

- [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4) — Add synthetic Modbus energy meter YAML device profile
- [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5) — Implement optional localhost HTTP/JSON Control API (`virtrig[api]`)
- [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) — Add declarative YAML profile for a ZPL TCP port-9100 host-status printer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Ethernet & Virtual Networking](../categories/network.md)
