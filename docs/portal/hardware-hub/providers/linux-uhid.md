---
description: "Linux /dev/uhid User-Space HID (linux-uhid): PARTIALLY VERIFIED virtual human interface devices (hid) provider for linux (L1, L2, L3, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux /dev/uhid User-Space HID

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** future opt-in Linux HID-POS raw provider (no security-token impersonation)

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-uhid` |
| **Category** | [Human Interface Devices (HID)](../categories/hid.md) (`hid`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `/dev/uhid`, `/dev/hidraw*` |
| **Official Upstream Project** | [https://docs.kernel.org/hid/uhid.html](https://docs.kernel.org/hid/uhid.html) |
| **Upstream Implementation** | Linux kernel /dev/uhid user-space HID driver |
| **Latest Verified Version** | `mainline-linux` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 kernel interface; security policy forbids FIDO2/U2F/security-token impersonation. |
| **Required Privileges** | `root-or-udev-group` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Creates genuine /dev/hidraw* devices with custom HID Report Descriptors visible to unmodified hidapi clients

## Prerequisites & Installation

**Required Dependencies:**

- `Linux kernel CONFIG_UHID`
- `/dev/uhid permissions`

**Installation Guidance:**

> sudo modprobe uhid and configure udev group permissions for /dev/uhid.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only check for /dev/uhid existence and R/W access via `virtrig hardware doctor`.

**Reproducible Test Procedure:**

```bash
ls -l /dev/uhid
```

**Independent Test Evidence:**

> Kernel docs.kernel.org/hid/uhid.html audited.

## Known Limitations

- Linux-only; requires /dev/uhid permissions; must avoid unintended keyboard injection or FIDO2/U2F Usage Page 0xF1D0

## Related Contribution Opportunities

- [Issue #18](https://github.com/WIKKIwk/VirtRig/issues/18) — Expand read-only `virtrig hardware doctor` probes (including `/dev/uhid`)

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [Human Interface Devices (HID)](../categories/hid.md)
