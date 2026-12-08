---
description: "Compare 3 audited gpio, i2c & spi virtualization providers in VirtRig's Hardware Hub: Linux kernel gpio-sim, i2c-stub register emulation, and complementary firmware/SoC emulators such as Renode."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# GPIO, I2C & SPI

Linux kernel gpio-sim, i2c-stub register emulation, and complementary firmware/SoC emulators such as Renode.

**Cataloged providers in `gpio_i2c_spi`:** `3`

| Provider | Operating Systems | Levels | Verification | Maturity | Privileges |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Linux gpio-sim + libgpiod v2](../providers/linux-gpio-sim.md) (`linux-gpio-sim`) | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability | `root-setup` |
| [Linux i2c-stub Kernel Module](../providers/linux-i2c-stub.md) (`linux-i2c-stub`) | `linux` | `L1, L2` | `PARTIALLY VERIFIED` | Research-Only Capability | `root` |
| [Antmicro Renode SoC & Peripheral Emulator](../providers/antmicro-renode.md) (`antmicro-renode`) | `linux, macos, windows` | `L1` | `PARTIALLY VERIFIED` | External Provider Integration | `unprivileged` |

## Related Open Community Issues

- [Issue #13](https://github.com/WIKKIwk/VirtRig/issues/13) — Add verified external hardware provider entries and compatibility recipes

---

[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · [How to Add a Provider](../../contributing/hardware-hub.md)
