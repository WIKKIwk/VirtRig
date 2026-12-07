# Cross-Platform Virtual Hardware Compatibility Matrix (`docs/hardware/COMPATIBILITY_MATRIX.md`)

**Last Audited:** `2026-12-07`  
**Capability Levels (see [`TRANSPARENT_PORT_DISCOVERY.md`](../research/TRANSPARENT_PORT_DISCOVERY.md)):**
- **`L1`:** Endpoint can be opened by its configured path/address by unmodified clients.
- **`L2`:** Endpoint appears automatically in standard OS enumeration APIs (`SetupAPI`, `SERIALCOMM`, `IOKit`, `sysfs`/`udev`, `AF_CAN`).
- **`L3`:** Endpoint exposes realistic hardware metadata (VID/PID, serial number, descriptors) and genuine OS attach/detach lifecycle events.

**Legend:** `Built-in` = shipped in VirtRig (unprivileged) · `OS-Native (Priv)` = built into OS kernel, requires elevated setup · `External` = third-party tool/driver · `Unsupported` = blocked by OS kernel/signing/API boundary

| Hardware Category | Solution / Mechanism | Linux | macOS | Windows | Capability Levels | Privileges | Driver Signing / Entitlements | Verification Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- | :---: |
| **Network (TCP)** | VirtRig `tcp` (`asyncio` loopback) | **Built-in** | **Built-in** | **Built-in** | `L1` | Unprivileged | None | **`VERIFIED`** |
| **Serial (PTY)** | VirtRig `pty` (`pty.openpty()`) | **Built-in** | **Built-in** | Unsupported | `L1` | Unprivileged | None | **`VERIFIED`** |
| **Serial (External Port)** | VirtRig `serial` (attach to user-configured OS port) | **Built-in** | **Built-in** | **Built-in** | `L1`–`L3` *(depends on underlying port)* | Unprivileged *(port permissions)* | None *(reuses OS/user driver)* | **`VERIFIED`** (POSIX) / **`PARTIALLY VERIFIED`** (Win) |
| **Serial (Relay)** | `socat` PTY pair | External | External | WSL only | `L1` | Unprivileged | None | **`VERIFIED`** |
| **Serial (Kernel)** | Linux `tty0tty` null-modem | OS-Native (Priv) | Unsupported | Unsupported | `L1`, partial `L2` *(`pyserial` only)* | `root` + DKMS | MOK if Secure Boot | **`PARTIALLY VERIFIED`** |
| **Serial (USB CDC ACM)** | Linux `dummy_hcd` + `configfs` `f_acm` (`/dev/ttyGS0` ↔ `/dev/ttyACM0`) | OS-Native (Priv) | Unsupported | Unsupported | **`L1`, `L2`, `L3`** *(5/5 libs)* | `root` setup; unpriv I/O via udev | Distro kernel module | **`PARTIALLY VERIFIED`** |
| **Serial (Win COM)** | `com0com` (`v3.0.0.0` / forks) | N/A | N/A | **Unsupported** | — *(blocked Code 52)* | Admin | **Blocked by Win 11 Secure Boot / HVCI** | **`UNSUPPORTED`** |
| **Serial (Win COM)** | Microsoft `VirtualSerial2` (UMDF2) | N/A | N/A | Reference only | `L1`, `L2` *(if built & signed)* | Admin + WDK build | **Requires EV + WHQL attestation** | **`PARTIALLY VERIFIED`** |
| **Serial (Win COM)** | `RahulP5/SerialLoom` (`usbip-win2` WHLK + `usbser.sys`) | N/A | N/A | External (x64) | **`L1`, `L2`, `L3`** *(`usbser.sys` quirks)* | Admin (install/rename) | **Microsoft WHLK** (`usbip-win2`) + inbox `usbser.sys` | **`PARTIALLY VERIFIED`** |
| **Serial (Net)** | `ser2net` / RFC 2217 | External | External | Unsupported | `L1` (`rfc2217://`) | Unprivileged (127.0.0.1) | None | **`PARTIALLY VERIFIED`** |
| **USB (Gadget)** | Linux `dummy_hcd` + `configfs` + `FunctionFS` | OS-Native (Priv) | Unsupported | Unsupported | **`L1`, `L2`, `L3`** | `root` / `CAP_SYS_ADMIN` | Distro kernel module | **`PARTIALLY VERIFIED`** |
| **USB (Raw)** | Linux `raw-gadget` | OS-Native (Priv) | Unsupported | Unsupported | **`L1`, `L2`, `L3`** | `root` | Distro/out-of-tree module | **`PARTIALLY VERIFIED`** |
| **USB (Network)** | Linux `USB/IP` (`vhci_hcd`) | OS-Native (Priv) | Unsupported | External (`usbip-win2`) | **`L1`, `L2`, `L3`** | `root` / Admin | Linux: none · Win: **WHLK (`usbip-win2` 0.9.8.1)** | **`PARTIALLY VERIFIED`** |
| **USB (Win UDE)** | `vadimgrn/usbip-win2` (`v.0.9.8.1`) | N/A | N/A | External (x64/ARM64) | **`L1`, `L2`, `L3`** | Admin | **Microsoft WHLK via OSSign** | **`PARTIALLY VERIFIED`** |
| **USB (Mock)** | `umockdev` (`LD_PRELOAD`) | External | Unsupported | Unsupported | Mocked `sysfs`/`udev` only | **Unprivileged** | None | **`PARTIALLY VERIFIED`** |
| **USB (Mac)** | macOS DriverKit `IOUserUSBHostDevice` | N/A | **Unsupported** (synthetic) | N/A | — | User consent | Apple per-VID entitlement | **`UNSUPPORTED`** |
| **Network (OS)** | Linux `ip netns` + `veth` + `tc netem` | OS-Native (Priv*) | Unsupported | Unsupported | `L1`, `L2` | `CAP_NET_ADMIN` *(or `unshare -Urn`)* | None | **`PARTIALLY VERIFIED`** |
| **Network (L4)** | `Shopify/toxiproxy` | External | External | External | `L1` | Unprivileged | None | **`VERIFIED`** |
| **Network (Lab)** | `srl-labs/containerlab` | External | VM only | WSL2 only | `L1`, `L2` | Container runtime + `CAP_NET_ADMIN` | None | **`PARTIALLY VERIFIED`** |
| **Bluetooth** | BlueZ `/dev/vhci` + `btvirt` | OS-Native (Priv) | Unsupported | Unsupported | **`L1`, `L2`, `L3`** | `root` or `bluetooth` udev | None | **`PARTIALLY VERIFIED`** |
| **Bluetooth** | Google `Bumble` + `rootcanal` | External | External (`rootcanal`) | External (Python) | `L1` (TCP) · `L3` (Linux `vhci`) | Unprivileged (TCP/`rootcanal`) | None | **`PARTIALLY VERIFIED`** |
| **HID** | Linux `/dev/uhid` / `uinput` | OS-Native (Priv) | Unsupported | Unsupported | **`L1`, `L2`, `L3`** | `root` or udev group | None | **`PARTIALLY VERIFIED`** |
| **HID (Mac/Win)** | Karabiner DriverKit / Windows VHF | N/A | External (kbd/ptr) | Restricted | `L2`–`L3` | Consent / Admin | Notarized DriverKit / WHQL | **`PARTIALLY VERIFIED`** |
| **CAN Bus** | VirtRig `socketcan` + Linux `vcan` / `vxcan` | **Built-in** *(attaches to user `vcan0`)* | Unsupported | Unsupported | **`L1`, `L2`** | `CAP_NET_ADMIN` setup; **unpriv use** | None | **`VERIFIED`** *(when `vcan0` active)* / **`PARTIALLY VERIFIED`** |
| **CAN (Utils/Lib)** | `can-utils` (`candump`/`cansend`) & `python-can` | External | External (`python-can` virtual) | External (`python-can` virtual) | `L1`–`L2` (`socketcan`) | Unprivileged | None | **`PARTIALLY VERIFIED`** |
| **GPIO** | Linux `gpio-sim` + `libgpiod` v2 | OS-Native (Priv) | Unsupported | Unsupported | **`L1`, `L2`, `L3`** | `root` for `configfs` | None | **`PARTIALLY VERIFIED`** |
| **I2C / SPI** | Linux `i2c-stub` / `spidev` | OS-Native (Priv) | Unsupported | Unsupported | `L1`, `L2` | `root` + kernel module | None | **`PARTIALLY VERIFIED`** |
| **Embedded SoC** | `Antmicro Renode` | External | External | External | `L1` (board-internal) | Unprivileged | None | **`PARTIALLY VERIFIED`** |
| **Printers (IPP)** | `ippsample` (`ippeveprinter`) | External | External | External | **`L1`, `L2`, `L3`** (mDNS/IPP) | Unprivileged | None | **`PARTIALLY VERIFIED`** |
| **Industrial** | VirtRig `modbus_tcp`, `modbus_rtu`, `mt_sics`, `generic_tcp` | **Built-in** | **Built-in** | **Built-in** | `L1` | Unprivileged | None | **`VERIFIED`** |
