---
description: "Test METTLER TOLEDO MT-SICS weighing scale software over real Linux/macOS POSIX PTYs using VirtRig v0.6.0: S/SI/SIR/T/Z commands, overload, and 7-language interop."
---
# Recipe: MT-SICS Weighing Scale Over POSIX PTY

## 1. Real Developer Problem
Warehouse, laboratory, and manufacturing applications reading METTLER TOLEDO MT-SICS balances over RS-232 must parse strict 10-character right-aligned ASCII weights, `CRLF` terminators, tare/zero transitions, and overload (`S +`) errors—without brittle `socat` scripts or physical scales in CI.

## 2. Required VirtRig Version & Supported OS
- **Minimum Version:** `v0.5.0` (Stable)
- **Supported Operating Systems:** Linux and macOS (`transport.type: pty`); all platforms if switched to `transport.type: tcp`.

## 3. Minimal YAML Configuration

Matches [`examples/tutorials/serial_scale/scale_profile.yaml`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/tutorials/serial_scale/scale_profile.yaml):

```yaml
seed: 42
devices:
  - id: bench-scale
    protocol: mt_sics
    transport:
      type: pty
    protocol_options:
      initial_gross_weight: 12.345
      unit: kg
      precision: 3
      initial_stable: true
      max_capacity: 50.0
      serial_number: "VR-SCALE-001"
```

## 4. Installation & Execution

```bash
pip install virtrig
virtrig validate examples/tutorials/serial_scale/scale_profile.yaml
virtrig run examples/tutorials/serial_scale/scale_profile.yaml
# Prints allocated PTY path, e.g. /dev/pts/4 (Linux) or /dev/ttys004 (macOS)
```

## 5. Independent Client Example (Zero VirtRig Imports)

Verified in [`examples/tutorials/serial_scale/scale_client.py`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/tutorials/serial_scale/scale_client.py) (stdlib POSIX `termios` — works identically with `pyserial`, Rust `serialport-rs`, Go, Node.js, C#, Java, and C11):

```bash
python3 examples/tutorials/serial_scale/scale_client.py /dev/pts/4
```

## 6. Expected Output

```text
I4=I4 A "VR-SCALE-001"
GROSS=S S     12.345 kg
TARE=T S     12.345 kg
NET=S S      0.000 kg
```

## 7. Failure Simulation Example

Trigger scale overload (`S +`) when gross weight exceeds `max_capacity: 50.0 kg`:

```python
import os, select, termios, tty
from virtrig import SyncSimulationHarness

with SyncSimulationHarness(
    "examples/tutorials/serial_scale/scale_profile.yaml", ephemeral_ports=False
) as sim:
    pty_path, _ = sim.get_address("bench-scale")
    sim.set_state("bench-scale", {"gross_weight": 60.0})
    fd = os.open(pty_path, os.O_RDWR | os.O_NOCTTY)
    try:
        tty.setraw(fd, termios.TCSANOW)
        os.write(fd, b"S\r\n")
        assert select.select([fd], [], [], 2.0)[0]
        assert os.read(fd, 64).decode("ascii").strip() == "S +"
    finally:
        os.close(fd)
```

## 8. Troubleshooting
- **Not listed by `serial.tools.list_ports.comports()`:** Expected Level 1 PTY behavior; pass the allocated PTY path or configure `transport.options.symlink`.
- **Echoed characters:** Ensure the client puts the serial FD into raw mode (`tty.setraw` or `pyserial`).

## 9. Limitations
- `transport.type: pty` is **Linux and macOS only** (not Windows).
- Implements MT-SICS Level 0 (`I0`–`I4`, `S`, `SI`, `SIR`, `Z`, `ZI`, `@`) and core Level 1 (`T`, `TI`, `TA`, `TAC`); Level 2/3 vendor extensions and electrical RS-232 timing are out of scope.

## 10. Source References
- [`docs/tutorials/02_serial_weighing_scale_without_hardware.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/tutorials/02_serial_weighing_scale_without_hardware.md)
- [`tests/test_tutorials.py`](https://github.com/WIKKIwk/VirtRig/blob/main/tests/test_tutorials.py)
- [`docs/protocols/MT_SICS.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/protocols/MT_SICS.md)
