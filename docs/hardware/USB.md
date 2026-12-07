# USB Device Virtualization (`docs/hardware/USB.md`)

**Category:** Virtual USB Devices, Host/Device Controllers & Descriptors  
**Last Verified:** `2026-12-07`  
**VirtRig Built-in Support:** Not implemented in core (OS-privileged kernel subsystems; cataloged for discovery & future Linux-first provider integration)

---

## 1. Fundamental Architecture Constraints

Emulating a real OS-enumerated USB device (with custom `idVendor`/`idProduct`, USB descriptors, endpoints, and Control/Bulk/Interrupt transfers visible to unmodified vendor SDKs and `libusb`) requires injecting a virtual device into the operating system's **USB Host Controller stack**. Unlike local TCP sockets or POSIX PTYs, **no mainstream OS allows unprivileged user-space processes to create arbitrary kernel-enumerated USB devices**.

| Platform | Kernel / System Subsystem | Privileges & Signing Required | Synthetic USB Device Creation? |
| :--- | :--- | :--- | :--- |
| **Linux** | `dummy_hcd` + `configfs` + `FunctionFS` (or `raw-gadget`) | **`root` / `CAP_SYS_ADMIN`** + kernel modules (`CONFIG_USB_DUMMY_HCD`, `CONFIG_USB_CONFIGFS`, `CONFIG_USB_FUNCTIONFS`) | **Yes** — full VID/PID, CDC ACM, HID, bulk/interrupt/control, hotplug attach/detach |
| **Linux** | `USB/IP` (`vhci_hcd` kernel client + user-space TCP server) | **`root`** to load `vhci_hcd` and attach via `/sys/devices/platform/vhci_hcd.0/attach` | **Yes** — user-space server can speak USB/IP TCP protocol to `vhci_hcd` |
| **Linux** | `umockdev` (`LD_PRELOAD` test wrapper) | **Unprivileged** | **Mock only** — intercepts `sysfs`/`udev`/`ioctl` for unit tests; does not create real kernel USB devices |
| **Windows** | **UDE (`UdeCx` KMDF)** (e.g., `usbip-win2` / WDK UDE sample) | **Administrator + WHQL / Attestation-signed kernel driver** (or Test Signing Mode) | **Yes with signed driver**, blocked under Secure Boot without WHQL signature |
| **macOS** | **DriverKit (`IOUserUSBHostDevice`)** | **Apple Developer ID + Apple-approved `com.apple.developer.driverkit.transport.usb` entitlement + user System Extension consent** | **Host-driver focused** (binds physical VIDs); creating arbitrary virtual USB host controllers is not exposed as an unprivileged public API |
| **Cross-platform VM** | **QEMU virtual USB** (`usb-serial`, `usb-hid`, `usb-host`, `usb-redir`) | User-space VM (KVM/HVF optional) | **Yes inside guest OS** (requires running a VM) |

---

## 2. Candidate Solutions Evaluated

### 2.1 Linux USB Gadget Framework (`dummy_hcd` + `configfs` + `FunctionFS`) — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel (`drivers/usb/gadget/udc/dummy_hcd.c`, `drivers/usb/gadget/configfs.c`, `drivers/usb/gadget/function/f_fs.c`); docs at <https://docs.kernel.org/usb/gadget_configfs.html> and <https://docs.kernel.org/usb/functionfs.html>.
- **License:** `GPL-2.0` (Linux kernel; user-space configfs/FunctionFS I/O has no license contamination for Apache-2.0 VirtRig).
- **Capabilities:**
  - Custom USB `idVendor`, `idProduct`, `bcdDevice`, manufacturer/product/serial strings.
  - Built-in kernel functions: **CDC ACM** (`/dev/ttyACM*` serial!), **HID** (`/dev/hidraw*`), Mass Storage, ECM/RNDIS networking.
  - **FunctionFS (`f_fs`)** exports arbitrary Control, Bulk, and Interrupt endpoints to user space so Python/C/Go programs can respond to unmodified `libusb` / vendor SDK clients.
  - Virtual attach/detach by writing/clearing the `UDC` attribute in `/sys/kernel/config/usb_gadget/<name>/UDC`.
- **Known Limitations:**
  - Many cloud CI kernels (including default Azure/Ubuntu hosted GitHub Actions kernels) do **not** ship `dummy_hcd.ko` in `linux-image-azure` without `linux-modules-extra-*` or custom kernel builds.
  - Requires `root` (`CAP_SYS_ADMIN`) to load `dummy_hcd`, mount `configfs`, and bind UDCs.

