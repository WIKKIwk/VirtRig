---
description: "socat Virtual PTY Relay (socat-pty): VERIFIED virtual serial & virtual com ports provider for linux, macos (L1, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# socat Virtual PTY Relay

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--verified">VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** optional external CLI (capture importer tracked in Issue #6)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `socat-pty` |
| **Category** | [Serial & Virtual COM Ports](../categories/serial.md) (`serial`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `VERIFIED` |
| **Supported Operating Systems** | `linux, macos` |
| **Capability Levels** | `L1` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `posix-pty` |
| **Official Upstream Project** | [http://www.dest-unreach.org/socat/](http://www.dest-unreach.org/socat/) |
| **Upstream Implementation** | dest-unreach.org socat CLI |
| **Latest Verified Version** | `1.8.1.3` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 copyleft; external CLI invocation only, do not embed in Apache-2.0 core. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Creates passive paired POSIX PTY endpoints and relays TCP/serial streams
- Useful for bridging external simulators or capturing authorized hex dumps (-v -x)

## Prerequisites & Installation

**Required Dependencies:**

- `socat system binary`

**Installation Guidance:**

> apt install socat (Linux) or brew install socat (macOS)

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('socat') (reports 'installed', not operationally verified).

**Reproducible Test Procedure:**

```bash
socat -V
```

**Independent Test Evidence:**

> Upstream v1.8.1.3 audited; widely used external POSIX PTY pair utility.

## Known Limitations

- GPL-2.0 CLI tool only (not embedded in Apache-2.0 VirtRig core)
- No protocol state or fault injection on its own

## Related Contribution Opportunities

- [Issue #6](https://github.com/WIKKIwk/VirtRig/issues/6) — Add zero-dependency `socat -v -x` hexadecimal capture importer

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Serial & Virtual COM Ports](../categories/serial.md)
