# Transparent Virtual Serial Port Discovery (`docs/research/TRANSPARENT_PORT_DISCOVERY.md`)

**Date:** `2026-12-07`  
**Scope:** Milestone 10 (P0) — Evidence-based investigation of operating-system serial enumeration, cross-language client libraries, capability levels (Level 1 / Level 2 / Level 3), and virtual serial endpoints across Linux, macOS, and Windows.

---

## 1. Capability Level Model

Not all "virtual serial ports" behave identically to physical USB-serial or UART hardware. VirtRig explicitly distinguishes three capability levels and **never claims Level 2 or Level 3 compatibility based solely on POSIX PTY creation**, nor monkey-patches third-party enumeration APIs:

| Level | Name | Definition | Examples |
| :---: | :--- | :--- | :--- |
| **Level 1** | **Path-Addressable Endpoint** | Genuine OS character device or symlink that unmodified serial applications can open by configured path (`open()`, `termios`, `serial.Serial(path)`), supporting bidirectional reads/writes and clean teardown, **without** appearing in OS hardware port enumerators. | VirtRig `PosixPtyTransport` (`/dev/pts/N`, `/dev/ttysNNN`, symlink), `socat` PTY pair |
| **Level 2** | **OS-Enumerated Serial Port** | Genuine OS serial endpoint that **automatically appears** in standard OS port enumeration APIs (`SetupAPI`, `SERIALCOMM`, `IOKit`, `/proc/tty/drivers` / `sysfs` / `udev`) with a stable device name (`COMx`, `/dev/tnt*`, `/dev/ttyACM*`), though possibly without full USB hardware descriptors or hotplug events. | Linux `tty0tty` *(partial — `pyserial` only)*; Windows UMDF2/KMDF virtual COM drivers (`VirtualSerial2`, commercial VSPs) |
| **Level 3** | **Hardware-Metadata & Lifecycle Virtual Device** | Genuine OS serial endpoint that automatically appears across **all** standard serial libraries **and** exposes realistic hardware metadata (USB `idVendor`, `idProduct`, manufacturer, product, serial number, persistent `/dev/serial/by-id/*` or PnP HardwareID) plus real OS attach/detach hotplug events (`udev` `add`/`remove`, Windows PnP arrival/removal). | Linux `dummy_hcd` + `configfs` USB CDC ACM (`f_acm`: `/dev/ttyGS0` ↔ `/dev/ttyACM0`); Linux `USB/IP` (`vhci_hcd`) virtual CDC ACM; Windows `usbip-win2` (WHLK-signed UDE) + inbox `usbser.sys` (e.g., `SerialLoom`) |

---

## 2. How Standard OS Subsystems & Cross-Language Serial Libraries Enumerate Ports

All findings below were verified directly against live upstream source code on `2026-12-07`.

### 2.1 Upstream Source Code Audit

