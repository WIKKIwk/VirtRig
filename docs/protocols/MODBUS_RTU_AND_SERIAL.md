# Modbus RTU (`modbus_rtu`) and POSIX PTY Transport (`pty`)

## Overview

VirtRig separates **protocol encoding** from **wire transport**, allowing Modbus RTU (`modbus_rtu`) to run over both:

1. **TCP (`transport.type: tcp`) — Modbus RTU-over-TCP (Cross-Platform: Linux, macOS, Windows)**
   - Recommended for CI pipelines and Windows developer workstations.
   - Directly interoperable with PyModbus (`AsyncModbusTcpClient(..., framer=FramerType.RTU)`), Modbus serial-to-Ethernet gateways, and standard industrial clients.
2. **POSIX Pseudo-Terminal (`transport.type: pty`) — Linux and macOS only**
   - Built purely on the Python standard library (`pty.openpty()`, `tty.setraw()`, `os.ttyname()`, `asyncio`) with **zero external runtime dependencies** (no `pyserial` or `pyserial-asyncio` required).
   - Exposes a real OS device path (`/dev/pts/N` on Linux, `/dev/ttysNNN` on macOS) and an optional deterministic symlink (`transport.options.symlink`), usable by any serial-capable application (`pyserial`, `libmodbus`, C/Rust/Go clients).
   - Works with **any** VirtRig protocol (`modbus_rtu`, `mt_sics`, `generic_tcp`, `replay`).

---

## Primary Specifications & Reused Implementation

- **MODBUS over Serial Line Specification and Implementation Guide V1.02** (Modbus Organization, 2006).
- **MODBUS Application Protocol Specification V1.1b3** (Modbus Organization, 2012).
- CRC-16 calculation (`compute_CRC`), CRC-16 verification (`check_CRC`), and RTU PDU encoding/decoding are delegated directly to **PyModbus** `pymodbus.framer.FramerRTU` (BSD-3-Clause).
- All register tables, typed multi-register mappings (`ABCD`/`CDAB`/`BADC`/`DCBA`), unit ID filtering, read-only protections, and standard exception codes (`0x01`, `0x02`, `0x03`, `0x04`, `0x06`, `0x0B`) are inherited directly from `ModbusTcpAdapter`.
- Frames failing CRC-16 verification are **silently discarded** with no response, per MODBUS over Serial Line V1.02 §2.5.1.2.

---

## Example YAML Configurations

### 1. Modbus RTU-over-TCP (Linux, macOS, Windows)

```yaml
devices:
  - id: rtu-plc
    protocol: modbus_rtu
    transport:
      type: tcp
      host: 127.0.0.1
      port: 15020
    protocol_options:
      unit_ids: [1]
      holding_registers:
        0: 100
      typed_holding_registers:
        - address: 10
          data_type: float32
          value: 24.5
          order: CDAB
```

### 2. Modbus RTU or MT-SICS over POSIX PTY (Linux & macOS)

```yaml
devices:
  - id: serial-scale
    protocol: mt_sics
    transport:
      type: pty
      options:
        symlink: /tmp/virtrig-scale0
    protocol_options:
      initial_gross_weight: 125.00
      unit: g
```

---

## Explicit Platform & Physical-Layer Boundaries

VirtRig documents these constraints honestly rather than hiding them:

- **Windows virtual COM ports (`COMx`) are NOT supported.** Creating virtual COM ports on Windows 10/11 requires WHQL-signed kernel drivers (`com0com` suffers from unsigned driver / Secure Boot restrictions). Attempting to instantiate `PosixPtyTransport` on Windows raises a clear `RuntimeError` recommending `tcp` (Modbus RTU-over-TCP) or Linux/WSL containers. See `docs/research/UNSOLVED_PROBLEMS.md`.
- **Electrical RS-232 / RS-485 physics are NOT emulated.** POSIX PTYs are kernel byte streams; they do not emulate baud-rate bit timing, parity/stop-bit framing errors, RTS/CTS/DTR hardware control line glitches, RS-485 half-duplex bus collisions, or Modbus RTU `t3.5` inter-frame silence windows.
- **Framing note:** `ModbusRtuFramer` determines RTU request ADU length from the Modbus function code layout and PyModbus's `DecodePDU.calculateRtuFrameSize` rather than `t3.5` silence timers.
- **RFC 2217 serial-over-network:** VirtRig intentionally does **not** embed a custom RFC 2217 server or depend on stale `pyserial` (see `docs/research/VERIFIED_SOLUTIONS.md`). On Linux/macOS, you may compose VirtRig's `pty` transport with an external `ser2net` instance bound strictly to `127.0.0.1` (note: RFC 2217 has no native encryption or authentication and does not create native Windows `COMx` ports).
