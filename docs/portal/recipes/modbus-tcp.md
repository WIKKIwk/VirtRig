---
description: "Test Modbus TCP client applications without a physical PLC using VirtRig v0.6.0: holding/input registers, CDAB FLOAT32 endianness, exceptions, and outage recovery."
---
# Recipe: Modbus TCP Virtual PLC

## 1. Real Developer Problem
Applications polling industrial PLCs over Modbus TCP must handle read-only register protection (Modbus exception `0x02`), word-swapped `FLOAT32` (`CDAB`/`ABCD`) registers, silent timeouts, and real `ECONNREFUSED` PLC outages—none of which are safely tested with in-process mocks or a single shared lab PLC.

## 2. Required VirtRig Version & Supported OS
- **Minimum Version:** `v0.5.0` (Stable)
- **Supported Operating Systems:** Linux, macOS, Windows

## 3. Minimal YAML Configuration

Matches [`examples/tutorials/modbus_plc/plc_profile.yaml`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/tutorials/modbus_plc/plc_profile.yaml):

```yaml
seed: 42
devices:
  - id: pump-plc
    protocol: modbus_tcp
    transport:
      type: tcp
      host: 127.0.0.1
      port: 15020
    protocol_options:
      unit_ids: [1]
      holding_registers:
        0: 1200   # Pump setpoint RPM (read/write)
        1: 45     # Discharge temperature C (read-only below)
      input_registers:
        0: 1195   # Measured RPM
      coils:
        0: true   # Pump enabled
      read_only_holding_registers: [1]
```

## 4. Installation & Execution

```bash
pip install virtrig
virtrig validate examples/tutorials/modbus_plc/plc_profile.yaml
virtrig run examples/tutorials/modbus_plc/plc_profile.yaml
```

## 5. Independent Client Example (Zero VirtRig Imports)

Verified in [`examples/tutorials/modbus_plc/client_check.py`](https://github.com/WIKKIwk/VirtRig/blob/main/examples/tutorials/modbus_plc/client_check.py):

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient(host="127.0.0.1", port=15020, timeout=1.5)
assert client.connect()
print(
    "INITIAL_REGISTERS=", client.read_holding_registers(address=0, count=2, device_id=1).registers
)
client.write_register(address=0, value=1450, device_id=1)
print(
    "UPDATED_SETPOINT=", client.read_holding_registers(address=0, count=1, device_id=1).registers[0]
)
print("READ_ONLY_REJECTED=", client.write_register(address=1, value=99, device_id=1))
client.close()
```

## 6. Expected Output

```text
INITIAL_REGISTERS=[1200, 45]
UPDATED_SETPOINT=1450
READ_ONLY_REJECTED=ExceptionResponse(dev_id=1, function_code=134, exception_code=2)
```

## 7. Failure Simulation Example

```python
from pymodbus.client import ModbusTcpClient
from virtrig import FaultRuleConfig, SyncSimulationHarness

with SyncSimulationHarness(
    "examples/tutorials/modbus_plc/plc_profile.yaml", ephemeral_ports=True
) as sim:
    host, port = sim.get_address("pump-plc")
    sim.inject_fault(
        FaultRuleConfig(id="plc-outage", device_id="pump-plc", kind="connection_refused")
    )
    down = ModbusTcpClient(host=host, port=port, timeout=0.5, retries=0)
    assert down.connect() is False
    down.close()

    sim.remove_fault("plc-outage")
    up = ModbusTcpClient(host=host, port=port, timeout=1.5, retries=0)
    assert up.connect() is True
    assert up.read_holding_registers(address=0, count=1, device_id=1).registers == [1200]
    up.close()
```

## 8. Troubleshooting
- **`unit_id` typo rejected:** Use `unit_ids: [1]` (list), validated strictly by `virtrig validate`.
- **`pymodbus` parameter name:** `pymodbus >= 3.10` uses `device_id=1` (older `3.7`–`3.9` used `slave=1`).

## 9. Limitations
- Implements verified Modbus V1.1b3 subset (FC `0x01`–`0x06`, `0x0F`, `0x10`, typed registers `INT16`–`FLOAT64`/`STRING`, exceptions `0x01`–`0x04`, `0x06`, `0x0B`). File/FIFO/MEI function codes and PLC ladder runtimes are out of scope.
- Multiple `unit_ids` on one device share its register map; define separate device entries for isolated register tables.

## 10. Source References
- [`docs/tutorials/01_modbus_without_physical_plc.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/tutorials/01_modbus_without_physical_plc.md)
- [`tests/test_tutorials.py`](https://github.com/WIKKIwk/VirtRig/blob/main/tests/test_tutorials.py)
- [`docs/protocols/MODBUS_TCP.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/protocols/MODBUS_TCP.md)
