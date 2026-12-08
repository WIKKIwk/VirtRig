---
description: "ser2net RFC 2217 Serial-over-TCP Daemon (ser2net-rfc2217): PARTIALLY VERIFIED virtual serial & virtual com ports provider for linux, macos (L1, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# ser2net RFC 2217 Serial-over-TCP Daemon

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** external localhost-only composition with VirtRig pty

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `ser2net-rfc2217` |
| **Category** | [Serial & Virtual COM Ports](../categories/serial.md) (`serial`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux, macos` |
| **Capability Levels** | `L1` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `rfc2217://`, `tcp` |
| **Official Upstream Project** | [https://github.com/cminyard/ser2net](https://github.com/cminyard/ser2net) |
| **Upstream Implementation** | cminyard/ser2net RFC 2217 daemon |
| **Latest Verified Version** | `4.6.9` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0; external localhost-only composition only. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Exposes a VirtRig POSIX PTY symlink over IETF RFC 2217 Telnet Com Port Control

## Prerequisites & Installation

**Required Dependencies:**

- `ser2net`
- `libgensio`

**Installation Guidance:**

> Install via OS package manager (e.g., apt install ser2net) and bind strictly to 127.0.0.1.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('ser2net') (reports 'installed', not operationally verified).

**Reproducible Test Procedure:**

```bash
ser2net -v
```

**Independent Test Evidence:**

> Upstream v4.6.9 audited; RFC 2217 cleartext security constraints documented in docs/research/VERIFIED_SOLUTIONS.md.

## Known Limitations

- Cleartext Telnet/TCP with no built-in TLS or authentication (bind 127.0.0.1 only)
- Does not create native Windows COMx ports

## Related Contribution Opportunities

- [Issue #3](https://github.com/WIKKIwk/VirtRig/issues/3) — Add `virtrig init modbus_rtu` starter YAML profile template
- [Issue #6](https://github.com/WIKKIwk/VirtRig/issues/6) — Add zero-dependency `socat -v -x` hexadecimal capture importer
- [Issue #10](https://github.com/WIKKIwk/VirtRig/issues/10) — Add declarative YAML profile for an RS-232 / TCP barcode scanner
- [Issue #17](https://github.com/WIKKIwk/VirtRig/issues/17) — Add independent C++ / Qt (`QSerialPort`) transparent serial client example
- [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19) — Verify Microsoft-signed Windows 11 virtual COM providers (Secure Boot + HVCI)
- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Serial & Virtual COM Ports](../categories/serial.md)