| Ecosystem / Library | Inspected Upstream File(s) | Linux Enumeration Mechanism | macOS Enumeration Mechanism | Windows Enumeration Mechanism |
| :--- | :--- | :--- | :--- | :--- |
| **Python `pyserial`** (`pyserial/pyserial`) | `serial/tools/list_ports_linux.py`, `list_ports_osx.py`, `list_ports_windows.py` | Parses `/proc/tty/drivers` for column 5 == `'serial'`, globs `items[1]*`, then inspects `/sys/class/tty/<name>/device` (`subsystem` in `usb`, `usb-serial`, `pnp`, `amba`) for `idVendor`, `idProduct`, `serial`, `manufacturer`, `product`. | Calls IOKit `IOServiceGetMatchingServices("IOSerialBSDClient")`, reads `IOCalloutDevice`, and walks parent `IOUSBHostDevice` / `IOUSBDevice` for `idVendor`, `idProduct`, `kUSBSerialNumberString`, `kUSBVendorString`, `locationID`. | Uses Win32 `SetupAPI` (`SetupDiGetClassDevs` on `GUID_DEVINTERFACE_COMPORT` / `PORTS` & `MODEM` classes) + `PortName`, HardwareID, FriendlyName, and USB VID/PID parsing. |
| **Node.js `serialport`** (`serialport/bindings-cpp`) | `lib/linux-list.ts`, `src/darwin_list.cpp`, `src/serialport_win.cpp` | Spawns `udevadm info -e` and filters `N:` device nodes strictly against regex `/(tty(S\|WCH\|ACM\|USB\|AMA\|MFD\|O\|XRUSB)\|rfcomm)/`. Reads `ID_VENDOR_ID`, `ID_MODEL_ID`, `ID_SERIAL_SHORT`, `ID_VENDOR_ENC`, `DEVLINKS` (`/by-id/`). | Queries IOKit `IOSerialBSDClient` via native C++ addon (`darwin_list.cpp`) for callout paths and parent USB properties. | Queries Win32 `SetupAPI` (`serialport_win.cpp`) for `COMx` friendly names, PnP IDs, manufacturer, and USB VID/PID. |
| **Rust `serialport-rs`** (`serialport/serialport-rs`) | `src/posix/enumerate.rs`, `src/windows/enumerate.rs` | Default `libudev` feature: `enumerator.match_subsystem("tty")` and **requires `d.parent().is_some() \|\| is_rfcomm(&d)`** (lines 617–622). Extracts USB VID/PID/serial/manufacturer from udev properties (`ID_VENDOR_ID` / `ID_USB_VENDOR_ID`). Without `libudev`, falls back to `/sys/class/tty` requiring a parent `device/subsystem`. | Calls IOKit `IOServiceMatching(kIOSerialBSDServiceValue)` (`enumerate.rs:496`), enumerating both `/dev/cu.*` and `/dev/tty.*` with `IOUSBHostDevice` metadata. | Queries Win32 `SetupAPI` (`GUID_DEVINTERFACE_COMPORT`) for `COMx` paths and `SerialPortType::UsbPort` metadata. |
| **.NET `System.IO.Ports`** (`dotnet/runtime`) | `SerialPort.Unix.cs`, `SerialPort.Windows.cs` | Scans `/sys/class/tty/*` (`lines 29–68`): includes `ttyS*` only if `device/id` or `device/of_node` exists; includes other `tty*` only if `device/tty` exists; includes `/sys/bus/usb-serial/devices/*`; **explicitly includes `ttyGS*`** if `entry/dev` exists (`lines 51, 57`). | Scans `/dev` strictly for `tty.*` and `cu.*` (note the literal dot, `lines 90–113`). | Reads all values under `HKLM\HARDWARE\DEVICEMAP\SERIALCOMM` (`SerialPort.Windows.cs:23`). |
| **Java `jSerialComm`** (`Fazecast/jSerialComm`) | `Posix/SerialPort_Posix.c`, `Posix/PosixHelperFunctions.c`, `Windows/SerialPort_Win32.c` | Reads `/proc/tty/drivers` and `/sys/class/tty/` (`PosixHelperFunctions.c:244,459,567`) and traverses `/sys/devices` to filter active hardware/serial nodes and extract USB VID/PID/serial. PTYs (`/dev/pts/*`) are excluded from `getCommPorts()` and must be opened explicitly via `SerialPort.getCommPort("/dev/pts/N")`. | Queries IOKit `IOSerialBSDClient` for `/dev/cu.*` & `/dev/tty.*` + USB properties. | Queries Win32 SetupAPI & registry (`SERIALCOMM`) for `COMx` friendly name, description, location, VID/PID. |

---

## 3. Why POSIX PTYs Are Strictly Level 1 (and Why `tty0tty` Is Only Partial Level 2)

Inspecting the upstream source code reveals **three critical facts** that prevent misleading claims:

1. **POSIX PTYs (`/dev/pts/N` on Linux, `/dev/ttysNNN` on macOS) are intentionally excluded by all five enumerators:**
   - On Linux, `/proc/tty/drivers` classifies PTYs as `pty:master` / `pty:slave` (not `serial`), `udevadm info -e` does not match `/(tty(S|WCH|ACM|USB|...)|rfcomm)/`, `libudev` sees no hardware `parent()`, and `/sys/class/tty/` does not attach a `device/tty` directory for `/dev/pts/N`.
   - On macOS, PTYs (`/dev/ttysNNN`) do not create `IOSerialBSDClient` entries in IOKit and lack the dot in `/dev/cu.*` / `/dev/tty.*`.
   - **Therefore:** POSIX PTYs are **Level 1** across all 5 ecosystems. They are completely transparent once a path/symlink is supplied via config, CLI flag, or environment variable, and are zero-privilege and instant to start/stop.
