# GPIO, I2C, SPI & Embedded Peripheral Virtualization (`docs/hardware/GPIO_I2C_SPI.md`)

**Category:** Low-Level Embedded Buses (GPIO, I2C, SPI) & Board/Media Virtualization  
**Last Verified:** `2026-12-07`  
**VirtRig Built-in Support:** Not implemented in core (Linux kernel subsystems & board emulators cataloged for discovery)

---

## 1. Platform Reality Check

GPIO, I2C, and SPI are **embedded Linux SoC/board kernel interfaces** (`/dev/gpiochip*`, `/dev/i2c-*`, `/dev/spidev*`). Desktop macOS and Windows do **not** expose standard OS-native GPIO, I2C, or SPI device nodes (outside proprietary USB-to-I2C/SPI bridge dongles such as FTDI/MCP2221).

---

## 2. Candidate Solutions Evaluated

### 2.1 GPIO: Linux `gpio-sim` + `libgpiod` v2 — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel (`drivers/gpio/gpio-sim.c`, `CONFIG_GPIO_SIM`, replacing deprecated `gpio-mockup`); docs at <https://docs.kernel.org/admin-guide/gpio/gpio-sim.html>; user-space library <https://github.com/brgl/libgpiod> (pushed `2026-12-01`, `448` stars, `LGPL-2.1-or-later`).
- **Platforms:** Linux only (kernel `>= 5.17`).
- **Privileges:** `root` (`CAP_SYS_ADMIN`) to create simulated chips under `/sys/kernel/config/gpio-sim`; user-space apps open `/dev/gpiochip*` unprivileged once permissions/udev group are set.
- **Capabilities:** Dynamically creates real `/dev/gpiochipN` character devices with configurable line counts, names, pull-up/pull-down state, hogging, and edge-event injection (`pull-up`/`pull-down` sysfs attributes) so unmodified `libgpiod` / `gpiod` applications observe genuine rising/falling interrupts!
- **Limitations:** Linux-only; requires `gpio-sim` module (check availability via `virtrig hardware doctor`).

### 2.2 I2C: Linux `i2c-stub` & `i2c-pseudo` — **`PARTIALLY VERIFIED`**
- **`i2c-stub` (Mainline Linux Kernel, `CONFIG_I2C_STUB`):**
  - **Source:** <https://docs.kernel.org/i2c/i2c-stub.html> (`GPL-2.0`).
  - **Capabilities:** Creates a real `/dev/i2c-N` SMBus adapter responding to up to 10 configured 7-bit I2C addresses with byte/word register memory initialized via `i2c-stub-from-dump`.
  - **Limitations:** SMBus register array only (no arbitrary custom stateful device behavior or I2C block-protocol logic); requires `root` to `modprobe i2c-stub chip_addr=0x48`.
- **`i2c-pseudo` (Chromium OS / Linux kernel module):**
  - **Source:** <https://chromium.googlesource.com/chromiumos/third_party/hdctools/> (`BSD-3-Clause` / `GPL-2.0` kernel module).
  - **Capabilities:** Exposes `/dev/i2c-pseudo-controller` so a user-space daemon can implement arbitrary stateful I2C devices behind a genuine `/dev/i2c-N` bus.
  - **Limitations:** Out-of-tree on most distros (not in mainline upstream Linux yet); requires kernel module build + `root`.

### 2.3 SPI: Linux `spidev` + `spi-mockup` / Board Emulators — **`UNVERIFIED` / `PARTIALLY VERIFIED`**
- **`spidev` (`/dev/spidevX.Y`):** Standard Linux user-space SPI interface, requires an underlying SPI controller driver.
- **`spi-mockup` (Linux kernel patch series):** Experimental BPF-backed SPI controller mockup discussed on LKML (`UNVERIFIED`, not universally available across standard distro kernels).
- **Recommended Practical Solution for Full Embedded Bus Simulation — `Antmicro Renode`:**
  - **Source:** <https://github.com/antmicro/renode> (pushed `2026-12-07`, `BSD-3-Clause`).
  - **Platforms:** Linux, macOS, Windows.
  - **Role:** When engineers need cycle-accurate or firmware-level **SPI, I2C, GPIO, UART, and CAN** emulation alongside real microcontroller firmware (STM32, nRF52, ESP32, RISC-V), **Renode** is the established open-source tool—VirtRig should interoperate with Renode over TCP/PTY rather than reinventing an SoC emulator.

### 2.4 Bonus Category — Virtual Video / Camera (`v4l2loopback`) — **`PARTIALLY VERIFIED`**
- **Source:** <https://github.com/umlaeute/v4l2loopback> (`GPL-2.0`, Linux out-of-tree DKMS kernel module).
- **Role:** Creates genuine `/dev/video*` V4L2 devices on Linux for computer-vision / industrial barcode-camera pipeline testing without physical cameras (requires kernel module install + `root`).
