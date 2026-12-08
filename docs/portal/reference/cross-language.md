---
description: "Independently verified cross-language VirtRig client examples in Python, C, Rust, Go, Node.js, C#, and Java over real TCP, POSIX PTY serial, and Linux SocketCAN."
---
# Cross-Language Interoperability Examples

Because VirtRig exposes **real OS endpoints** (`127.0.0.1:<port>`, POSIX PTYs, Linux `vcan0`), client applications written in **any programming language** connect with zero VirtRig imports.

## Verified Independent Clients (Zero VirtRig Imports)

### 1. Real Loopback TCP (Modbus TCP & Modbus RTU-over-TCP — 5 Languages)
Verified in GitHub Actions (`Independent Cross-Language Interoperability`):
- **Python:** `pymodbus`
- **C:** `stephane/libmodbus` (`3.1.11`, [`scripts/interop/c_libmodbus/`](https://github.com/WIKKIwk/VirtRig/tree/main/scripts/interop/c_libmodbus))
- **Rust:** `slowtec/tokio-modbus` (`0.17.0`, [`scripts/interop/rust_client/`](https://github.com/WIKKIwk/VirtRig/tree/main/scripts/interop/rust_client))
- **Go:** `simonvetter/modbus` (`v1.6.4`, [`scripts/interop/go_client/`](https://github.com/WIKKIwk/VirtRig/tree/main/scripts/interop/go_client))
- **Node.js:** `yaacov/node-modbus-serial` (`8.0.25`, [`scripts/interop/node_client/`](https://github.com/WIKKIwk/VirtRig/tree/main/scripts/interop/node_client))

### 2. Transparent Virtual Serial Over POSIX PTY (MT-SICS — 7 Languages)
Verified on Linux CI (`ubuntu-latest`) and macOS `arm64` ([`scripts/interop/serial/`](https://github.com/WIKKIwk/VirtRig/tree/main/scripts/interop/serial)):
- **Python:** `pyserial 3.5`
- **C11:** POSIX `termios` (`scripts/interop/c_posix_serial/termios_client.c`)
- **Rust:** `serialport 4.10.1`
- **Go:** `go.bug.st/serial v1.8.0`
- **Node.js:** `serialport 13.0.0`
- **C#:** `.NET 8 / System.IO.Ports 8.0.0`
- **Java:** `OpenJDK 25 / Fazecast jSerialComm 2.11.0`

*Honest enumeration finding:* All **7/7** languages passed full open/read/write/tare/close verification with `0` FD leaks, and **0/7** auto-discovered the PTY via enumeration APIs—confirming POSIX PTY is a **Level 1** explicit-path endpoint.

### 3. Linux Virtual CAN Bus (`vcan0`)
Verified on Linux CI (`ubuntu-latest`):
- **C / Linux CLI:** `can-utils` (`cansend` / `candump`)
- **Python:** `python-can 4.6.1` (`LGPL-3.0`, external verifier only) and stdlib `socket.AF_CAN` ([`examples/tutorials/socketcan_vcan/can_client.py`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/tutorials/socketcan_vcan/can_client.py))

*Want to add C++ / Qt `QSerialPort`?* See open community [Issue #17](https://github.com/WIKKIwk/VirtRig/issues/17).
