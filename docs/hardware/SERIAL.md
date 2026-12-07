# Serial Port Virtualization (`docs/hardware/SERIAL.md`)

**Category:** Serial / UART / Virtual COM Interfaces  
**Last Verified:** `2026-12-07`  
**VirtRig Built-in Support:** `PosixPtyTransport` (`transport.type: pty`, Level 1 on Linux & macOS), `SerialPortTransport` (`transport.type: serial`, attaches to any user-configured OS serial endpoint on Linux/macOS/Windows for Level 1–3 bridging), and `AsyncioTcpTransport` (`modbus_rtu` over TCP, Linux/macOS/Windows)  
**Deep Research Reports:** [`TRANSPARENT_PORT_DISCOVERY.md`](../research/TRANSPARENT_PORT_DISCOVERY.md) · [`WINDOWS_VIRTUAL_COM_PROVIDERS.md`](../research/WINDOWS_VIRTUAL_COM_PROVIDERS.md)

---

## 1. Genuine OS Serial Endpoints vs. TCP Substitutes

Developers testing serial applications face a fundamental distinction:

| Mechanism | Creates OS Serial Device Node? | Discoverable via OS Port Enumeration (`list_ports.comports()`)? | Unmodified Serial Client Compatible? |
| :--- | :---: | :---: | :--- |
| **POSIX PTY (`pty.openpty()` / VirtRig `pty`)** | Yes (`/dev/pts/N`, `/dev/ttysNNN`, or symlink) | **No** *(verified empirically: macOS `IOKit` and Linux `sysfs/udev` exclude PTYs)* | **Yes**, when port path/symlink is passed via config/CLI/env |
| **Linux `tty0tty` kernel null-modem** | Yes (`/dev/tnt0`–`/dev/tnt7`) | Partial (`/sys/class/tty/tnt*`; not USB-VID/PID) | **Yes** (requires root + out-of-tree kernel module build) |
| **Windows `com0com` / `VirtualSerial2` / commercial VSP** | Yes (`COMx` / `CNCA0`–`CNCB0`) | **Yes** (`SetupAPI` / `Win32_SerialPort`) | **Yes**, but requires **WHQL/attestation-signed driver** on Win 10/11 |
| **RFC 2217 (`ser2net` / `rfc2217://`)** | **No** (TCP/Telnet protocol) | No | Only clients supporting RFC 2217 URLs (e.g., `pyserial`) |
| **Raw TCP (`socket://` / RTU-over-TCP)** | **No** (TCP socket) | No | Only clients supporting TCP / RTU-over-TCP endpoints |

---

## 2. Candidate Solutions Evaluated

### 2.1 POSIX Pseudo-Terminals (`pty.openpty()` + `tty.setraw()`) — **`VERIFIED`**
- **Source:** Python Standard Library (`pty`, `tty`, `termios`, `os`), POSIX.1-2008 (`posix_openpt`, `grantpt`, `unlockpt`).
- **Platforms:** Linux, macOS (`UNSUPPORTED` on Windows).
- **License:** PSF-2.0 (built into Python stdlib; zero external dependencies).
- **Privileges:** **Unprivileged user space** (no root, no kernel modules, no driver signing).
- **VirtRig Integration:** Built-in `PosixPtyTransport` (`transport.type: pty`, optional `options.symlink`).
- **Capabilities:**
  - Real OS character device node (`/dev/pts/N` on Linux, `/dev/ttysNNN` on macOS) + deterministic symlink path.
  - Accepts standard `termios` calls (`tcgetattr`, `cfsetispeed`/`cfsetospeed`, `tcsetattr`, `tcflush`, `rtscts=True/False`) without error.
  - Works transparently with unmodified `pyserial`, `pymodbus` `ModbusSerialClient`, C11 `termios`, and Node.js `fs` clients across repeated disconnect/reconnect cycles.
