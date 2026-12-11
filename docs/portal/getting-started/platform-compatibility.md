---
description: "Verified Linux, macOS, and Windows platform compatibility matrix for VirtRig v0.6.0 stable and v0.7.0-rc.1 Virtual Printing Lab (ZPL, ESC/POS, and driverless IPP)."
---
# Platform Compatibility & Honest Boundaries

VirtRig runs across **Linux, macOS, and Windows** on Python `3.11`, `3.12`, and `3.13`, but operating-system kernel architectures differ sharply for virtual serial ports, CAN buses, USB, and Bluetooth. This page documents verified reality—never inflated claims.

---

## Operating System Support Matrix

| Feature / Transport | Linux | macOS | Windows | Verified In |
| :--- | :---: | :---: | :---: | :--- |
| **Local TCP (`transport.type: tcp`)** | Full | Full | Full | CI 13/13 (`3.11`–`3.13`) + 60m soaks + 5-language TCP interop |
| **POSIX PTY (`transport.type: pty`)** | Full (L1) | Full (L1) | **Unsupported** *(clear `RuntimeError`)* | CI + 7-language serial interop (`0/7` auto-discovered) |
| **External Serial (`transport.type: serial`, `v0.6.0+`)** | Verified (POSIX) | Verified (POSIX) | **Experimental** *(Win32 prototypes & `CancelIoEx` unit-tested; live signed COM bench open in [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19))* | `test_serial_port_transport.py` |
| **Linux SocketCAN (`transport.type: socketcan`, `v0.6.0+`)** | Verified (`vcan0` Classical CAN) | **Unsupported** *(clear `RuntimeError`)* | **Unsupported** *(clear `RuntimeError`)* | CI Interop (`can-utils`, `python-can 4.6.1`, Tutorial 3) |
| **Hardware Catalog & Doctor (`virtrig hardware`, `v0.6.0+`)** | Full | Full | Full | CI 13/13 + isolated PyPI acceptance |
| **`pytest11` Plugin & `SyncSimulationHarness`** | Full | Full | Full | CI (`pytest 8.x/9.x`, `Mode.STRICT` & `Mode.AUTO`) |
| **Virtual Printing Lab — ZPL II & ESC/POS (`virtrig[printing]`, `v0.7.0-rc.1`)** | Full (TCP & PTY) | Full (TCP & PTY) | Full (TCP; PTY unsupported) | Cross-platform CI (`ubuntu`/`macos`/`windows`), `1,000` ZPL + `1,000` ESC/POS stress |
| **Document Renderer — PDF / PWG Raster / PNG (`virtrig[printing-ipp]`, `v0.7.0-rc.1`)** | Full | Full | Full | Cross-platform CI (`pypdfium2` + `Pillow` prebuilt wheels) |
| **Live Virtual IPP Server (`VirtualIppPrinter` via CUPS `ippeveprinter`, `v0.7.0-rc.1`)** | Full L1 (`cups-ipp-utils`) | Full L1 (inbox `/usr/bin/ippeveprinter`) | **Unsupported natively** *(use WSL2/Linux container)* | Live macOS & Ubuntu CI (`ipptool` + `pyipp` + `100` multi-page IPP stress) |
| **Native OS Driverless Queues & Discovery (`CupsQueueManager`, `virtrig printing`, `main`)** | **Verified L2** (`lpadmin -m everywhere`, `lp`/`lpr`/`cancel`) & **Opt-In L3** (`avahi-daemon` + `ippfind`) | **Verified L2** (`lpadmin -m everywhere`, `lp`/`lpr`/`cancel`; GUI dialogs & L3 unverified) | **Client L1/L2 Unverified** *(Microsoft IPP Class Driver PowerShell guide; Draft 24)* | Disposable Linux & macOS CI Run [`#48712669512`](https://github.com/WIKKIwk/VirtRig/actions/runs/48712669512) |

---

## Virtual Serial Capability Levels (`L1` / `L2` / `L3`)

VirtRig classifies virtual hardware providers by how unmodified client applications discover and open them:

| Level | Meaning | Typical Providers |
| :--- | :--- | :--- |
| **L1 — Explicit Path / Endpoint** | Unmodified applications open a known path or port (`127.0.0.1:5020`, `/dev/pts/4`, `/dev/ttys004`), but OS enumeration APIs (`pyserial.tools.list_ports`, `QSerialPortInfo`, `SerialPort.list()`) do **not** auto-discover it. | `virtrig-tcp`, `virtrig-pty`, `socat-pty`, `ser2net` |
| **L2 — OS Enumerated Port** | Appears in standard OS enumeration APIs (`/sys/class/tty/*/device`, `HKLM\...\SERIALCOMM`, `vcan0` in `/sys/class/net`), without full USB descriptor metadata. | `linux-tty0tty`, `virtrig-socketcan` (`vcan0`), standard UMDF2 virtual COM |
| **L3 — Full OS Metadata & Hotplug** | Appears in OS enumeration with USB VID/PID/serial descriptors, `/dev/serial/by-id/*` or SetupAPI friendly names, and genuine unplug/replug lifecycle events. | Linux `dummy_hcd` + `configfs` `f_acm` ([Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20)), WHLK-signed USB/IP CDC ACM (`SerialLoom` / `usbip-win2`, [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19)) |

---

## Explicitly Unsupported Capabilities

VirtRig intentionally does **not** implement or bundle:
- **Unsigned Windows kernel drivers (`com0com`):** Fails with Device Manager Error Code 52 under Windows 11 Secure Boot + HVCI unless OS security is disabled (`TESTSIGNING ON`), which VirtRig forbids.
- **macOS arbitrary synthetic USB via DriverKit:** Apple's DriverKit does not provide a general software-only virtual USB host controller analogous to Linux `dummy_hcd`.
- **Electrical bus physics:** No RS-232/RS-485 baud-rate timing, parity/framing electrical errors, Modbus RTU `t3.5` silence windows, or CAN differential transceiver bus-off silicon.
- **Physical-wire MITM proxying:** VirtRig records and replays *simulated* device traffic (or imports authorized `tshark -T json` captures); it is not an inline wiretap proxy.
- **GUI dashboards or vendor PLC ladder runtimes.**
