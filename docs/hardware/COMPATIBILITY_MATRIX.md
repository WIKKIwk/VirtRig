# Cross-Platform Virtual Hardware Compatibility Matrix (`docs/hardware/COMPATIBILITY_MATRIX.md`)

**Last Audited:** `2026-12-07`  
**Legend:** `Built-in` = shipped in VirtRig `v0.5.0` (unprivileged) · `OS-Native (Priv)` = built into OS kernel, requires elevated setup · `External` = third-party tool/driver · `Unsupported` = blocked by OS kernel/signing/API boundary

| Hardware Category | Solution / Mechanism | Linux | macOS | Windows | Privileges | Driver Signing / Entitlements | OS Auto-Enumeration? | Verification Status |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- | :---: | :---: |
| **Network (TCP)** | VirtRig `tcp` (`asyncio` loopback) | **Built-in** | **Built-in** | **Built-in** | Unprivileged | None | N/A (host:port) | **`VERIFIED`** |
| **Serial (PTY)** | VirtRig `pty` (`pty.openpty()`) | **Built-in** | **Built-in** | Unsupported | Unprivileged | None | No (explicit path/symlink) | **`VERIFIED`** |
| **Serial (Relay)** | `socat` PTY pair | External | External | WSL only | Unprivileged | None | No | **`VERIFIED`** |
| **Serial (Kernel)** | `tty0tty` null-modem | OS-Native (Priv) | Unsupported | Unsupported | `root` + DKMS | MOK if Secure Boot | Partial (`/sys/class/tty`) | **`PARTIALLY VERIFIED`** |
| **Serial (Win COM)** | `com0com` (unsigned/legacy) | N/A | N/A | **Unsupported** | Admin | **Blocked by Win 11 WHQL / Secure Boot** | Yes (if signed) | **`UNSUPPORTED`** |
| **Serial (Win COM)** | Microsoft `VirtualSerial2` (UMDF2) | N/A | N/A | Reference only | Admin + WDK build | **Requires EV + WHQL attestation** | Yes (if signed) | **`PARTIALLY VERIFIED`** |
| **Serial (Net)** | `ser2net` / RFC 2217 | External | External | Unsupported | Unprivileged (127.0.0.1) | None | No (`rfc2217://` URL) | **`PARTIALLY VERIFIED`** |
| **USB (Gadget)** | Linux `dummy_hcd` + `configfs` + `FunctionFS` | OS-Native (Priv) | Unsupported | Unsupported | `root` / `CAP_SYS_ADMIN` | Distro kernel module | **Yes** (`libusb`/`udev`) | **`PARTIALLY VERIFIED`** |
| **USB (Raw)** | Linux `raw-gadget` | OS-Native (Priv) | Unsupported | Unsupported | `root` | Distro/out-of-tree module | **Yes** (with `dummy_hcd`) | **`PARTIALLY VERIFIED`** |
| **USB (Network)** | `USB/IP` (`vhci_hcd` / `usbip-win2`) | OS-Native (Priv) | Unsupported | External (Priv) | `root` / Admin | Win: WHQL/Test Signing | **Yes** | **`PARTIALLY VERIFIED`** |
| **USB (Mock)** | `umockdev` (`LD_PRELOAD`) | External | Unsupported | Unsupported | **Unprivileged** | None | Mocked `sysfs`/`udev` | **`PARTIALLY VERIFIED`** |
| **USB (Win/Mac)** | Windows UDE / macOS DriverKit | N/A | **Unsupported** (synthetic) | Reference only | Admin / User consent | Win: WHQL · Mac: Apple VID entitlement | Yes (Win UDE) | **`PARTIALLY VERIFIED`** / **`UNSUPPORTED`** |
| **Network (OS)** | Linux `ip netns` + `veth` + `tc netem` | OS-Native (Priv*) | Unsupported | Unsupported | `CAP_NET_ADMIN` *(or `unshare -Urn`)* | None | **Yes** (NIC/IP) | **`PARTIALLY VERIFIED`** |
| **Network (L4)** | `Shopify/toxiproxy` | External | External | External | Unprivileged | None | N/A (TCP proxy) | **`VERIFIED`** |
| **Network (Lab)** | `srl-labs/containerlab` | External | VM only | WSL2 only | Container runtime + `CAP_NET_ADMIN` | None | **Yes** (container NICs) | **`PARTIALLY VERIFIED`** |
| **Bluetooth** | BlueZ `/dev/vhci` + `btvirt` | OS-Native (Priv) | Unsupported | Unsupported | `root` or `bluetooth` udev | None | **Yes** (BlueZ D-Bus) | **`PARTIALLY VERIFIED`** |
| **Bluetooth** | Google `Bumble` + `rootcanal` | External | External (`rootcanal`) | External (Python) | Unprivileged (TCP/rootcanal) · `vhci` priv on Linux | None | Linux `vhci` only | **`PARTIALLY VERIFIED`** |
| **HID** | Linux `uhid` / `uinput` | OS-Native (Priv) | Unsupported | Unsupported | `root` or udev group | None | **Yes** (`/dev/hidraw*`) | **`PARTIALLY VERIFIED`** |
| **HID (Win/Mac)** | Windows VHF / macOS `IOHIDUserDevice` | N/A | Restricted | Restricted | Admin / Apple entitlement | Win: WHQL · Mac: Apple entitlement | Yes | **`PARTIALLY VERIFIED`** |
| **CAN Bus** | Linux SocketCAN `vcan` / `vxcan` | OS-Native (Priv setup, **unpriv use**) | Unsupported | Unsupported | `CAP_NET_ADMIN` once to create `vcan0`; unpriv after | None | **Yes** (`AF_CAN`) | **`PARTIALLY VERIFIED`** |
| **CAN (Library)** | `python-can` (`virtual` / `udp_multicast`) | External | External | External | Unprivileged | None | No (library-level) | **`PARTIALLY VERIFIED`** |
| **GPIO** | Linux `gpio-sim` + `libgpiod` v2 | OS-Native (Priv) | Unsupported | Unsupported | `root` to configure `configfs` | None | **Yes** (`/dev/gpiochip*`) | **`PARTIALLY VERIFIED`** |
| **I2C / SPI** | Linux `i2c-stub` / `i2c-pseudo` / `spidev` | OS-Native (Priv) | Unsupported | Unsupported | `root` + kernel module | Out-of-tree for `i2c-pseudo` | **Yes** (`/dev/i2c-*`) | **`PARTIALLY VERIFIED`** / **`UNVERIFIED`** |
| **Embedded SoC** | `Antmicro Renode` | External | External | External | Unprivileged | None | Inside emulated board | **`PARTIALLY VERIFIED`** |
| **Printers (IPP)** | `ippsample` (`ippeveprinter`) / `pappl` | External | External | External | Unprivileged | None | **Yes** (mDNS / IPP) | **`PARTIALLY VERIFIED`** |
| **Printers (Raw)** | VirtRig `generic_tcp` (port 9100 / PTY) | **Built-in** | **Built-in** | **Built-in** (TCP) | Unprivileged | None | N/A | **`VERIFIED`** |
| **SCPI** | `pyvisa-sim` (in-process) / VirtRig Issue `#7` | External | External | External | Unprivileged | None | No (`@sim` only) | **`PARTIALLY VERIFIED`** |
| **Industrial PLC/Scale** | VirtRig `modbus_tcp`, `modbus_rtu`, `mt_sics` | **Built-in** | **Built-in** | **Built-in** (TCP) | Unprivileged | None | N/A | **`VERIFIED`** |
