# Tutorial 2: Testing a Serial Weighing Scale Application Without Physical Hardware

**Verified Environments:** macOS (`arm64`, Python 3.12) & GitHub Actions Linux CI (`ubuntu-latest`, Python 3.11–3.13) via [`tests/test_tutorials.py`](../../tests/test_tutorials.py).  
**Runnable Files:** [`examples/tutorials/serial_scale/scale_profile.yaml`](../../examples/tutorials/serial_scale/scale_profile.yaml), [`examples/tutorials/serial_scale/scale_client.py`](../../examples/tutorials/serial_scale/scale_client.py).

---

## 1. Problem Statement

Industrial and laboratory software talking to RS-232 / USB-serial weighing scales (such as METTLER TOLEDO balances speaking MT-SICS) must handle strict 10-character right-aligned ASCII weight formatting, `CRLF` (`\r\n`) framing, tare/zero state transitions, and overload (`S +`) or unstable (`S D`) responses.

Testing serial client code in CI typically falls back to brittle `unittest.mock` patches (which miss `termios` raw-mode and framing bugs) or manual `socat` shell pipelines that leak file descriptors. VirtRig's built-in `PosixPtyTransport` (`transport.type: pty`) exposes a real OS pseudo-terminal (`/dev/pts/N` on Linux, `/dev/ttysNNN` on macOS) with zero root privileges and zero external binaries.

---

## 2. Installation

Install VirtRig on **Linux or macOS**:

```bash
pip install virtrig
# or from a repository checkout:
uv sync --dev
```

*(Optional)* If your application uses `pyserial`, install it in your app's environment (`pip install pyserial`). The independent client bundled in this tutorial uses only Python's standard library (`os`, `termios`, `tty`, `select`) so it runs anywhere on POSIX without extra packages.

---

## 3. Minimal Configuration

Save [`examples/tutorials/serial_scale/scale_profile.yaml`](../../examples/tutorials/serial_scale/scale_profile.yaml):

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

Validate and run in Terminal 1:

```bash
virtrig validate examples/tutorials/serial_scale/scale_profile.yaml
virtrig run examples/tutorials/serial_scale/scale_profile.yaml
```

VirtRig prints the allocated OS pseudo-terminal path (for example `READY ... bench-scale=/dev/pts/4` on Linux or `/dev/ttys004` on macOS).

---

## 4. Independent Client Example (Zero VirtRig Imports)

Point [`examples/tutorials/serial_scale/scale_client.py`](../../examples/tutorials/serial_scale/scale_client.py) at the PTY path printed by VirtRig (replace `/dev/ttys004` with your live path):

```bash
python examples/tutorials/serial_scale/scale_client.py /dev/ttys004
```

You can equally connect with `pyserial` (`serial.Serial("/dev/ttys004", timeout=2.0)`), Rust `serialport-rs`, Go `go.bug.st/serial`, Node.js `serialport`, C11 `termios`, C# `.NET System.IO.Ports`, or Java `jSerialComm`—all 7 have been independently verified against this transport ([audit report](../audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md)).

---

## 5. Failure Reproduction (Overload `S +` & Protocol Errors)

Simulate a physical scale overload (gross weight exceeding `max_capacity: 50.0 kg`) deterministically in `pytest`:

```python
import os, select, termios, tty
from virtrig import SyncSimulationHarness


def test_scale_overload_response():
    with SyncSimulationHarness(
        "examples/tutorials/serial_scale/scale_profile.yaml",
        ephemeral_ports=False,
    ) as sim:
        pty_path, _ = sim.get_address("bench-scale")
        sim.set_state("bench-scale", {"gross_weight": 60.0})

        fd = os.open(pty_path, os.O_RDWR | os.O_NOCTTY)
        try:
            tty.setraw(fd, termios.TCSANOW)
            os.write(fd, b"S\r\n")
            ready, _, _ = select.select([fd], [], [], 2.0)
            assert ready
            assert os.read(fd, 64).decode("ascii").strip() == "S +"
        finally:
            os.close(fd)
```

Run the verified tutorial test directly on Linux or macOS:

```bash
uv run pytest tests/test_tutorials.py -k test_tutorial_2 -v
```

---

## 6. Expected Results

Observed output from `examples/tutorials/serial_scale/scale_client.py`:

```text
I4=I4 A "VR-SCALE-001"
GROSS=S S     12.345 kg
TARE=T S     12.345 kg
NET=S S      0.000 kg
```

Observed response after `sim.set_state("bench-scale", {"gross_weight": 60.0})`:

```text
S +
```

---

## 7. Troubleshooting

- **`RuntimeError: PosixPtyTransport is only supported on POSIX systems` (Windows):** Virtual `COMx` ports on Windows require Microsoft-signed kernel drivers and are intentionally not bundled. On Windows, switch `transport.type: tcp` for CI tests, use WSL2, or attach `transport.type: serial` to a user-installed signed Windows virtual COM pair ([details](../research/WINDOWS_VIRTUAL_COM_PROVIDERS.md)).
- **`serial.tools.list_ports.comports()` does not show the PTY path:** Expected OS behavior (Level 1 explicit-path access). PTYs have no `/sys/class/tty/*/device` bus parent or IOKit `IOSerialBSDClient` entry. Pass the PTY path explicitly (or set `transport.options.symlink_path`), or attach `transport.type: serial` to Linux `dummy_hcd` USB CDC ACM for Level 3 auto-discovery ([details](../research/TRANSPARENT_PORT_DISCOVERY.md)).
- **Garbled echoes or missing `\r\n`:** Always configure raw mode (`tty.setraw` or `pyserial`) on the client side; interactive terminal line discipline defaults to echoing bytes back.

---

## 8. Known Limitations

- **Linux and macOS only** for `transport.type: pty`.
- **No electrical serial physics:** PTYs do not emulate RS-232 baud-rate pacing, framing/parity bit errors, or hardware RTS/CTS/DTR control lines.
- **MT-SICS subset:** Implements verified Level 0 (`I0`–`I4`, `S`, `SI`, `SIR`, `Z`, `ZI`, `@`) and core Level 1 (`T`, `TI`, `TA`, `TAC`) commands; vendor-specific Level 2/3 extensions are out of scope.