2. **Linux `tty0tty` (`/dev/tnt0`–`/dev/tnt7`) is NOT universally discovered (partial Level 2 only):**
   - `lcgamboa/tty0tty` (`module/tty0tty.c:899–938`) sets `tty0tty_tty_driver->type = TTY_DRIVER_TYPE_SERIAL` and `name = "tnt"`, which makes **`pyserial`** discover `/dev/tnt0..7` via `/proc/tty/drivers`.
   - However, `tty0tty.c:938` registers each device with a `NULL` parent (`tty_register_device_attr(..., NULL, ...)`), placing it under `/sys/devices/virtual/tty/tnt*` with no hardware parent or `device/tty`.
   - Consequently:
     - **Node.js `serialport`** (`linux-list.ts:7`) **drops** `/dev/tnt*` because `tnt` does not match `/(tty(S|WCH|ACM|USB|AMA|MFD|O|XRUSB)|rfcomm)/`.
     - **Rust `serialport-rs`** (`enumerate.rs:622`) **drops** `/dev/tnt*` because `d.parent()` is `None` and it is not `rfcomm`.
     - **.NET `System.IO.Ports`** (`SerialPort.Unix.cs:55`) **drops** `/dev/tnt*` because `/sys/class/tty/tnt0/device/tty` does not exist.
   - `tty0tty` also requires root, kernel headers, out-of-tree DKMS compilation, and MOK signing under Secure Boot, while providing no USB VID/PID metadata.
3. **USB CDC ACM virtualization achieves true Level 3 across all five libraries:**
   - On **Linux**, `dummy_hcd` + `configfs` `acm.gs0` (`f_acm`) binds a virtual USB gadget directly into the Linux kernel's USB host stack (`cdc_acm`). The gadget side opens `/dev/ttyGS0` (which VirtRig attaches to via `transport.type: serial`), while the host side automatically creates `/dev/ttyACM0` with custom `idVendor`, `idProduct`, `manufacturer`, `product`, `serialnumber`, `/dev/serial/by-id/usb-...` symlinks, and genuine `udev` `add`/`remove` hotplug events whenever `UDC` is written or cleared. Every single one of `pyserial`, Node.js `serialport`, Rust `serialport-rs`, `.NET System.IO.Ports`, and Java `jSerialComm` discovers `/dev/ttyACM0` automatically with full hardware metadata!
   - On **Windows 10/11**, pairing a user-space USB/IP CDC-ACM server with Microsoft WHLK-signed `usbip-win2` causes Windows to load inbox `usbccgp.sys` + `usbser.sys`, creating a genuine `COMx` port visible to SetupAPI and `HKLM\HARDWARE\DEVICEMAP\SERIALCOMM` across all 5 libraries with Secure Boot and HVCI enabled (see [`WINDOWS_VIRTUAL_COM_PROVIDERS.md`](WINDOWS_VIRTUAL_COM_PROVIDERS.md)).

---

## 4. Comparative Matrix of Virtual Serial Approaches

