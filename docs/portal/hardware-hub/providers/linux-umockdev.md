---
description: "umockdev Userspace Device Mocking (linux-umockdev): PARTIALLY VERIFIED virtual usb devices provider for linux (None (N/A), LGPL-2.1)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# umockdev Userspace Device Mocking

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** complementary Linux unit-testing mock

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-umockdev` |
| **Category** | [USB Devices](../categories/usb.md) (`usb`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `None (N/A)` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `sysfs-mock`, `udev-mock`, `ld-preload` |
| **Official Upstream Project** | [https://github.com/martinpitt/umockdev](https://github.com/martinpitt/umockdev) |
| **Upstream Implementation** | martinpitt/umockdev LD_PRELOAD mocking toolkit |
| **Latest Verified Version** | `0.20.0` |
| **License** | `LGPL-2.1` |
| **Redistribution Policy** | LGPL-2.1; external test wrapper only. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Unprivileged recording and mocking of Linux sysfs/udev trees and USB ioctls via LD_PRELOAD

## Prerequisites & Installation

**Required Dependencies:**

- `umockdev`
- `libumockdev-preload`

**Installation Guidance:**

> sudo apt install umockdev

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('umockdev-run').

**Reproducible Test Procedure:**

```bash
umockdev-run --version
```

**Independent Test Evidence:**

> Upstream v0.20.0 audited; LD_PRELOAD unit-test mock (does not create real kernel devices).

## Known Limitations

- Linux-only LD_PRELOAD mock; does not create real kernel devices or work with statically linked binaries

## Related Contribution Opportunities

- [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) — Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [USB Devices](../categories/usb.md)
