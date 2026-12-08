---
description: "Simulate custom text or binary TCP sensors and industrial peripherals in YAML using VirtRig generic_tcp rules, regex state capture, and connection_refused recovery."
---
# Recipe: Generic TCP Sensor / ASCII Device

## 1. Real Developer Problem
Many laboratory sensors, controllers, and line peripherals speak line-delimited ASCII or framed binary commands over TCP (`PING`, `READ?`, `SET TEMP=25.0`). Testing socket framing, stateful counters, and disconnect recovery without physical hardware requires a stateful responder rather than an in-process stub.

## 2. Required VirtRig Version & Supported OS
- **Minimum Version:** `v0.5.0` (Stable)
- **Supported Operating Systems:** Linux, macOS, Windows

## 3. Minimal YAML Configuration

Matches [`examples/profiles/generic_tcp.yaml`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/profiles/generic_tcp.yaml):

```yaml
seed: 42
devices:
  - id: temp-sensor
    protocol: generic_tcp
    transport:
      type: tcp
      host: 127.0.0.1
      port: 9100
    framing:
      mode: delimiter
      delimiter: "\r\n"
    initial_state:
      temperature: 22.5
      status: OK
      reads: 0
    protocol_options:
      rules:
        - match: "PING"
          response: "PONG"
        - match: "READ?"
          response: "TEMP={temperature} STATUS={status} READS={reads}"
          increment_state:
            reads: 1
      default_response: "ERR UNKNOWN_CMD"
```

## 4. Installation & Execution

```bash
pip install virtrig
virtrig init generic_tcp -o sensor.yaml
virtrig validate sensor.yaml
virtrig run sensor.yaml
```

## 5. Independent Client Example (Zero VirtRig Imports)

```python
import socket

with socket.create_connection(("127.0.0.1", 9100), timeout=2.0) as sock:
    sock.sendall(b"PING\r\n")
    print(sock.recv(64).decode().strip())
    sock.sendall(b"READ?\r\n")
    print(sock.recv(128).decode().strip())
    sock.sendall(b"BOGUS\r\n")
    print(sock.recv(64).decode().strip())
```

## 6. Expected Output

```text
PONG
TEMP=22.5 STATUS=OK READS=1
ERR UNKNOWN_CMD
```

## 7. Failure Simulation Example

```python
import socket, pytest
from virtrig import FaultRuleConfig, SyncSimulationHarness

with SyncSimulationHarness("sensor.yaml", ephemeral_ports=True) as sim:
    host, port = sim.get_address("temp-sensor")
    sim.inject_fault(
        FaultRuleConfig(id="outage", device_id="temp-sensor", kind="connection_refused")
    )
    with pytest.raises(ConnectionRefusedError):
        socket.create_connection((host, port), timeout=1.0)
    sim.remove_fault("outage")
```

## 8. Troubleshooting
- **`EADDRINUSE`:** Change `port: 0` in YAML or use `ephemeral_ports=True` in `SyncSimulationHarness`.
- **Missing reply / timeout:** Verify your client appends the exact configured `delimiter` (`\r\n`).

## 9. Limitations
- Application-level TCP simulation over localhost (`127.0.0.1`); does not emulate TLS/mTLS, UDP, or L2/L3 network topologies.

## 10. Source References
- [`examples/profiles/generic_tcp.yaml`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/profiles/generic_tcp.yaml)
- [`examples/quickstart/minimal_sdk.py`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/quickstart/minimal_sdk.py)
- [`docs/protocols/GENERIC_TCP.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/protocols/GENERIC_TCP.md)