| Approach | OS Support | Genuine OS Endpoint? | Auto-Discovered? (5-Lib Coverage) | Stable Names | Standard R/W (`termios`/Win32) | Device Metadata (VID/PID/Serial) | Connect / Disconnect Detection | Safe Cleanup & Unprivileged Use | Capability Level |
| :--- | :--- | :---: | :--- | :--- | :---: | :--- | :--- | :--- | :---: |
| **VirtRig `PosixPtyTransport` (`pty`)** | Linux, macOS | Yes (`/dev/pts/N`, `/dev/ttysNNN`) | **No** (0/5 enumerators) | Yes (deterministic symlink) | Yes (no electrical timing) | None | Peer close / `set_available(False)` timeout | **Unprivileged**, atomic FD rollback, safe symlink ownership | **Level 1** |
| **`socat` PTY pair** | Linux, macOS | Yes (paired PTYs) | **No** (0/5 enumerators) | Yes (`link=...`) | Yes | None | Process exit / EOF | Unprivileged (user dir), external GPL-2.0 process | **Level 1** |
| **Linux `tty0tty`** | Linux | Yes (`/dev/tnt0`–`7`) | **Partial** (`pyserial` yes; Node/Rust/.NET no) | Fixed `/dev/tnt0`–`7` | Yes + DTR↔DSR, RTS↔CTS | None (virtual parent) | Modem-line state | Requires `root` + DKMS + MOK (Secure Boot) | **Level 1 (Partial L2)** |
| **Linux `dummy_hcd` + `configfs` CDC ACM (`f_acm`)** | Linux | Yes (`/dev/ttyGS0` ↔ `/dev/ttyACM0`) | **Yes — 5/5 libraries** | Yes (`/dev/serial/by-id/...` or udev rule) | Yes (`cdc_acm`) | **Full USB VID/PID/serial/strings** | **Real USB attach/detach (`UDC`) + udev events** | Requires `root` + `dummy_hcd` module for setup; unprivileged I/O via udev perms | **Level 3** |
| **Linux `USB/IP` (`vhci_hcd`) + Virtual CDC ACM** | Linux | Yes (`/dev/ttyACM0`) | **Yes — 5/5 libraries** | Yes (`/dev/serial/by-id/...`) | Yes (`cdc_acm`) | **Full USB VID/PID/serial/strings** | **Real USB attach/detach (`usbip detach`)** | Requires `root` + `vhci_hcd` to attach; user-space server is unprivileged | **Level 3** |
| **Windows `usbip-win2` (WHLK) + `usbser.sys` (e.g. `SerialLoom`)** | Windows 10/11 | Yes (`COMx`) | **Yes — 5/5 libraries** | Yes (COMDB reservation / serial number) | Yes (with `usbser.sys` CTS/break/interval-timeout quirks) | **USB VID/PID/serial** (`USB Serial Device`) | **Real PnP arrival/removal** + DTR↔DSR/DCD | Admin install once; **Secure Boot & HVCI preserved** | **Level 3** |
| **Windows Signed UMDF2/KMDF Commercial VSP (Eltima/FabulaTech/HHD)** | Windows 10/11/Server | Yes (`COMx`) | **Yes — 5/5 libraries** | Yes (persistent COMx in commercial tiers) | Yes (full modem lines & baud pacing) | PnP FriendlyName / HardwareID | PnP arrival/removal + modem lines | Admin install; proprietary/paid licenses | **Level 2–3** |
| **macOS `SerialDriverKit` (`IOUserSerial`)** | macOS | Yes (`/dev/cu.*`) | **Yes — 5/5 libraries** | Yes | Yes | IOKit properties | IOKit matching notifications | **Blocked for OSS distribution** (Apple Developer ID + per-vendor entitlement + user System Extension approval) | **Level 2–3 (Restricted)** |

---

## 5. VirtRig Architectural Decision

1. **Keep `PosixPtyTransport` (`transport.type: pty`) as the zero-privilege, zero-dependency Level 1 default** on Linux and macOS, documented honestly as Level 1 (explicit path/symlink, not auto-enumerated).
2. **Add `SerialPortTransport` (`transport.type: serial`)** using pure Python stdlib (zero new runtime dependencies) so VirtRig can attach unprivileged to **any existing, user-provisioned Level 2 or Level 3 OS serial endpoint**:
   - Linux `dummy_hcd` + `configfs` CDC ACM gadget side (`/dev/ttyGS0`) → unmodified apps auto-discover `/dev/ttyACM0` at **Level 3**!
   - Linux `tty0tty` (`/dev/tnt0`) → unmodified apps open `/dev/tnt1`.
   - Windows user-provisioned signed virtual COM pair (`COM20` ↔ `COM21` via `SerialLoom`, `Eltima`, `FabulaTech`, or `HHD`) → unmodified Windows apps auto-discover `COM21` at **Level 2/3**!
3. **Never monkey-patch `pyserial`, `serialport-rs`, `libudev`, `IOKit`, or Windows `SetupAPI`** to fabricate fake Level 2/3 discovery.
4. **Surface capability levels explicitly** in `src/virtrig/hardware/catalog.json` and `virtrig hardware doctor` / `list` / `show`.
