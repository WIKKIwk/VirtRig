# VirtRig Virtual Hardware Knowledge Base (`docs/hardware/`)

> **Mission:** Make proven, open-source and OS-native hardware virtualization solutions **discoverable, verified, reproducible, and reusable** in one structured developer catalog—without reinventing kernel drivers or claiming unsupported platform capabilities.
>
> **Philosophy:** `Discover → Research → Verify → Reuse → Integrate → Standardize → Document`  
> **Last audited:** `2026-12-07`

---

## 1. Knowledge Base Index

| Document | Scope |
| :--- | :--- |
| [`COMPATIBILITY_MATRIX.md`](COMPATIBILITY_MATRIX.md) | Cross-platform OS × privilege × driver-signing × enumeration matrix across all hardware categories |
| [`SOLUTION_REGISTRY.md`](SOLUTION_REGISTRY.md) | Verified solution registry with upstream URLs, versions, licenses, verification verdicts, and reproducible checks |
| [`SECURITY_AND_PRIVILEGES.md`](SECURITY_AND_PRIVILEGES.md) | Least-privilege rules, driver-signing/Secure Boot/SIP/DriverKit boundaries, anti-spoofing policy, and safe cleanup |
| [`SERIAL.md`](SERIAL.md) | Virtual serial ports: POSIX PTY, `socat`, `tty0tty`, `com0com`, Microsoft `VirtualSerial2`, RFC 2217 / `ser2net`, and empirical transparent-serial audit |
| [`USB.md`](USB.md) | Virtual USB devices: Linux `dummy_hcd`/`configfs`/`FunctionFS`/`raw-gadget`, `USB/IP` (`usbipd-win`/`usbip-win2`), `umockdev`, Windows UDE, macOS DriverKit |
| [`NETWORK.md`](NETWORK.md) | Loopback TCP vs. OS-level network virtualization: TUN/TAP, Linux `ip netns`/`veth`/bridges, `tc netem`, `Shopify/toxiproxy`, `Containerlab` |
| [`BLUETOOTH.md`](BLUETOOTH.md) | BlueZ `vhci`/`btvirt`, Google `Bumble`, Google `rootcanal`, macOS `CBPeripheralManager`, Windows `GattServiceProvider` |
| [`HID.md`](HID.md) | Virtual HID keyboards/scanners/sensors: Linux `uhid`/`uinput`, Windows VHF (and archived `ViGEmBus`), macOS `IOHIDUserDevice` & `Karabiner-DriverKit-VirtualHIDDevice` |
| [`CAN.md`](CAN.md) | Controller Area Network: Linux SocketCAN `vcan`/`vxcan`, `can-utils`, `python-can`, and macOS/Windows gaps |
| [`GPIO_I2C_SPI.md`](GPIO_I2C_SPI.md) | Embedded buses & peripherals: Linux `gpio-sim` + `libgpiod`, `i2c-stub`/`i2c-pseudo`, `spidev`/`spi-mockup`, `Renode`, and `v4l2loopback` |
| [`INDUSTRIAL.md`](INDUSTRIAL.md) | Industrial & lab devices: MT-SICS scales, Modbus PLCs, OPC UA (`open62541`/`opcua-asyncio`), SCPI (`pyvisa-sim`), RFID readers, virtual printers (`ippsample`/`pappl`) |

**Machine-Readable Catalog:** [`src/virtrig/hardware/catalog.json`](../../src/virtrig/hardware/catalog.json) (inspectable via `virtrig hardware list`, `virtrig hardware doctor`, and `virtrig hardware show <id>`).

---

## 2. Verification Classification Policy

Every candidate solution in this knowledge base is assigned one explicit status based on real source inspection and real execution evidence:

| Status | Meaning |
| :--- | :--- |
| **`VERIFIED`** | Source repository, license, and runtime behavior independently verified on a real operating system with reproducible tests or live CLI/protocol execution. |
| **`PARTIALLY VERIFIED`** | Official upstream documentation, source code, and metadata verified; real execution confirmed only on a subset of platforms, capabilities, or without kernel-privileged drivers. |
| **`UNVERIFIED`** | Documented upstream project or kernel interface exists, but runtime behavior has not yet been executed in VirtRig's test environments. |
| **`UNSUPPORTED`** | Blocked by hard OS security, driver-signing, entitlement, or kernel-architecture constraints for safe unprivileged/open-source reuse (e.g., unsigned Windows kernel COM drivers under Secure Boot). |
| **`NOT APPLICABLE`** | Solves a different problem class (e.g., host-to-guest physical device passthrough rather than synthetic virtual device emulation, or archived/EOL project). |

---

## 3. How to Contribute to the Hardware Knowledge Base

Contributors do **not** need to modify VirtRig's core simulation engine to add verified hardware recipes, compatibility reports, or new catalog entries:

1. **Test on a real OS** (Linux, macOS, or Windows) using an independent client with zero VirtRig imports where applicable.
2. **Verify primary sources:** record the canonical repository/documentation URL, license SPDX ID, latest release/date, required privileges, and known limitations.
3. **Update the relevant category page** under `docs/hardware/` and add/update the corresponding entry in [`src/virtrig/hardware/catalog.json`](../../src/virtrig/hardware/catalog.json).
4. **Run the catalog validation tests:** `uv run pytest tests/test_hardware_catalog.py -v` and `uv run ruff check .`.
5. **Follow security boundaries:** never submit unsigned kernel binaries, Secure Boot bypass instructions, or security-token/credential impersonation recipes (see [`SECURITY_AND_PRIVILEGES.md`](SECURITY_AND_PRIVILEGES.md)).
