---
description: "Test Linux CAN bus applications on SocketCAN vcan0 in CI using VirtRig v0.6.0 stdlib AF_CAN transport with deterministic drop_response fault injection and physical CAN guardrails."
---
# Recipe: Linux SocketCAN Virtual Bus (`vcan0`)

## 1. Real Developer Problem
Automotive, robotics, and off-highway applications communicating over **Linux SocketCAN (`AF_CAN`)** need reproducible CI integration tests without physical USB-CAN dongles—including deterministic dropped frames (`drop_response`) and latency injection (`delay`).

## 2. Required VirtRig Version & Supported OS
- **Minimum Version:** `v0.6.0` (`pip install virtrig`)
- **Supported Operating Systems:** **Linux only** (requires kernel `AF_CAN` and user-provisioned `vcan0`). Raises an explicit `RuntimeError` on macOS and Windows.

## 3. Minimal YAML Configuration

Matches [`examples/tutorials/socketcan_vcan/vcan_profile.yaml`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/tutorials/socketcan_vcan/vcan_profile.yaml) (`struct can_frame` little-endian `16`-byte request `0x120#01020304` → reply `0x121#0A0B0C0D`):

```yaml
seed: 42
devices:
  - id: can-sensor-ecu
    protocol: generic_tcp
    transport:
      type: socketcan
      options:
        interface: vcan0
        filters:
          - can_id: 0x120
            can_mask: 0x7FF
    framing:
      mode: raw
    protocol_options:
      rules:
        - match_hex: "20010000040000000102030400000000"
          response_hex: "21010000040000000a0b0c0d00000000"
```

## 4. Installation & Execution (Linux)

```bash
# 1. Provision vcan0 explicitly (VirtRig never runs modprobe or ip link itself)
sudo modprobe vcan
sudo ip link add dev vcan0 type vcan
sudo ip link set up vcan0

# 2. Install VirtRig v0.6.0 stable and run unprivileged
pip install virtrig
virtrig hardware doctor
virtrig validate examples/tutorials/socketcan_vcan/vcan_profile.yaml
virtrig run examples/tutorials/socketcan_vcan/vcan_profile.yaml
```

## 5. Independent Client Example (Zero VirtRig Imports)

Verified in [`examples/tutorials/socketcan_vcan/can_client.py`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/tutorials/socketcan_vcan/can_client.py) (Python stdlib `AF_CAN`) and with `can-utils` (`cansend` / `candump`) and `python-can 4.6.1`:

```bash
python3 examples/tutorials/socketcan_vcan/can_client.py vcan0
# or with can-utils:
cansend vcan0 120#01020304
```

## 6. Expected Output

```text
RX_CAN_ID=0x121 DLC=4 DATA=0A0B0C0D
```

## 7. Failure Simulation Example

```python
import subprocess, sys
from virtrig import FaultRuleConfig, SyncSimulationHarness

with SyncSimulationHarness(
    "examples/tutorials/socketcan_vcan/vcan_profile.yaml", ephemeral_ports=False
) as sim:
    sim.inject_fault(
        FaultRuleConfig(
            id="drop-can", device_id="can-sensor-ecu", kind="drop_response", max_triggers=1
        )
    )
    failed = subprocess.run(
        [sys.executable, "examples/tutorials/socketcan_vcan/can_client.py", "vcan0"]
    )
    assert failed.returncode == 1  # Client observes timeout
    ok = subprocess.run(
        [sys.executable, "examples/tutorials/socketcan_vcan/can_client.py", "vcan0"], check=True
    )
```

## 8. Troubleshooting
- **`Module vcan not found` on Ubuntu cloud runners:** Run `sudo apt-get install -y "linux-modules-extra-$(uname -r)"` before `sudo modprobe vcan`.
- **`PermissionError` on `can0`:** Intentional safety guardrail refusing physical CAN buses unless `allow_physical: true` is explicitly configured.

## 9. Limitations
- Linux only; no macOS or Windows native SocketCAN.
- Does not emulate differential CAN-H/CAN-L electrical signaling, bit timing, or bus-off transceiver hardware.
- Live 64-byte CAN FD (`can_fd: true`) and `vxcan` namespace tests are tracked in [Issue #14](https://github.com/WIKKIwk/VirtRig/issues/14).

## 10. Source References
- [`docs/tutorials/03_virtual_can_socketcan_vcan.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/tutorials/03_virtual_can_socketcan_vcan.md)
- [`tests/test_socketcan_transport.py`](https://github.com/WIKKIwk/VirtRig/blob/main/tests/test_socketcan_transport.py)
- [Hardware Hub — `virtrig-socketcan`](../hardware-hub/providers/virtrig-socketcan.md)
