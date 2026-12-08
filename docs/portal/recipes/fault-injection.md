---
description: "Reproduce hardware communication failures deterministically with VirtRig v0.6.0: connection_refused, drop_response, partial_response, malformed_payload, and protocol_error."
---
# Recipe: Deterministic Fault Injection Scenarios

## 1. Real Developer Problem
Field hardware failures—silent timeouts, truncated TCP segments, corrupted payloads, abrupt mid-request disconnects, and OS-level `ECONNREFUSED` outages—rarely reproduce on demand against real devices. VirtRig injects transport-, protocol-, and device-state faults deterministically via an explicit RNG `seed`.

## 2. Required VirtRig Version & Supported OS
- **Minimum Version:** `v0.5.0` (Stable)
- **Supported Operating Systems:** Linux, macOS, Windows

## 3. Minimal YAML Configuration

Matches the regression scenario pattern in [`examples/regression_scenarios/`](https://github.com/WIKKIwk/VirtRig/tree/main/examples/regression_scenarios):

```yaml
seed: 1234
devices:
  - id: plc-1
    protocol: modbus_tcp
    transport:
      type: tcp
      host: 127.0.0.1
      port: 15022
    protocol_options:
      unit_ids: [1]
      holding_registers:
        0: 500
faults:
  - id: one-shot-timeout
    device_id: plc-1
    kind: drop_response
    max_triggers: 1
```

## 4. Installation & Execution

```bash
pip install virtrig
virtrig validate examples/regression_scenarios/modbus_outage_reconnect.yaml
virtrig run examples/regression_scenarios/modbus_outage_reconnect.yaml
```

## 5. Independent Client Example (Zero VirtRig Imports)

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient(host="127.0.0.1", port=15022, timeout=0.5, retries=0)
assert client.connect()
# First read hits one-shot `drop_response` -> timeout/error
first = client.read_holding_registers(address=0, count=1, device_id=1)
print("FIRST_IS_ERROR=", first.isError())
# Second read succeeds cleanly once max_triggers=1 is exhausted
second = client.read_holding_registers(address=0, count=1, device_id=1)
print("SECOND_VALUE=", second.registers[0])
client.close()
```

## 6. Expected Output

```text
FIRST_IS_ERROR= True
SECOND_VALUE= 500
```

## 7. Failure Simulation Catalog (Built-In Fault Kinds)

| Layer | Fault `kind` | Effect Observed by Unmodified Client |
| :--- | :--- | :--- |
| **Transport** | `delay` | Deterministic latency (`delay_ms` + seeded `jitter_ms`) |
| **Transport** | `drop_response` / `timeout` | Device stays silent so client hits real socket timeout |
| **Transport** | `disconnect` | Abruptly closes socket `before_response` or `after_response` |
| **Transport** | `partial_response` | Splits or truncates wire bytes mid-frame |
| **Transport** | `unavailable` | Post-accept reset (`ConnectionResetError` / EOF) |
| **Transport** | `connection_refused` | Closes OS listener → genuine `ConnectionRefusedError`, rebinds same port on removal |
| **Protocol** | `malformed_payload` | Seeded corruption, truncation, or raw `malformed_payload_hex` replacement |
| **Protocol** | `protocol_error` | Protocol-native error (`Modbus ExceptionResponse`, MT-SICS `ET`/`EL`) |
| **Device State** | `state_change` | Atomic state mutation on trigger (`state_updates`) |

## 8. Troubleshooting
- **`malformed_hex` rejected:** The validated field name is `malformed_payload_hex` (strictly checked by `virtrig validate`).
- **Non-deterministic flakiness:** Always pin an explicit `seed` and finite `max_triggers` in YAML or `FaultRuleConfig`.

## 9. Limitations
- Emulates application/OS-socket transport and protocol faults on loopback/PTY/vcan; does not inject kernel-level TCP packet loss (`tc netem`) or electrical bus noise (compose with `linux-netns-veth` for L3 packet loss).

## 10. Source References
- [`docs/REGRESSION_SCENARIOS.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/REGRESSION_SCENARIOS.md)
- [`tests/test_real_world_regressions.py`](https://github.com/WIKKIwk/VirtRig/blob/main/tests/test_real_world_regressions.py)
