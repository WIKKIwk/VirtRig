# MT-SICS Virtual Weighing Scale Adapter (`mt_sics`)

## Primary Specification

- **METTLER TOLEDO Reference Manual: MT-SICS Basic-S Balances** (Document No. `11780447`, METTLER TOLEDO) and standard MT-SICS Level 0 & Level 1 command specifications.
- Wire framing: 7-bit ASCII terminated by `CRLF` (`\r\n`, `0x0D 0x0A`), automatically selected when `framing` is omitted.
- Weight values are formatted right-aligned in an exact **10-character field** (`<ID> <Status> <WeightValue:10> <Unit>\r\n`), e.g. `S S     129.07 g\r\n`.

---

## Verified Supported Command Subset

### Level 0 Commands

| Command | Purpose | Verified Responses |
| :--- | :--- | :--- |
| `I0` | List implemented MT-SICS commands | Multi-line `I0 B <level> "<cmd>"` ... final `I0 A <level> "<cmd>"`, or `I0 I` |
| `I1` | Query MT-SICS levels & versions | `I1 A "<levels>" "<v0>" "<v1>" "" ""`, or `I1 I` |
| `I2` | Query balance model & capacity | `I2 A "<model> <max_capacity> <unit>"`, or `I2 I` |
| `I3` | Query software version & TDNR | `I3 A "<sw_version> <tdnr>"`, or `I3 I` |
| `I4` | Query serial number | `I4 A "<serial_number>"`, or `I4 I` |
| `S` | Send stable net weight | `S S <weight:10> <unit>`, `S I` (unstable/busy), `S +` (overload), `S -` (underload) |
| `SI` | Send net weight immediately | `S S <weight:10> <unit>` (stable), `S D <weight:10> <unit>` (dynamic), `S I`, `S +`, `S -` |
| `SIR` | Send net weight immediately & repeat | Immediate `S S`/`S D`/`S +`/`S -`/`S I` plus periodic stream every `sir_interval_ms` until cancelled |
| `Z` | Zero balance (requires stability) | `Z A`, `Z I`, `Z +`, `Z -` |
| `ZI` | Zero balance immediately | `ZI S`, `ZI D`, `ZI I`, `ZI +`, `ZI -` |
| `@` | Reset / cancel active commands | Stops `SIR` stream, clears tare & busy state, responds `I4 A "<serial_number>"` |

### Level 1 Commands

| Command | Purpose | Verified Responses |
| :--- | :--- | :--- |
| `T` | Tare balance (requires stability) | `T S <tare:10> <unit>`, `T I`, `T +`, `T -` |
| `TI` | Tare balance immediately | `TI S <tare:10> <unit>`, `TI D <tare:10> <unit>`, `TI I`, `TI +`, `TI -` |
| `TA` | Query or preset tare weight | `TA` -> `TA A <tare:10> <unit>`; `TA <val> <unit>` -> `TA A ...` or `TA L` |
| `TAC` | Clear tare weight memory | `TAC A`, `TAC I`, `TAC L` |

### General Error Responses

- `ES` — Syntax error (unrecognized command)
- `EL` — Logical error (invalid arguments or out-of-range preset)
- `ET` — Transmission error (invalid non-ASCII bytes or injected via `kind: protocol_error` fault)

---

## Weight State Model

Stored in `DeviceStateStore` for dynamic inspection and scenario updates:
- `gross_weight`: raw physical load on pan
- `zero_offset`: stored zero reference
- `tare_weight`: stored tare memory
- `net_weight`: derived `(gross_weight - zero_offset) - tare_weight`
- `stable`: boolean stability flag (`S S` vs. `S D` / `S I`)
- `busy`: boolean simulated busy flag (`<CMD> I`)

---

## Explicitly Unsupported

- MT-SICS Level 2 and Level 3 vendor/model-specific commands (display messages `D`/`DW`, motorized draft shields, internal calibration weights, key-press events, batching extensions).
- Full firmware emulation of any specific commercial Mettler Toledo, Ohaus, or Sartorius hardware model.
- RS-232 serial hardware flow control (deferred until Serial/PTY transport milestone).
