---
description: "Reference for VirtRig v0.6.0 transport, protocol, and device-state fault injection rules, seeded RNG reproducibility, triggers, and declarative scenario assertions."
---
# Fault Injection Reference

VirtRig separates failures into three explicit layers—**transport**, **protocol**, and **device state**—driven by a seeded RNG (`seed`) and injectable `Clock` (`SystemClock` / `ManualClock`) so every failure reproduces identically across local runs and CI.

## Fault Rule Schema (`FaultRuleConfig`)

`FaultRuleConfig` uses strict schema validation (`extra="forbid"`). Key fields:

| Field | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `id` | `str` | required | Unique rule identifier for runtime injection/removal |
| `device_id` | `str \| None` | `None` | Target device ID (or all devices if `None`) |
| `kind` | `Literal[...]` | required | One of `delay`, `timeout`, `drop_response`, `disconnect`, `partial_response`, `unavailable`, `connection_refused`, `malformed_payload`, `protocol_error`, `state_change` |
| `probability` | `float` (`0.0`–`1.0`) | `1.0` | Seeded trigger probability |
| `max_triggers` | `int \| None` | `None` | Optional finite trigger cap (e.g., `1` for one-shot outage) |
| `delay_ms` / `jitter_ms` | `float` | `0.0` | Latency + seeded jitter for `delay` |
| `disconnect_phase` | `"before_response" \| "after_response"` | `"after_response"` | When `disconnect` closes the client socket |
| `malformed_payload_hex` | `str \| None` | `None` | Exact hex bytes replacing the response payload |
| `protocol_error_code` | `int \| str \| None` | `None` | Protocol-native error (e.g., Modbus exception `0x04`, MT-SICS `"ET"`) |
| `state_updates` | `dict[str, Any]` | `{}` | Atomic `DeviceStateStore` mutations for `state_change` |

## Runtime Injection & Removal

```python
from virtrig import FaultRuleConfig, SyncSimulationHarness

with SyncSimulationHarness("plc.yaml", ephemeral_ports=True) as sim:
    sim.inject_fault(
        FaultRuleConfig(id="drop-1", device_id="plc-1", kind="drop_response", max_triggers=1)
    )
    # ... run client assertion ...
    sim.remove_fault("drop-1")
```

See the runnable [Fault Injection Recipe](../recipes/fault-injection.md) for verified examples.
