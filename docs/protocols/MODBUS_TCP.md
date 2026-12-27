# Modbus TCP Protocol Adapter (`modbus_tcp`)

## Primary Specifications

- **MODBUS Application Protocol Specification V1.1b3** (Modbus Organization, April 26, 2012)
- **MODBUS Messaging on TCP/IP Implementation Guide V1.0b** (Modbus Organization, October 24, 2006)
- PDU decoding and encoding powered by **PyModbus** (`pymodbus>=3.16.2,<3.17`, BSD-3-Clause). The minimum version keeps reads of input registers (FC04) distinct from reads of holding registers (FC03). See [ADR-0004](../adr/0004-modbus-pymodbus-and-transport-refusal.md).
- Wire framing handled by VirtRig's `ModbusMbapFramer` (`mode: "modbus_mbap"`, automatically selected when `framing` is omitted).

---

## Verified Supported Function Codes

| Code (Hex) | Code (Dec) | Function Name | Limits Enforced (V1.1b3) | Status |
| :--- | :--- | :--- | :--- | :--- |
| `0x01` | 1 | Read Coils | Quantity `1..2000` | Supported & Conformance-Tested |
| `0x02` | 2 | Read Discrete Inputs | Quantity `1..2000` | Supported & Conformance-Tested |
| `0x03` | 3 | Read Holding Registers | Quantity `1..125` | Supported & Conformance-Tested |
| `0x04` | 4 | Read Input Registers | Quantity `1..125` | Supported & Conformance-Tested |
| `0x05` | 5 | Write Single Coil | Value `0x0000` or `0xFF00` | Supported & Conformance-Tested |
| `0x06` | 6 | Write Single Register | Value `0x0000..0xFFFF` | Supported & Conformance-Tested |
| `0x0F` | 15 | Write Multiple Coils | Quantity `1..1968`, exact byte count | Supported & Conformance-Tested |
| `0x10` | 16 | Write Multiple Registers | Quantity `1..123`, exact byte count | Supported & Conformance-Tested |

---

## Supported Standard Exception Responses

| Code | Name | Trigger Condition |
| :--- | :--- | :--- |
| `0x01` | Illegal Function | Any function code outside the supported subset |
| `0x02` | Illegal Data Address | Unmapped address (when `allow_unmapped_reads: false`) or write to `read_only_coils` / `read_only_holding_registers` |
| `0x03` | Illegal Data Value | Quantity out of spec bounds, invalid `0x05` coil constant, or byte-count mismatch |
| `0x04` | Server Device Failure | Injected via `kind: protocol_error` fault (default code `4`) |
| `0x06` | Server Device Busy | Injected via `kind: protocol_error` with `protocol_error_code: 6` |
| `0x0B` | Gateway Target Device Failed to Respond | Request targets an unconfigured `unit_id` when `strict_unit_id: true` and `unknown_unit_behavior: "exception"` |

---

## Typed Multi-Register Mapping & Byte/Word Order

Industrial PLCs store multi-register values (`INT16`, `UINT16`, `INT32`, `UINT32`, `INT64`, `UINT64`, `FLOAT32`, `FLOAT64`, `STRING`) across consecutive 16-bit registers using vendor-specific byte/word orderings. VirtRig reuses PyModbus's `ModbusClientMixin.convert_to_registers` / `convert_from_registers` codecs (without reimplementing binary packing) and supports all four standard Modbus byte/word orders:

| `order` | Byte/Word Layout | Common Vendor Convention |
| :--- | :--- | :--- |
| `ABCD` | Big-endian bytes, big-endian words (default) | Standard Modbus / Siemens |
| `CDAB` | Big-endian bytes, little-endian words | Modicon / Schneider / many VFDs |
| `BADC` | Little-endian bytes, big-endian words | Byte-swapped big-endian |
| `DCBA` | Little-endian bytes, little-endian words | Little-endian byte & word |

Configure typed registers via `typed_holding_registers` or `typed_input_registers`:

```yaml
protocol_options:
  unit_ids: [1]
  typed_holding_registers:
    - address: 10
      data_type: float32
      value: 23.75
      order: CDAB
    - address: 20
      data_type: int32
      value: -42000
      order: BADC
      read_only: true
    - address: 30
      data_type: string
      value: "PLC1"
```

When `read_only: true` is set on a typed holding register, **every** 16-bit register address spanned by that value is protected against writes (`0x02` Illegal Data Address).

---

## Dynamic State & Scenario Integration

All four tables (`coils`, `discrete_inputs`, `input_registers`, `holding_registers`) live in `DeviceStateStore`. Scenarios and tests can update individual registers dynamically via dot notation without overwriting sibling addresses:

```yaml
- action: set_state
  device_id: conveyor-plc
  state_updates:
    holding_register.0: 1250
    input_register.1: 42
    coil.0: true
```

---

## Explicitly Unsupported

- Modbus RTU / ASCII over serial ports (deferred until Serial/PTY transport milestone).
- File record function codes (`0x14`, `0x15`), FIFO Queue (`0x18`), Encapsulated Interface Transport (`0x2B` / MEI), and Diagnostics (`0x08`).
- Modbus Security over TLS (port 802).
- Vendor-proprietary function codes (`65–72`, `100–110`).
