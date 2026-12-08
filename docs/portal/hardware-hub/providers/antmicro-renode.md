---
description: "Antmicro Renode SoC & Peripheral Emulator (antmicro-renode): PARTIALLY VERIFIED virtual gpio, i2c & spi provider for linux, macos, windows (L1, BSD-3-Clause)."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# Antmicro Renode SoC & Peripheral Emulator

<span class="vr-badge vr-badge--external">External Provider Integration</span> <span class="vr-badge vr-badge--partial">PARTIALLY VERIFIED</span>

!!! note "Integration Boundary"
    **VirtRig Integration:** complementary firmware/SoC emulator composable via TCP/PTY

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `antmicro-renode` |
| **Category** | [GPIO, I2C & SPI](../categories/gpio_i2c_spi.md) (`gpio_i2c_spi`) |
| **Maturity Classification** | External Provider Integration |
| **Verification Status** | `PARTIALLY VERIFIED` |
| **Supported Operating Systems** | `linux, macos, windows` |
| **Capability Levels** | `L1` |
| **OS Auto-Enumeration** | `No` |
| **Interfaces** | `uart`, `spi`, `i2c`, `gpio`, `can`, `ethernet` |
| **Official Upstream Project** | [https://github.com/antmicro/renode](https://github.com/antmicro/renode) |
| **Upstream Implementation** | antmicro/renode SoC & board emulator |
| **Latest Verified Version** | `main (2026-12-07)` |
| **License** | `BSD-3-Clause` |
| **Redistribution Policy** | Permissive BSD-3-Clause. |
| **Required Privileges** | `unprivileged` |
| **Driver Signing** | `none` |
| **Last Verified** | `2026-12-07` |

## Supported Functionality

- Full firmware-level simulation of MCUs (STM32, nRF52, RISC-V) and SPI/I2C/GPIO/UART/CAN peripherals

## Prerequisites & Installation

**Required Dependencies:**

- `Renode binary / .NET runtime`

**Installation Guidance:**

> Install from https://renode.io/ or GitHub releases.

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> Check shutil.which('renode').

**Reproducible Test Procedure:**

```bash
renode --version
```

**Independent Test Evidence:**

> Upstream repository audited 2026-12-07.

## Known Limitations

- Heavier embedded board simulator; complements rather than replaces VirtRig's fast Python protocol harness

## Related Contribution Opportunities

- [Issue #13](https://github.com/WIKKIwk/VirtRig/issues/13) — Add verified external hardware provider entries and compatibility recipes

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [GPIO, I2C & SPI](../categories/gpio_i2c_spi.md)
