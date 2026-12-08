---
description: "Test Modbus RTU clients with CRC-16 framing over TCP (Linux, macOS, Windows) or POSIX PTY (Linux, macOS) using VirtRig v0.6.0 and pymodbus FramerRTU."
---
# Recipe: Modbus RTU (Over TCP & POSIX PTY)

## 1. Real Developer Problem
Industrial serial gateways and RS-485 fieldbus applications speak **Modbus RTU** with CRC-16 checksums, silent discard on CRC mismatch, and typed multi-register encoding (`CDAB`/`ABCD`). Testing RTU framing in CI usually fails because USB-RS485 adapters cannot run in cloud containers.

## 2. Required VirtRig Version & Supported OS
- **Minimum Version:** `v0.5.0` (Stable)
- **Supported Operating Systems:**
  - `transport.type: tcp` (RTU-over-TCP): **Linux, macOS, Windows**
  - `transport.type: pty` (POSIX PTY serial): **Linux, macOS only**

## 3. Minimal YAML Configuration

```yaml
seed: 42
devices:
  - id: rtu-meter
    protocol: modbus_rtu
    transport:
      type: tcp        # Switch to `type: pty` on Linux/macOS for POSIX serial clients
      host: 127.0.0.1
      port: 15021
    protocol_options:
      unit_ids: [1]
      holding_registers:
        0: 2300
      typed_holding_registers:
        - address: 10
          data_type: FLOAT32
          byte_order: CDAB
          value: 231.5
```

## 4. Installation & Execution

```bash
pip install virtrig
virtrig validate rtu_meter.yaml
virtrig run rtu_meter.yaml
```

## 5. Independent Client Example (Zero VirtRig Imports)

```python
from pymodbus.client import ModbusTcpClient
from pymodbus.framer import FramerType

client = ModbusTcpClient(host="127.0.0.1", port=15021, framer=FramerType.RTU, timeout=1.5)
assert client.connect()
rr = client.read_holding_registers(address=0, count=1, device_id=1)
print("REG0=", rr.registers[0])
rr_f32 = client.read_holding_registers(address=10, count=2, device_id=1)
print("RAW_CDAB_WORDS=", rr_f32.registers)
client.close()
```

*(On Linux/macOS with `transport.type: pty`, connect `pymodbus.client.ModbusSerialClient(port="/dev/pts/N", framer=FramerType.RTU)` directly.)*

## 6. Expected Output

```text
REG0= 2300
RAW_CDAB_WORDS= [0, 17255]
```

## 7. Failure Simulation Example

Inject corrupted CRC-16 bytes (`malformed_payload`) to verify that your RTU client rejects bad frames cleanly instead of accepting corrupt data:

```python
from virtrig import FaultRuleConfig

fault = FaultRuleConfig(
    id="corrupt-crc",
    device_id="rtu-meter",
    kind="malformed_payload",
    max_triggers=1,
)
```

## 8. Troubleshooting
- **Node.js `modbus-serial` timeouts:** Use `connectTelnet(host, port)` (not `connectTcpRTUBuffered()`, which expects MBAP headers).
- **Windows `pty` error:** Use `transport.type: tcp` (RTU-over-TCP) on Windows CI.

## 9. Limitations
- Does **not** emulate electrical RS-485 half-duplex direction switching, baud-rate inter-character timing, or Modbus RTU `t3.5` silence windows.
- CRC-16 computation/verification is delegated to `pymodbus.framer.FramerRTU`; invalid incoming CRCs are silently discarded per the Modbus RTU specification.

## 10. Source References
- [`docs/protocols/MODBUS_RTU_AND_SERIAL.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/protocols/MODBUS_RTU_AND_SERIAL.md)
- [`tests/test_modbus_rtu_and_pty.py`](https://github.com/WIKKIwk/VirtRig/blob/main/tests/test_modbus_rtu_and_pty.py)
- [`examples/manufacturing_batcher/`](https://github.com/WIKKIwk/VirtRig/tree/main/examples/manufacturing_batcher)
