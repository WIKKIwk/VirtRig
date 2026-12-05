# Protocol Specifications & Primary Sources

> **Policy:** VirtRig never invents hardware specifications or claims full vendor compatibility without independent verification against primary specifications and real external clients. Every implemented protocol must document both its **verified supported subset** and its **explicitly unsupported functionality**.

---

## 1. TCP/IP Transport & Generic Framing (Milestone 1 — Implemented)

### Primary Standards
- **IETF RFC 9293** — *Transmission Control Protocol (TCP)* (`https://datatracker.ietf.org/doc/html/rfc9293`), obsoleting RFC 793.
  - Key semantics enforced by VirtRig: TCP is a reliable, ordered **byte stream** without inherent message boundaries. Clients and servers must handle coalesced frames and fragmented reads.

### Framing Modes Supported in Milestone 1 (Generic TCP Device)
| Mode | Wire Format | Use Cases |
| :--- | :--- | :--- |
| `delimiter` | Arbitrary byte delimiter (default `\n` or `\r\n`), stripped or preserved per config | ASCII instrument protocols (SCPI, MT-SICS, barcode scanners, line-based telemetry) |
| `length_prefix` | Unsigned big-endian or little-endian integer header (`1`, `2`, or `4` bytes) followed by payload bytes | Custom binary controllers, proprietary PLC gateways, framed binary telemetry |
| `fixed_length` | Constant `N`-byte messages | Fixed-packet embedded controllers and binary status frames |
| `raw` | Pass-through read chunks (up to `max_frame_bytes`) | Ad-hoc request/response testing where transport chunks map directly to handlers |

### Explicitly Unsupported in Milestone 1
- TLS/mTLS transport encryption (planned for a future transport plugin).
- UDP datagram transport and OS serial/PTY transports (planned in roadmap).
- TCP kernel-level packet manipulation (SYN/ACK flag forging, IP fragmentation); VirtRig operates in user-space via `asyncio` sockets.

---

## 2. Modbus TCP (MVP Scope — Planned for Milestone 2)

### Primary Specifications
1. **MODBUS Application Protocol Specification V1.1b3** (Modbus Organization, April 26, 2012)
   - Reference file: `Modbus_Application_Protocol_V1_1b3.pdf` (`https://modbus.org/specs.php`)
   - Defines the Layer-7 Protocol Data Unit (PDU): 1-byte Function Code + Data field (max 253 bytes), the four primary data tables (Coils, Discrete Inputs, Input Registers, Holding Registers), and Exception Responses (`Function Code | 0x80` + 1-byte Exception Code: `0x01` Illegal Function, `0x02` Illegal Data Address, `0x03` Illegal Data Value, `0x04` Server Device Failure).
2. **MODBUS Messaging on TCP/IP Implementation Guide V1.0b** (Modbus Organization, October 24, 2006)
   - Reference file: `Modbus_Messaging_Implementation_Guide_V1_0b.pdf` (`https://modbus.org/specs.php`)
   - Defines the 7-byte **MBAP Header** prepended to the PDU over TCP (default port 502; configurable ephemeral port in VirtRig):
     - Transaction Identifier: 2 bytes (big-endian, echoed by server)
     - Protocol Identifier: 2 bytes (`0x0000` for Modbus)
     - Length: 2 bytes (number of following bytes: Unit ID + PDU)
     - Unit Identifier: 1 byte

### Planned Library Strategy
- Prefer wrapping **PyModbus** (`https://github.com/pymodbus-dev/pymodbus`, BSD-3-Clause) or validating directly against independent `pymodbus` clients in conformance tests, rather than re-inventing full PDU codecs unless fault-injection hooks require thin MBAP framing interception.

### Planned MVP Function Code Subset (Milestone 2)
- `0x01` — Read Coils
- `0x02` — Read Discrete Inputs
- `0x03` — Read Holding Registers
- `0x04` — Read Input Registers
- `0x05` — Write Single Coil
- `0x06` — Write Single Register
- `0x0F` (15) — Write Multiple Coils
- `0x10` (16) — Write Multiple Registers
- Standard Exception Responses (`0x01`–`0x04`)

### Explicitly Out of Scope for MVP
- Modbus RTU / ASCII over serial (deferred until Serial/PTY transport milestone).
- File Record function codes (`0x14`, `0x15`), FIFO Queue (`0x18`), Encapsulated Interface Transport (`0x2B` / MEI), and Modbus Security (TLS port 802).
- Vendor-proprietary function codes (`65–72`, `100–110`).

---

## 3. MT-SICS Weighing Scale Protocol (MVP Scope — Planned for Milestone 2)

### Primary Specifications & Open References
1. **METTLER TOLEDO Reference Manual: MT-SICS Basic-S Balances** (Document No. `11780447`, METTLER TOLEDO, `https://www.mt.com/sics-classic`)
2. Clean-room open-source reference implementation reviewed during research: **`mdcurt/mt-sics-emulator`** (`https://github.com/mdcurt/mt-sics-emulator`, MIT License) — confirms public interoperability behavior for Level 0 and Level 1 commands without proprietary firmware.

### Verified Wire Format & Syntax Rules
- **Encoding:** 7-bit ASCII text.
- **Line Termination:** Every command and response is terminated by `CRLF` (`\r\n`, `0x0D 0x0A`).
- **Parameters:** Uppercase command tokens; parameters separated by a single ASCII space (`0x20`).
- **General Error Responses:**
  - `ES\r\n` — Syntax error (unrecognized command or invalid format)
  - `ET\r\n` — Transmission error
  - `EL\r\n` — Logical error (recognized command, invalid parameter or disallowed state)

### Planned MVP Command Subset (Level 0 & Core Level 1 — Milestone 2)
| Command | Meaning | Verified Response Formats |
| :--- | :--- | :--- |
| `I0` | Inquiry of implemented MT-SICS commands | `I0 B <level> "<cmd>"\r\n` ... `I0 A <level> "<cmd>"\r\n` |
| `S` | Send stable net weight value | `S S <weight> <unit>\r\n` (stable), `S I\r\n` (not executable / timeout), `S +\r\n` (overload), `S -\r\n` (underload) |
| `SI` | Send weight value immediately | `S S <weight> <unit>\r\n` (stable) or `S D <weight> <unit>\r\n` (dynamic/unstable), plus `S I`, `S +`, `S -` |
| `Z` | Zero balance (stable) | `Z A\r\n` (zeroed), `Z I\r\n` (not executable), `Z +\r\n` / `Z -\r\n` (range exceeded) |
| `ZI` | Zero immediately | `Z S\r\n` (stable) or `Z D\r\n` (dynamic), or `Z I`, `Z +`, `Z -` |
| `T` | Tare (stable) | `T S <tare_weight> <unit>\r\n` (tared), `T I\r\n`, `T +\r\n`, `T -\r\n` |
| `TA` | Inquiry or set tare weight | `TA A <tare_weight> <unit>\r\n` (query/set accepted), `TA I\r\n`, `TA L\r\n` (logical error) |
| `TAC` | Clear tare value | `TAC A\r\n` or `TAC I\r\n` |
| `@` | Reset / cancel active commands | `I4 A "<serial_number>"\r\n` (after reset) |

### Explicitly Out of Scope for MVP
- MT-SICS Level 2 and Level 3 vendor/model-specific commands (display control, draft shield motors, calibration menus, printer configuration, batching firmware extensions).
- Claiming full compatibility with any specific Mettler Toledo, Ohaus, or Sartorius balance model firmware.
- Physical RS-232 hardware flow control (RTS/CTS, DTR/DSR) until the Serial transport milestone.
