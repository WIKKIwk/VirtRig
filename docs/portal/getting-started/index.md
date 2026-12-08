---
description: "Quick start guide for VirtRig v0.6.0: install via pip, inspect host virtual hardware with virtrig hardware doctor, run a virtual device, and test failure recovery in pytest."
---
# Quick Start

Run a stateful virtual hardware device and test real failure recovery in under two minutes.

## 1. Install VirtRig (`v0.6.0` Stable)

=== "PyPI Stable (`v0.6.0`)"

    ```bash
    pip install virtrig
    virtrig --version          # virtrig 0.6.0
    virtrig hardware doctor
    ```

=== "Upgrade from `v0.5.0` or `v0.6.0-rc.1`"

    ```bash
    pip install --upgrade virtrig
    virtrig --version          # virtrig 0.6.0
    ```

## 2. Scaffold, Validate, and Run a Virtual Device

```bash
# Scaffold a starter profile (generic_tcp, modbus_tcp, or mt_sics)
virtrig init generic_tcp -o sensor.yaml

# Validate strict YAML schema, protocol options, and framers
virtrig validate sensor.yaml

# Start the virtual device on 127.0.0.1 and optionally record redacted traffic
virtrig run sensor.yaml --record session.jsonl --redact "TOKEN=[A-Za-z0-9]+"
```

## 3. Drive Real TCP Failures in Python (`SyncSimulationHarness`)

```python
import socket
from virtrig import FaultRuleConfig, SyncSimulationHarness

with SyncSimulationHarness("sensor.yaml", ephemeral_ports=True) as sim:
    host, port = sim.get_address("temp-sensor")

    with socket.create_connection((host, port), timeout=2.0) as sock:
        sock.sendall(b"READ?\r\n")
        print(sock.recv(128).decode().strip())  # TEMP=22.5 STATUS=OK READS=1

    # Close the OS listener -> client receives genuine ConnectionRefusedError
    sim.inject_fault(
        FaultRuleConfig(id="outage", device_id="temp-sensor", kind="connection_refused")
    )

    # Remove the fault -> listener rebinds the exact same port with state preserved
    sim.remove_fault("outage")
```

## 4. Use Automatic `pytest` Fixtures

Installing VirtRig registers its `pytest11` plugin automatically (`virtrig_sync`, `virtrig_harness`, `virtrig_modbus_plc`, `virtrig_mt_sics_scale`):

```python
import socket


def test_sensor_ping(virtrig_sync):
    sim = virtrig_sync("sensor.yaml")
    host, port = sim.get_address("temp-sensor")

    with socket.create_connection((host, port), timeout=2.0) as sock:
        sock.sendall(b"PING\r\n")
        assert sock.recv(64) == b"PONG\r\n"
```

## Next Steps

- Check which hardware providers match your OS in the [Hardware Hub](../hardware-hub/index.md).
- Follow an end-to-end [Device Recipe](../recipes/index.md) (Modbus PLC, MT-SICS serial scale, or Linux SocketCAN).
- Review [Installation & Versions](installation.md) to pick the right release channel.
