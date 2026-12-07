# HID Device Virtualization (`docs/hardware/HID.md`)

**Category:** Human Interface Devices (USB/BLE Barcode Scanners, Keyboards, Sensors)  
**Last Verified:** `2026-12-07`  
**VirtRig Built-in Support:** Not implemented in core (security-sensitive OS input injection; cataloged for awareness & opt-in Linux `uhid` evaluation)

---

## 1. Key Distinction: HID-POS / Raw HID vs. Keyboard-Wedge Scanners

Industrial barcode scanners and HID peripherals operate in two very different modes:
1. **HID Keyboard Wedge:** Emulates USB keyboard keystrokes delivered directly to the OS desktop input queue (requires an active GUI/input session and carries high security risk if misused for input injection).
2. **USB HID-POS / Raw HID (`/dev/hidraw*`, `hidapi`):** Exchanges structured binary HID Input/Output/Feature reports with a specific application by VID/PID without injecting keystrokes into arbitrary desktop windows—far safer and cleaner for headless integration testing.

---

## 2. Candidate Solutions Evaluated

### 2.1 Linux `uhid` (User-Space HID Kernel Interface) — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel (`drivers/hid/uhid.c`, `CONFIG_UHID`), docs at <https://docs.kernel.org/hid/uhid.html>.
- **Platforms:** Linux only.
- **License:** `GPL-2.0` kernel subsystem; user-space `/dev/uhid` struct I/O has no license impact on Apache-2.0 applications.
- **Privileges:** Requires read/write permission on `/dev/uhid` (`root` or dedicated `udev` group rule).
- **Capabilities:** Allows a user-space process to supply any valid **USB/BLE HID Report Descriptor**, `vendor`/`product` IDs, and report streams. The Linux kernel creates genuine `/dev/hidraw*` (and `/dev/input/event*` for keyboard/mouse descriptors) device nodes discoverable by unmodified `hidapi` / `evdev` applications!
- **Security Caution:** Never inject desktop keyboard events unintentionally; prefer non-keyboard HID-POS / vendor-defined Usage Pages (`0xFF00`+) for headless testing.

### 2.2 Linux `uinput` — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel (`/dev/uinput`, `CONFIG_INPUT_UINPUT`).
- **Platforms:** Linux only.
- **Privileges:** Requires `/dev/uinput` write permission (`root` or `input` group).
- **Limitations:** Emulates Linux `evdev` input events only (keyboards, mice, gamepads)—does **not** create `/dev/hidraw*` devices or custom HID Report Descriptors, so raw `hidapi` clients cannot use it.

### 2.3 Windows Virtual HID Framework (`VHF`) & `ViGEmBus` — **`PARTIALLY VERIFIED` / `NOT APPLICABLE`**
- **Microsoft VHF (`Vhf.sys`):** Official Windows 10/11 kernel/UMDF framework for virtual HID sources (<https://learn.microsoft.com/en-us/windows-hardware/drivers/hid/virtual-hid-framework--vhf->). Requires compiling and **WHQL/attestation signing** a driver package—no unprivileged user-space API exists.
- **`nefarius/ViGEmBus`:** <https://github.com/nefarius/ViGEmBus> (`v1.22.0`, `4,216` stars, `BSD-3-Clause`) — **OFFICIALLY ARCHIVED / EOL (`2023-11-02`)** and scoped to gamepads only (`NOT APPLICABLE`).

### 2.4 macOS `IOHIDUserDevice` & `Karabiner-DriverKit-VirtualHIDDevice` — **`PARTIALLY VERIFIED`**
- **`IOHIDUserDevice`:** Apple IOKit API for creating virtual HID devices from user space, gated by restricted Apple entitlements (`com.apple.developer.hid.virtual.device`, requiring explicit Apple entitlement approval and provisioning).
- **`pqrs-org/Karabiner-DriverKit-VirtualHIDDevice`:** <https://github.com/pqrs-org/Karabiner-DriverKit-VirtualHIDDevice> (`v8.9.0`, `2026-11-23`, `373` stars, `Unlicense`)—actively maintained, notarized macOS DriverKit virtual keyboard/pointing device (`dext`). Requires user System Extension approval and targets keyboard/mouse events rather than arbitrary vendor-defined HID-POS devices.

---

## 3. VirtRig Position

- **Do NOT implement keyboard-injection tools or ship unsigned HID drivers.**
- **Best future opt-in path (Linux):** An optional `/dev/uhid` HID-POS/raw-HID provider (strictly opt-in, vendor-defined Usage Page by default, explicit user permission on `/dev/uhid`, zero FIDO2/U2F/WebAuthn Usage Page `0xF1D0` impersonation).
- **Practical cross-platform alternative for barcode scanners:** Many industrial barcode scanners support **USB-CDC / RS-232 serial** or **TCP raw socket** modes alongside HID—VirtRig's `generic_tcp` adapter over `pty` (Linux/macOS) or `tcp` (all platforms) already simulates those interfaces today without privileged HID APIs.
