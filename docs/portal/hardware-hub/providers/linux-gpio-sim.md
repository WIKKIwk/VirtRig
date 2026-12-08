---
description: "Linux gpio-sim + libgpiod v2 (linux-gpio-sim): PARTIALLY VERIFIED virtual gpio, i2c & spi provider for linux (L1, L2, L3, GPL-2.0)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Linux gpio-sim + libgpiod v2

<span class="vr-badge vr-badge--research">Research-Only Capability</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! warning "Integration Boundary"
    **VirtRig Integration:** future P2 Linux GPIO provider

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `linux-gpio-sim` |
| **Category** | [GPIO, I2C & SPI](../categories/gpio_i2c_spi.md) (`gpio_i2c_spi`) |
| **Maturity Classification** | Research-Only Capability |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux` |
| **Capability Levels** | `L1, L2, L3` |
| **OS Auto-Enumeration** | `Yes` |
| **Interfaces** | `/dev/gpiochip*`, `configfs` |
| **Official Upstream Project** | [https://docs.kernel.org/admin-guide/gpio/gpio-sim.html](https://docs.kernel.org/admin-guide/gpio/gpio-sim.html) |
| **Upstream Implementation** | Linux kernel gpio-sim + libgpiod v2 |
| **Latest Verified Version** | `mainline >= 5.17` |
| **License** | `GPL-2.0` |
| **Redistribution Policy** | GPL-2.0 kernel / LGPL-2.1+ libgpiod. |
| **Required Privileges** | `root-setup` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Creates real /dev/gpiochip* devices via configfs with simulated line pull and edge interrupt injection

## Prerequisites & Installation

**Required Dependencies:**

- `Linux kernel >= 5.17 CONFIG_GPIO_SIM`
- `configfs`
- `libgpiod v2`

**Installation Guidance:**

> sudo modprobe gpio-sim (requires configfs mounted at /sys/kernel/config).

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Read-only check for /sys/kernel/config/gpio-sim via `virtrig hardware doctor`.

**Reproducible Test Procedure:**

```bash
ls /sys/kernel/config/gpio-sim
```

**Independent Test Evidence:**

> Kernel docs.kernel.org/admin-guide/gpio/gpio-sim.html audited.

## Known Limitations

- Linux-only; requires root/CAP_SYS_ADMIN to configure /sys/kernel/config/gpio-sim

## Related Contribution Opportunities

- [Issue #13](https://github.com/WIKKIwk/VirtRig/issues/13) — Add verified external hardware provider entries and compatibility recipes

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [GPIO, I2C & SPI](../categories/gpio_i2c_spi.md)