- **Verified Limitations:**
  - **Not listed by standard hardware port enumerators:** `pyserial.tools.list_ports.comports()` on macOS (`IOSerialBSDClient`) and Linux (`udev`/`/sys/class/tty`) does **not** return `/dev/ttysNNN`, `/dev/pts/N`, or symlinks. Applications must accept an explicit port path.
  - **No electrical UART physics:** Baud-rate pacing, parity bit errors, stop-bit framing glitches, RS-485 bus contention, `t3.5` silence timers, and hardware modem-control pin interrupts (`CTS`/`DSR`/`DCD`/`RI`) are not emulated.

### 2.2 `socat` Virtual PTY Pairs — **`VERIFIED`**
- **Source:** <http://www.dest-unreach.org/socat/> (latest `v1.8.1.3`, 2026).
- **Platforms:** Linux, macOS (and WSL).
- **License:** `GPL-2.0` (CLI composition only; do **not** embed GPL code in Apache-2.0 VirtRig core).
- **Privileges:** Unprivileged (when symlink is inside a user-writable directory such as `/tmp`).
- **Role vs. VirtRig:** `socat -d -d pty,raw,echo=0,link=/tmp/vser0 pty,raw,echo=0,link=/tmp/vser1` creates a passive null-modem pipe between two user processes. VirtRig's built-in `PosixPtyTransport` eliminates the external `socat` process when VirtRig itself is the simulated device, while `socat` remains useful for bridging external third-party simulators or capturing hex dumps (tracked for community contribution in [Issue #6](https://github.com/WIKKIwk/VirtRig/issues/6)).

### 2.3 Linux `tty0tty` Kernel Null-Modem — **`PARTIALLY VERIFIED`**
- **Source:** <https://github.com/lcgamboa/tty0tty> (`v1.4`, pushed `2026-09-13`, `87` stars) and <https://github.com/freemed/tty0tty> (`379` stars, pushed `2026-04-09`).
- **Platforms:** Linux only.
- **License:** `GPL-2.0`.
- **Privileges & Install:** Requires Linux kernel headers, out-of-tree DKMS/module build, `root` (`insmod`/`modprobe`), and MOK enrollment if Secure Boot is enabled.
- **Capabilities vs. PTY:** Provides paired `/dev/tnt0`–`/dev/tnt7` devices with simulated modem-control line cross-wiring (DTR↔DSR, RTS↔CTS) that appear in `/sys/class/tty/`.
- **VirtRig Position:** Optional user-managed OS facility only—VirtRig will never build or load kernel modules automatically.

### 2.4 `com0com` (Windows Null-Modem Emulator) — **`UNSUPPORTED` (for modern Secure Boot Windows)**
- **Source:** <https://sourceforge.net/projects/com0com/> (`v3.0.0.0` core; various community forks).
- **Platforms:** Windows.
- **License:** `GPL-2.0`.
- **Why `UNSUPPORTED` for VirtRig bundling/automation:**
  - Kernel-mode driver lacking modern Microsoft Hardware Dev Center (WHQL/Attestation) signatures required by Windows 10 (1607+) and Windows 11 with Secure Boot / Core Isolation (HVCI).
  - Unsigned installs fail with **Code 52** unless the user disables Driver Signature Enforcement or enables Test Signing Mode—an unacceptable security compromise prohibited by VirtRig's security policy.
  - `GPL-2.0` license is also incompatible with embedding into Apache-2.0 distributions.

### 2.5 Microsoft `VirtualSerial2` (Official UMDF2 Sample) — **`PARTIALLY VERIFIED` (Reference Only)**
- **Source:** <https://github.com/microsoft/Windows-driver-samples> (`serial/VirtualSerial2/`, pushed `2026-12-03`, `7,950` stars).
- **Platforms:** Windows 10/11.
- **License:** `MS-PL` (permissive).
- **Architecture:** User-Mode Driver Framework 2 (**UMDF 2**)—safer than kernel-mode `com0com` because driver crashes do not cause BSODs.
- **Critical Limitation:** Microsoft distributes **source code only**, never pre-signed binaries. Deploying on standard Windows 11 requires compiling with Visual Studio + WDK, an EV code-signing certificate, and Microsoft Hardware Dev Center attestation signing (or Test Signing Mode). VirtRig cannot ship unsigned binaries or require Test Signing.