### 2.2 Linux `USB Raw Gadget` (`xairy/raw-gadget`) — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel (`CONFIG_USB_RAW_GADGET`, since Linux 5.7) + examples at <https://github.com/xairy/raw-gadget> (`536` stars, pushed `2026-01-26`, `GPL-2.0` kernel module).
- **Capabilities:** Exposes `/dev/raw-gadget` `ioctl` interface delivering raw USB SETUP/control/bulk/interrupt packets directly to user space (widely used by `syzkaller` and `usbproxy`).
- **Limitations:** Requires `dummy_hcd` + `raw_gadget` kernel modules and `root`; lower-level than `configfs`+`FunctionFS` (user space must handle full USB enumeration state machine).

### 2.3 Linux `USB/IP` (`vhci_hcd` + User-Space Virtual Device Server) — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel (`drivers/usb/usbip/vhci_hcd.c`, `GPL-2.0`); protocol spec at <https://docs.kernel.org/usb/usbip_protocol.html>.
- **Capabilities:** Because `vhci_hcd` speaks a documented TCP protocol (`port 3240`), an Apache-2.0 user-space process (such as a future VirtRig provider) can emulate a virtual USB device over `127.0.0.1` and attach it into Linux's kernel USB stack via `usbip attach -r 127.0.0.1 -b <busid>`—supporting custom VID/PID, descriptors, CDC ACM, HID, and bulk/interrupt endpoints without writing a kernel driver!
- **Limitations:** Requires `vhci_hcd` kernel module (`linux-modules-extra`) and `root` (`CAP_SYS_ADMIN`) for `usbip attach`/`detach`; cleartext protocol (bind strictly to `127.0.0.1`).

### 2.4 `umockdev` (Linux Userspace Device Mocking) — **`PARTIALLY VERIFIED`**
- **Source:** <https://github.com/martinpitt/umockdev> (`v0.20.0`, `2026-11-15`, `360` stars, `LGPL-2.1`).
- **Privileges:** **Unprivileged** (no root, no kernel modules).
- **Capabilities & Limitations:** Records and replays `sysfs`/`udev` device trees and USB `ioctl` traces via `LD_PRELOAD` (`umockdev-wrapper`). Widely used in GNOME, `libgphoto2`, `upower`, and `fwupd` CI suites. Does **not** create real kernel USB devices or work with statically linked binaries or non-Linux OSes.

### 2.5 Windows `usbipd-win` & `usbip-win2` / Microsoft UDE — **`PARTIALLY VERIFIED` / `NOT APPLICABLE`**
- **`dorssel/usbipd-win`** (<https://github.com/dorssel/usbipd-win>, `v5.3.0`, `2025-10-11`, `6,367` stars, `GPL-3.0`): **`NOT APPLICABLE`** for synthetic virtual USB devices—it is a Windows server that shares *physical* Windows USB hardware into WSL2/Linux.
- **`vadimgrn/usbip-win2`** (<https://github.com/vadimgrn/usbip-win2>, `v.0.9.8.1`, `2026-09-27`, `1,782` stars, `BSD-2-Clause`): **`PARTIALLY VERIFIED`**—implements a real Windows **UDE (`UdeCx`)** USB/IP client driver (`usbip2_ude.sys`). However, installing unsigned builds on Windows 11 requires Test Signing Mode, and production distribution requires WHQL attestation signing.
- **Microsoft UDE (`UdeCx`) Samples:** <https://github.com/microsoft/Windows-driver-samples> (`usb/UdeCx`, `MS-PL`)—reference source only; no pre-signed binaries.

### 2.6 macOS DriverKit (`IOUserUSBHostDevice`) — **`UNSUPPORTED` (for arbitrary virtual USB devices)**
- **Source:** Apple DriverKit / `USBDriverKit` documentation.
- **Limitations:** DriverKit extensions (`dext`) require an Apple Developer ID, Apple-granted `com.apple.developer.driverkit.transport.usb` entitlement bound to specific Vendor IDs, and interactive System Extension user approval. It is designed for writing user-space drivers for *physical* USB devices rather than injecting arbitrary synthetic USB devices into macOS's USB host stack.

---

## 3. Security Policy & Integration Outlook

- **Security:** Virtual USB emulation must **never** be used to impersonate FIDO2/WebAuthn security keys, smart cards, HSMs, or trusted identity dongles (see [`SECURITY_AND_PRIVILEGES.md`](SECURITY_AND_PRIVILEGES.md)).
- **Best Future VirtRig Path:** On Linux, a user-space **USB/IP virtual device server** (speaking to user-attached `vhci_hcd` on `127.0.0.1`) or **`configfs` + `FunctionFS`** provider (when `dummy_hcd` is present) offers the cleanest Apache-2.0-compatible integration with zero custom kernel modules. On macOS/Windows, recommend Linux containers/VMs (or QEMU) for kernel-level USB testing.
