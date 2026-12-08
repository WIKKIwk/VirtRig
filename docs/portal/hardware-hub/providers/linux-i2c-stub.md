---
description: "Linux i2c-stub Kernel Module (linux-i2c-stub): PARTIALLY VERIFIED virtual gpio, i2c & spi provider for linux (L1, L2, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux i2c-stub Kernel Module

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** external Linux SMBus register stub reference

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-i2c-stub` |
| **Category** | [GPIO, I2C & SPI](../categories/gpio_i2c_spi.md) (`gpio_i2c_spi`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `/dev/i2c-*`, `smbus` |
| **Official Upstream Project** | [https://docs.kernel.org/i2c/i2c-stub.html](https://docs.kernel.org/i2c/i2c-stub.html) |
| **Upstream Implementation** | Linux kernel i2c-stub module |
| **Latest Verified Version** | `mainline-linux` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 kernel module. |
| **Required Privileges** | `root` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Exposes a real /dev/i2c-N bus backed by register arrays for up to 10 simulated 7-bit SMBus addresses

## Prerequisites & Installation

**Required Dependencies:**

- `Linux kernel CONFIG_I2C_STUB`
- `i2c-tools`

**Installation Guidance:**

> sudo modprobe i2c-stub chip_addr=0x48

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check /dev/i2c-* and modinfo i2c-stub.

**Reproducible Test Procedure:**

```bash
modinfo i2c-stub
```

**Independent Test Evidence:**

> Kernel docs.kernel.org/i2c/i2c-stub.html audited.

## Known Limitations

- Linux-only; requires root to modprobe i2c-stub; limited to SMBus register arrays

## Related Contribution Opportunities

- [Issue #13](https://github.com/WIKKIwk/VirtRig/issues/13) — Add verified external hardware provider entries and compatibility recipes

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [GPIO, I2C & SPI](../categories/gpio_i2c_spi.md)