### 2.6 `ser2net` & RFC 2217 (Serial-over-TCP) — **`PARTIALLY VERIFIED`**
- **Source:** <https://github.com/cminyard/ser2net> (`v4.6.9`, `2026-12-06`, `641` stars, `GPL-2.0`); IETF RFC 2217.
- **Platforms:** Linux (and POSIX builds).
- **Security & Interop Constraints:** Cleartext Telnet/TCP with no built-in TLS or authentication (must bind `127.0.0.1` only). Does not create native Windows `COMx` ports; requires RFC 2217-aware clients. See [`docs/research/VERIFIED_SOLUTIONS.md`](../research/VERIFIED_SOLUTIONS.md).

### 2.7 Commercial Virtual COM Providers (Architectural References) — **`NOT APPLICABLE` (Proprietary)**
- Examples: **Eltima Virtual Serial Port Driver**, **HHD Virtual Serial Ports**, **FabulaTech Virtual Serial Port Kit**, **Tibbo VSP**.
- **Architectural Lesson:** These vendors sustain EV certificates + Microsoft WHQL attestation signing and Windows CI labs to deliver native `COMx` pairs with full PnP/SetupAPI enumeration and optional baud-rate/modem-line emulation on Windows 10/11. Users who require native Windows `COMx` ports in proprietary test benches may pair an externally installed, properly signed commercial virtual COM bridge with VirtRig's TCP endpoint, without VirtRig bundling proprietary software.

---

## 3. Empirical Transparent Virtual Serial Audit (2026-12-07)

Audited directly against VirtRig's `PosixPtyTransport` (`transport.type: pty` with deterministic `symlink`) on macOS (`arm64`, Apple M4) and automated for Ubuntu Linux + macOS in [`tests/test_transparent_serial.py`](../../tests/test_transparent_serial.py):

| Test Case (Zero VirtRig Imports in Client) | Observed Result | Notes |
| :--- | :---: | :--- |
| **Python `pyserial` (`serial.Serial`)** opening symlink at `9600` & `115200` baud (8N1) against MT-SICS scale across 3 disconnect/reconnect cycles | **PASS** | `S\r\n` → `S S     123.45 g\r\n` on every cycle |
| **Python `pyserial` with `rtscts=True`** | **PASS (accepted silently)** | `termios` accepts flag; no electrical RTS/CTS handshaking |
| **Python `pyserial` fault injection (`set_available(False)` → timeout → `set_available(True)` → recovery)** | **PASS** | Client observes read timeout while unavailable and recovers cleanly |
| **Python `pymodbus` `ModbusSerialClient`** (RTU over PTY symlink, 19200 8N1) across 3 disconnect/reconnect cycles | **PASS** | Holding register writes persisted (`555 -> 556 -> 557 -> 558`) across reconnects |
| **C11 POSIX `termios` binary** (`open`, `tcgetattr`, `cfmakeraw`, `cfsetispeed`/`ospeed(B115200)`, `tcsetattr`, `tcflush`, `write`, `read`, `close`) across 3 cycles | **PASS** | Compiled with `cc -std=c11 -Wall -Wextra -Werror`, zero VirtRig headers |
| **Node.js `node:fs` raw serial device I/O** on PTY symlink | **PASS** | Bidirectional ASCII exchange verified without native addons |
| **OS hardware port discovery (`serial.tools.list_ports.comports()`)** | **NOT LISTED (expected OS limit)** | Returned `4` physical/OS ports; neither `/dev/ttysNNN` nor symlink appeared |
| **Symlink & FD ownership safety** | **DEFECT FOUND & FIXED** | Audit caught two real `PosixPtyTransport` bugs: (1) unlinking an existing non-symlink file, and (2) leaking `master_fd`/`slave_fd` if symlink creation raised `PermissionError`. Both fixed with regression tests in Milestone 9. |

---

## 4. Reproducible Verification Procedure

```bash
# Run VirtRig's real-OS transparent serial & C11 termios interoperability tests (Linux/macOS):
uv run pytest tests/test_modbus_rtu_and_pty.py tests/test_transparent_serial.py -v

# Inspect serial provider availability on your current machine:
virtrig hardware doctor
```
