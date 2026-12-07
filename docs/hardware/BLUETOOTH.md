# Bluetooth & BLE Virtualization (`docs/hardware/BLUETOOTH.md`)

**Category:** Bluetooth Classic & Bluetooth Low Energy (BLE / GATT)  
**Last Verified:** `2026-12-07`  
**VirtRig Built-in Support:** Not implemented in core (evaluated for future optional Linux/cross-platform provider recipes)

---

## 1. Platform Reality Check

Whether an unmodified application can discover and talk to a virtual Bluetooth device through standard OS Bluetooth APIs varies dramatically by operating system:

| Platform | Virtual HCI / Controller Emulation? | Unmodified Local App Discovery via OS Stack? | Notes |
| :--- | :---: | :---: | :--- |
| **Linux (BlueZ)** | **Yes** (`/dev/vhci` + `btvirt` / `Bumble` / `rootcanal`) | **Yes** — BlueZ exposes virtual controllers as real `hci0`/`hci1` devices over D-Bus (`org.bluez`) | Requires `hci_vhci` kernel module + `/dev/vhci` access (`root` or udev group) + `bluetoothd` |
| **macOS** | **No** public virtual HCI controller API | **No** local loopback discovery without two physical BLE radios | `CoreBluetooth` `CBPeripheralManager` advertises over the *physical* Mac Bluetooth radio to *other* devices, not as an offline software loopback in headless CI |
| **Windows** | **No** public unprivileged virtual HCI API | **No** offline software loopback without physical Bluetooth adapter | `Windows.Devices.Bluetooth.GenericAttributeProfile.GattServiceProvider` uses the physical Bluetooth adapter (advertising to external centrals); virtual HCI requires a WHQL-signed KMDF driver |

---

## 2. Candidate Solutions Evaluated

### 2.1 Linux BlueZ Virtual HCI (`/dev/vhci` + `btvirt`) — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel (`drivers/bluetooth/hci_vhci.c`, `CONFIG_BT_HCIVHCI`) + BlueZ <https://github.com/bluez/bluez> (`5.88`, `2026-11-05`, `1,193` stars, `GPL-2.0`).
- **Platforms:** Linux only.
- **Privileges:** `root` (or `bluetooth` group/udev rule granting access to `/dev/vhci`) + `bluetoothd` service.
- **Capabilities:** `btvirt -l2` creates paired virtual Bluetooth controllers (`hci0` and `hci1`) inside the Linux kernel. One controller can host a BLE GATT peripheral while an unmodified application (using BlueZ D-Bus, `bleak`, Qt Bluetooth, or `bluetoothctl`) scans, discovers, connects, and reads/writes characteristics on the second virtual controller—completely without physical Bluetooth hardware!
- **Limitations:** Linux-only; requires kernel `hci_vhci` module and `bluetoothd` (often absent in minimal Docker containers without host/nested D-Bus).

### 2.2 Google `Bumble` (Python Bluetooth Stack & Virtual Controller Bridge) — **`PARTIALLY VERIFIED`**
- **Source:** <https://github.com/google/bumble> (`v0.0.237`, `2026-11-10`, `599` stars, `Apache-2.0`).
- **Platforms:** Cross-platform Python (`3.10+`) for stack/GATT simulation; integrates with Linux `/dev/vhci`, Google `rootcanal`, TCP/UDP HCI transports, and WebSockets.
- **License:** **`Apache-2.0`** — directly license-compatible with VirtRig!
- **Capabilities:** Full Python BLE GATT server/client, advertising, pairing, L2CAP, and HCI controller/bridge (`bumble-hci-bridge`). Can attach a virtual BLE peripheral to Linux BlueZ via `vhci` or link two simulated endpoints over `rootcanal`/TCP without root.
- **Limitations:** Still needs Linux `/dev/vhci` + BlueZ for *unmodified* OS Bluetooth apps to see the device; pure TCP/rootcanal mode works cleanly in unprivileged CI when both sides use Bumble/rootcanal transports.

### 2.3 Google `rootcanal` (Virtual Bluetooth Controller Simulator) — **`PARTIALLY VERIFIED`**
- **Source:** <https://github.com/google/rootcanal> (`v1.13.0`, `2026-10-05`, `34` stars, `Apache-2.0`).
- **Platforms:** Linux, macOS (and Android Emulator backend).
- **Capabilities:** Simulates virtual Bluetooth Classic & BLE link-layer controllers and RF topology over TCP/Unix sockets; pairs directly with Google `Bumble`, Android Emulator, and QEMU.
- **Limitations:** Does not inject a virtual controller into macOS CoreBluetooth or Windows Bluetooth stacks; best suited for Linux `vhci`, Android Emulator, or Bumble-to-Bumble CI tests.

### 2.4 BLE GATT Peripheral Tools (`bluez-peripheral`, `bless`, `bleno`) — **`PARTIALLY VERIFIED` / `NOT APPLICABLE`**
- **`bluez-peripheral` (Linux BlueZ D-Bus GATT):** Registers GATT services/advertisements on an existing BlueZ adapter (`hci0`) over D-Bus (`org.bluez.GattManager1`, `LEAdvertisement1`). When paired with Linux `/dev/vhci` (`btvirt -l2`), unmodified BlueZ/`bleak` central apps on `hci1` can scan and connect to the virtual peripheral on `hci0`.
- **`bless` (Python) & `bleno` (Node.js):** Wrap OS peripheral APIs (BlueZ D-Bus on Linux, CoreBluetooth `CBPeripheralManager` on macOS, WinRT `GattServiceProvider` on Windows). Legacy `bleno` is largely unmaintained (community forks exist). On macOS and Windows, both require a **physical Bluetooth radio** and cannot create an offline loopback controller for local unmodified-app discovery on the same host.

---

## 3. Unmodified App Discovery Matrix & P2 Integration Proposal

| Mechanism | Unmodified App Discovery via Standard OS Bluetooth Stack? | Offline Loopback (No Physical Radio)? | VirtRig Milestone 10 Status |
| :--- | :---: | :---: | :--- |
| **Linux BlueZ `/dev/vhci` + `btvirt` + `Bumble`/`bluez-peripheral`** | **Yes (Level 3)** — unmodified `bleak`, Qt Bluetooth, BlueZ D-Bus clients discover virtual GATT peripherals | **Yes** (paired virtual `hci0`/`hci1` in kernel) | **P2 Proposal Only** (`virtrig[bluetooth]` reusing `google/bumble` `Apache-2.0`) |
| **Google `Bumble` + `rootcanal` (TCP/Unix HCI)** | **No** *(requires Bumble/rootcanal/Android Emulator clients, not macOS CoreBluetooth or Windows WinRT)* | **Yes** (fully unprivileged CI) | **P2 Proposal Only** (unprivileged CI backend for `virtrig[bluetooth]`) |
| **macOS `CBPeripheralManager` / Windows `GattServiceProvider`** | Only to *external* physical central devices over real RF | **No** (requires physical radio) | **Not Applicable** for headless offline CI |

- **Milestone 10 Scope Boundary:** VirtRig does **not** implement custom Bluetooth stacks, HCI drivers, or privileged BlueZ services. **Google `Bumble` (`Apache-2.0`)** remains the top evidence-based P2 integration proposal (`virtrig[bluetooth]`) for a future milestone (`v0.7.0+`).
