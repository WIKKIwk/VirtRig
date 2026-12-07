# Add an independent C++ / Qt (`QSerialPort`) transparent virtual serial client example

**Difficulty:** Intermediate  
**Target Expertise:** C++ (C++17+), Qt (`QSerialPort`), Embedded / Desktop Systems  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `testing`

---

## Actual Developer Problem
A large share of industrial HMI, laboratory instrument, and embedded desktop tooling is written in **C++** using **Qt `QSerialPort`** (or POSIX C++ serial wrappers). VirtRig's Milestone 10 transparent virtual serial interop suite already verifies 7 independent languages (Python `pyserial`, C11 `termios`, Rust `serialport-rs`, Go `go.bug.st/serial`, Node.js `serialport`, C# `.NET System.IO.Ports`, and Java `jSerialComm`), but C++ / Qt developers do not yet have a zero-VirtRig-import reference client proving how `QSerialPort` interacts with VirtRig's POSIX PTY (`transport.type: pty`) and documenting `QSerialPortInfo::availablePorts()` enumeration behavior honestly.

## Evidence and Verified Source URLs
- [`docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`](../audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md) — Current 7-language transparent serial verification baseline and `0/7` Level 1 PTY auto-discovery evidence.
- [`docs/research/TRANSPARENT_PORT_DISCOVERY.md`](../research/TRANSPARENT_PORT_DISCOVERY.md) — Level 1 / Level 2 / Level 3 serial enumeration taxonomy.
- [`scripts/interop/serial/`](../../scripts/interop/serial/) — Existing multi-language zero-VirtRig-import serial client structure (`run_serial_interop.py`, `rust_serialport/`, `go_serial/`, `java_jserialcomm/`, `csharp_serial/`, `node_serialport/`, `python_pyserial/`).

## Why This Task Matters
Giving C++ and Qt engineers a verified, copy-pasteable client example lowers adoption friction in industrial desktop software and documents `QSerialPortInfo::availablePorts()` behavior against POSIX PTYs vs. Level 2/3 OS providers honestly.

## Current VirtRig Behavior
`scripts/interop/serial/run_serial_interop.py` spawns a VirtRig `mt_sics` virtual weighing scale over `PosixPtyTransport` and runs 7 external clients against the real PTY slave path, verifying `I0`, `S`, `T`, `SI`, and zero FD leaks. No C++ / `QSerialPort` client is currently included.

## Relevant Files and Architecture
- `scripts/interop/serial/cpp_qserialport/` (new directory) — Minimal CMake project + C++ client using `QSerialPort` (zero VirtRig imports, connecting to the PTY path passed via CLI arg or env var).
- `scripts/interop/serial/run_serial_interop.py` — Optional runner integration (gracefully skipped if `cmake`/`Qt6SerialPort` is not installed locally).
- `docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md` — Update with verified `QSerialPort` + `QSerialPortInfo::availablePorts()` observations.
- `.github/workflows/interop.yml` — Optional Linux CI build/run step (using Ubuntu `qt6-base-dev` / `libqt6serialport6-dev` if fast and reliable).

## Suggested Proven Solution or Reference Implementation
Build a small standalone C++17 / Qt6 (`Qt6::Core`, `Qt6::SerialPort`) CLI binary that:
1. Checks whether the target PTY path appears in `QSerialPortInfo::availablePorts()` and prints the boolean observation honestly.
2. Opens the explicit path via `QSerialPort::setPortName(...)` and `QIODevice::ReadWrite`.
3. Sends MT-SICS commands (`I0\r\n`, `S\r\n`, `T\r\n`, `S\r\n`) with deterministic timeouts (`waitForReadyRead`) and validates expected responses (`I0 A`, gross weight, tare confirmation, zero net weight).
4. Exits `0` on full pass and non-zero with clear diagnostics on timeout or mismatch.

## Explicit Scope and Non-Goals
- **In scope:** Standalone C++17/Qt6 client under `scripts/interop/serial/cpp_qserialport/`, CMakeLists.txt, optional harness integration, and verified output documentation.
- **Non-goals:** Do **not** require Qt for standard `pytest` runs or PyPI installation; do **not** add GUI windows (headless `QCoreApplication` only); do **not** modify VirtRig's Python core.

## Required Environment and Dependencies
- Linux or macOS with C++17 compiler, `cmake`, and Qt 6 `SerialPort` (`libqt6serialport6-dev` on Ubuntu or `brew install qt` on macOS).
- Python 3.11+ with VirtRig (`uv sync --dev`) to run the PTY harness.

## Measurable Acceptance Criteria
1. C++ client compiles cleanly with `-Wall -Wextra` and passes end-to-end against VirtRig `mt_sics` over real POSIX PTY.
2. Explicitly reports `QSerialPortInfo::availablePorts()` discovery status (expected `False` on Level 1 PTY, matching the other 7 clients).
3. `run_serial_interop.py` skips the C++ client cleanly when Qt6 is not installed and runs it automatically when present.
4. Zero FD leaks observed by the runner (`fds_before == fds_after`).

## Required Tests
- End-to-end execution via `uv run python scripts/interop/serial/run_serial_interop.py` on Linux (and/or macOS).
- Existing Python checks remain green (`uv run pytest -q`, `uv run ruff check .`).

## Platform Limitations
- POSIX PTY verification applies to Linux and macOS. On Windows, `QSerialPort` requires a signed virtual COM provider (`transport.type: serial`) rather than `PosixPtyTransport`.

## Security and Privilege Restrictions
- Strictly unprivileged headless `QCoreApplication`; no root/sudo, no network sockets outside localhost, no Qt GUI/display server required.
