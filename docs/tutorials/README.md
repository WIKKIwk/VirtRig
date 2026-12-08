# VirtRig Practical Tutorials

All tutorials below are backed by runnable YAML profiles and independent zero-VirtRig-import clients under [`examples/tutorials/`](../../examples/tutorials/) and verified automatically by [`tests/test_tutorials.py`](../../tests/test_tutorials.py).

| # | Tutorial | Protocol / Transport | Verified Environments |
| :-: | :--- | :--- | :--- |
| 1 | [Testing a Modbus Application Without a Physical PLC](01_modbus_without_physical_plc.md) | `modbus_tcp` over `tcp` (`127.0.0.1`) | Linux, macOS, Windows |
| 2 | [Testing a Serial Weighing Scale Application Without Physical Hardware](02_serial_weighing_scale_without_hardware.md) | `mt_sics` over `pty` (POSIX PTY) | Linux, macOS *(PTY unavailable on Windows)* |
| 3 | [Running Virtual CAN Integration Tests with Linux SocketCAN and `vcan`](03_virtual_can_socketcan_vcan.md) | `generic_tcp` (`raw`) over `socketcan` (`vcan0`) | Linux with `vcan0` *(config validation on all OSes)* |

---

## Concise Community-Ready Summaries *(Maintainer Review Only — Not Published Externally)*

> **Governance Note:** The short summaries below are drafted for technical communities (e.g., Python Discuss, PLC/embedded forums, Linux CAN groups) and **must not be posted without explicit maintainer approval**. Each summary discloses verified boundaries honestly.

### Community Summary 1 — Testing Modbus TCP Clients Without a Physical PLC
> If you test `pymodbus` (or Go/Rust/Node/C Modbus) applications in CI and want to reproduce read-only register exceptions (`0x02`), silent timeouts, or real OS-level `ECONNREFUSED` PLC outages without physical hardware or external proxies, VirtRig (`pip install virtrig`, Apache-2.0) runs a stateful virtual Modbus TCP server on `127.0.0.1` with declarative YAML profiles and `pytest` fixtures.
>
> Full walkthrough with runnable zero-dependency-import client and fault-recovery test: `docs/tutorials/01_modbus_without_physical_plc.md`.  
> *Limitations:* Simulates the Modbus V1.1b3 subset (FC `0x01`–`0x06`, `0x0F`, `0x10`) on localhost sockets; does not emulate PLC ladder runtimes or physical Ethernet switch timeouts.

### Community Summary 2 — Testing Serial Weighing Scale Clients Over POSIX PTYs
> Testing RS-232 / MT-SICS weighing scale parsers in Linux/macOS CI without `socat` shell wrappers or mock-only unit tests is straightforward with Python's stdlib PTYs. VirtRig (`transport.type: pty`) wraps `pty.openpty()` behind a stateful MT-SICS virtual balance (`I0`–`I4`, `S`, `SI`, `SIR`, `Z`, `T`, `TA`, `TAC`) so unmodified `pyserial`, C11 `termios`, Rust, Go, Node.js, C#, or Java clients can test 10-character weight parsing, tare sequences, and overload (`S +`) responses with zero FD leaks.
>
> Full walkthrough: `docs/tutorials/02_serial_weighing_scale_without_hardware.md`.  
> *Limitations:* Linux and macOS only (Windows virtual `COMx` ports require signed kernel drivers); PTYs are Level 1 explicit-path endpoints (not auto-discovered by `list_ports`) and do not emulate baud-rate or RS-232 electrical timing.

### Community Summary 3 — Headless Linux Virtual CAN (`vcan0`) Integration Tests
> For Linux automotive/robotics CI using SocketCAN (`vcan0`), VirtRig's `SocketCanTransport` (pure Python stdlib `AF_CAN`, available in stable `v0.6.0` via `pip install virtrig`) attaches unprivileged to a user-provisioned `vcan0` interface—refusing physical `can0` by default—so you can pair declarative frame rules and deterministic faults (`drop_response`, `delay`, `malformed_payload`) with unmodified `AF_CAN`, `can-utils`, or `python-can` clients.
>
> Full walkthrough: `docs/tutorials/03_virtual_can_socketcan_vcan.md`.  
> *Limitations:* Linux only; requires user/CI `sudo modprobe vcan && ip link add dev vcan0 type vcan`; does not emulate CAN electrical signaling or bus-off transceiver silicon.
