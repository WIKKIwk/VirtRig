---
description: "Attach VirtRig v0.6.0 unprivileged to an external OS serial port (/dev/ttyGS0, /dev/tnt0, or signed Windows COMx) via transport.type: serial for Level 2/3 discovery testing."
---
# Recipe: External Serial Port Attachment (`transport.type: serial`)

## 1. Real Developer Problem
When an application requires **Level 2 or Level 3 OS-enumerated serial ports** (such as Linux `dummy_hcd` USB CDC ACM `/dev/ttyGS0` ↔ `/dev/ttyACM0`, Linux `tty0tty` `/dev/tnt0` ↔ `/dev/tnt1`, external `socat` pairs, or user-installed Windows signed virtual COM pairs `COM20` ↔ `COM21`), VirtRig needs to attach unprivileged to an already-existing OS serial port without creating or unlinking the external device node.

## 2. Required VirtRig Version & Supported OS
- **Minimum Version:** `v0.6.0` (`pip install virtrig`)
- **Supported Operating Systems:**
  - **Linux & macOS:** Verified against POSIX serial/PTY pairs (`test_serial_port_transport.py`).
  - **Windows:** Win32 `CreateFileW` 64-bit prototypes, `COM10+` (`\\.\COM20`) normalization, `usbser.sys`-safe timeouts, and `CancelIoEx` teardown are unit-tested; live third-party signed virtual COM bench verification remains open in [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19).

## 3. Minimal YAML Configuration

```yaml
seed: 42
devices:
  - id: ext-scale
    protocol: mt_sics
    transport:
      type: serial
      options:
        port: /dev/ttyGS0   # Or /dev/tnt0, /dev/pts/N, or COM20 on Windows
        baudrate: 115200
        bytesize: 8
        parity: N
        stopbits: 1
    protocol_options:
      initial_gross_weight: 42.50
      unit: g
      precision: 2
```

## 4. Installation & Execution

```bash
pip install virtrig
virtrig validate ext_scale.yaml
virtrig run ext_scale.yaml
```

## 5. Independent Client Example (Zero VirtRig Imports)

Connect any unmodified serial client to the **paired opposite endpoint** (for example `/dev/ttyACM0`, `/dev/tnt1`, or the master end of a POSIX pair):

```python
import os, pty, select, tty
from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, TransportConfig

master_fd, slave_fd = pty.openpty()
tty.setraw(slave_fd)
slave_path = os.ttyname(slave_fd)

cfg = EngineConfig(
    devices=[
        DeviceConfig(
            id="ext-scale",
            protocol="mt_sics",
            transport=TransportConfig(
                type="serial", options={"port": slave_path, "baudrate": 115200}
            ),
            protocol_options={"initial_gross_weight": 42.50, "unit": "g", "precision": 2},
        )
    ]
)
with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
    os.write(master_fd, b"S\r\n")
    assert select.select([master_fd], [], [], 2.0)[0]
    print(os.read(master_fd, 64).decode("ascii").strip())
os.close(master_fd)
os.close(slave_fd)
```

## 6. Expected Output

```text
S S      42.50 g
```

## 7. Failure Simulation Example

Simulate a sudden device disconnect or corrupted response over the attached serial endpoint using `FaultRuleConfig(kind="malformed_payload")` or `sim.set_state("ext-scale", {"gross_weight": 4000.0})` (`S +` overload).

## 8. Troubleshooting
- **`port` must be a non-empty string:** `SerialPortTransport` requires an explicit `port` path and never auto-probes physical hardware.
- **Windows `Access is denied` / `Win32 error=2`:** Ensure the user-installed signed virtual COM pair exists and is not already held open by another process. Never install unsigned `com0com` by disabling Secure Boot or HVCI.

## 9. Limitations
- VirtRig never installs kernel drivers, loads `dummy_hcd`, or creates virtual COM ports; the user or OS must provision the underlying paired port beforehand.
- Capability level (`L1`, `L2`, or `L3`) is determined entirely by the external OS provider.

## 10. Source References
- [`src/virtrig/transport/serial_port.py`](https://github.com/WIKKIwk/VirtRig/blob/main/src/virtrig/transport/serial_port.py)
- [`tests/test_serial_port_transport.py`](https://github.com/WIKKIwk/VirtRig/blob/main/tests/test_serial_port_transport.py)
- [Hardware Hub — `virtrig-serial`](../hardware-hub/providers/virtrig-serial.md)
