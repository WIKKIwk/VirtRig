# Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery and hotplug lifecycle

**Difficulty:** Advanced  
**Target Expertise:** Linux Kernel / Sysfs / Udev, Rust (`serialport-rs`), Java (`jSerialComm`), Node.js (`serialport`), Python (`pyserial`)  
**Recommended GitHub Labels:** `help wanted`, `testing`, `documentation`

---

## Actual Developer Problem
VirtRig's Milestone 10 transparent port audit (`docs/research/TRANSPARENT_PORT_DISCOVERY.md`) confirmed that POSIX PTYs (`/dev/pts/N`) achieve **Level 1** open-by-path compatibility across 7 languages, but `0/7` standard serial enumeration APIs auto-discover PTYs because PTYs lack `/sys/class/tty/*/device` bus parents and USB descriptors. Upstream source analysis shows that Linux's mainline **`dummy_hcd` + `configfs` USB Gadget `acm.gs0`** creates a genuine kernel USB CDC ACM pair (`/dev/ttyGS0` ↔ `/dev/ttyACM0` + `/dev/serial/by-id/*`) with custom VID/PID/serial descriptors and real `udev` add/remove hotplug events—achieving **Level 3** automatic discovery across all major serial libraries. However, GitHub Actions Azure kernels omit `dummy_hcd.ko`, so live end-to-end verification with VirtRig `transport.type: serial` requires a local Linux host or VM with `CONFIG_USB_DUMMY_HCD=m`.

## Evidence and Verified Source URLs
- [`docs/research/TRANSPARENT_PORT_DISCOVERY.md`](../research/TRANSPARENT_PORT_DISCOVERY.md) — Upstream source audit of `pyserial`, `serialport-rs`, `@serialport/bindings-cpp`, `jSerialComm`, and `.NET` sysfs/udev discovery rules.
- [`serialport/serialport-rs#243`](https://github.com/serialport/serialport-rs/issues/243) — Real upstream Linux USB gadget serial port compatibility issue (`Not a typewriter` ioctl edge case).
- [`pyserial/pyserial#893`](https://github.com/pyserial/pyserial/pull/893) — Preserving USB VID/PID details on Linux `/dev/serial/by-id/*` symlinks.
- [`Fazecast/jSerialComm#567`](https://github.com/Fazecast/jSerialComm/issues/567) — Linux symlink/device discovery behavior in `jSerialComm`.
- [`src/virtrig/transport/serial_port.py`](../../src/virtrig/transport/serial_port.py) — Built-in `SerialPortTransport` designed to attach to `/dev/ttyGS0`.

## Why This Task Matters
Embedded and IoT developers frequently need to test USB-serial auto-detection (matching a device by `VID:PID`, manufacturer string, or serial number) and physical cable unplug/replug recovery (`UDC` unbind/rebind) in automated test suites without physical USB hardware.

## Current VirtRig Behavior
`linux-usb-cdc-acm-gadget` is documented as `PARTIALLY VERIFIED` in `src/virtrig/hardware/catalog.json` and `docs/hardware/SERIAL.md`, and `virtrig hardware doctor` already checks for `dummy_hcd` and `/sys/kernel/config/usb_gadget`. Live round-trip + hotplug evidence with `SerialPortTransport` attached to `/dev/ttyGS0` is not yet recorded.

## Relevant Files and Architecture
- `docs/hardware/LINUX_USB_CDC_ACM_RECIPE.md` (new guide) or `docs/audits/LINUX_CDC_ACM_DISCOVERY_VERIFICATION.md` — Reproducible `configfs` setup/teardown script, observed `udev` & VID/PID enumeration results, and `SerialPortTransport` round-trip logs.
- `src/virtrig/hardware/catalog.json` — Update `linux-usb-cdc-acm-gadget` `independent_test_evidence` and `verification_status` based on actual verified results.
- `src/virtrig/transport/serial_port.py` — Fix any genuine gadget-side `termios`/disconnect bug uncovered (e.g., handling `ENOTTY` / `EIO` cleanly on `UDC` unbind).

## Suggested Proven Solution or Reference Implementation
On a local Linux workstation or VM (Debian/Ubuntu/Fedora/Arch generic kernel with `dummy_hcd` and `libcomposite` modules):
1. Document a clean, reversible `configfs` USB CDC ACM gadget script binding `acm.gs0` to `dummy_udc.0` with a test VID/PID (e.g., Linux Foundation `0x1d6b` / test PID) and serial string, creating `/dev/ttyGS0` (gadget side) and `/dev/ttyACM0` (host side).
2. Attach VirtRig (`transport.type: serial`, `port: /dev/ttyGS0`, `protocol: mt_sics` or `modbus_rtu`) as an unprivileged user (using appropriate group permissions on `/dev/ttyGS0`).
3. Verify automatic **Level 3** discovery (port path, VID, PID, serial string, `/dev/serial/by-id/*`) and live protocol round-trip across at least 3 independent clients (`pyserial`, `serialport-rs`, `Node.js serialport`, and/or `jSerialComm`).
4. Test hotplug unplug/replug by unbinding and rebinding `UDC` (`echo "" > UDC` then `echo "dummy_udc.0" > UDC`) and record exact client + VirtRig recovery behavior and clean teardown (`rmdir` cleanup leaving zero dangling gadgets).

## Explicit Scope and Non-Goals
- **In scope:** Reproducible setup/teardown guide, multi-language Level 3 discovery and hotplug audit, catalog evidence update, and any minimal `SerialPortTransport` disconnect-handling fix if needed.
- **Non-goals:** Do **not** embed `sudo` or `modprobe` commands inside `src/virtrig/`; do **not** claim cloud Azure CI support when `dummy_hcd.ko` is absent; do **not** impersonate copyrighted commercial vendor USB VIDs/PIDs in examples.

## Required Environment and Dependencies
- Local Linux host or VM with `dummy_hcd.ko` and `libcomposite.ko` (`modinfo dummy_hcd`).
- Python 3.11+ (`virtrig` + `pyserial`) plus at least two additional serial client toolchains (Rust/Node/Java/Go).

## Measurable Acceptance Criteria
1. Audit records exact Linux kernel version (`uname -r`), `lsusb` descriptor output, `/dev/serial/by-id/*` symlink, and automatic discovery output (`VID`/`PID`/serial) from >= 3 independent clients.
2. Live protocol round-trip (`mt_sics` or `modbus_rtu`) succeeds through `/dev/ttyGS0` ↔ `/dev/ttyACM0`.
3. `UDC` unbind/rebind hotplug behavior and clean teardown (zero orphaned gadgets or FD leaks) are documented honestly.
4. `uv run pytest tests/test_hardware_catalog.py -v` passes cleanly.

## Required Tests
- Live local Linux execution logs included in the audit document.
- Cross-platform repo checks (`uv run pytest -v`, `uv run ruff check .`, `uv run mypy src tests`).

## Platform Limitations
- Linux only (`dummy_hcd` + `configfs` USB gadget subsystem). Not supported on macOS, Windows, or cloud kernels compiled without `CONFIG_USB_DUMMY_HCD`.

## Security and Privilege Restrictions
- Kernel module loading and `configfs` gadget creation require root/`CAP_SYS_ADMIN` during host provisioning; VirtRig runtime itself must run unprivileged.
- Use only reserved/test USB Vendor IDs (`0x1d6b` Linux Foundation test range or `0x1209` pid.codes test range), never impersonate third-party commercial security tokens or hardware dongles.
