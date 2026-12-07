# Industrial, Lab & Peripheral Hardware Virtualization (`docs/hardware/INDUSTRIAL.md`)

**Category:** PLCs, Weighing Scales, SCPI Lab Instruments, RFID Readers & Virtual Printers  
**Last Verified:** `2026-12-07`  
**VirtRig Built-in Support:** `modbus_tcp`, `modbus_rtu`, `mt_sics`, `generic_tcp`, `replay` (all `VERIFIED`)

---

## 1. Industrial Weighing Scales (MT-SICS) — **`VERIFIED` (Built-in)**
- **VirtRig Adapter:** `MtSicsScaleAdapter` (`protocol: mt_sics`) over `tcp` (all OSes) or `pty` (Linux/macOS).
- **Verified Capabilities:** METTLER TOLEDO MT-SICS Level 0 & Level 1 (`I0`–`I4`, `S`, `SI`, continuous `SIR`, `Z`, `ZI`, `T`, `TI`, `TA`, `TAC`, `@`, `ES`/`ET`/`EL`), 10-char right-aligned fields, gross/net/tare/zero, overload/underload, deterministic faults.
- **Independent Verification:** Verified over TCP with Python, Rust, Go, Node.js, C11 POSIX, and over POSIX PTY with `pyserial` and C11 `termios`. See [`docs/protocols/MT_SICS.md`](../protocols/MT_SICS.md).

---

## 2. Programmable Logic Controllers (PLCs) — **`VERIFIED` (Modbus) / `PARTIALLY VERIFIED` (OPC UA)**
- **Modbus TCP & Modbus RTU (`VERIFIED`, built-in):**
  - VirtRig's `ModbusTcpAdapter` and `ModbusRtuAdapter` reuse **`pymodbus`** (`BSD-3-Clause`) PDU codecs and `FramerRTU` CRC-16, supporting FC `0x01`–`0x06`, `0x0F`, `0x10`, typed registers (`INT16`–`FLOAT64`, `STRING` in `ABCD`/`CDAB`/`BADC`/`DCBA`), read-only maps, and standard exceptions.
  - Independently verified with C `libmodbus 3.1.11`, Node.js `modbus-serial 8.0.25`, Go `simonvetter/modbus v1.6.4`, Rust `tokio-modbus 0.17.0`, Python `pymodbus` (`AsyncModbusTcpClient` + `ModbusSerialClient` over PTY), and C11 POSIX.
- **OPC UA (`PARTIALLY VERIFIED`, external / future optional plugin):**
  - **`open62541/open62541`** (<https://github.com/open62541/open62541>, `v1.5.10`, `2026-10-30`, `3,301` stars, `MPL-2.0`): mature C99 OPC UA server/client stack.
  - **`FreeOpcUa/opcua-asyncio`** (<https://github.com/FreeOpcUa/opcua-asyncio>, `v2.2.0`, `2026-12-06`, `1,526` stars, `LGPL-3.0`): pure-Python async OPC UA server/client.
  - **VirtRig Position:** Do not reimplement OPC UA binary security/ASN.1; integrate via optional external composition or future plugin if community demand warrants it.

---

## 3. SCPI-1999 / IEEE 488.2 Laboratory Instruments — **`PARTIALLY VERIFIED` (Open Community Issue `#7`)**
- **Protocol:** ASCII command-response over raw TCP (`port 5025`, `TCPIP::<host>::<port>::SOCKET`) or serial/PTY (`*IDN?`, `*RST`, `*OPC?`, `*ESR?`, `SYST:ERR?`, subsystem trees).
- **Existing Alternative — `pyvisa/pyvisa-sim`:**
  - **Source:** <https://github.com/pyvisa/pyvisa-sim> (`v0.7.0`, `2025-04-07`, `96` stars, `MIT`).
  - **Limitation:** Runs strictly **in-process inside Python PyVISA** (`@sim` backend); non-Python clients, LabVIEW, MATLAB, or raw TCP socket clients cannot connect to it over a real OS socket or PTY.
- **VirtRig Path:** Reserved as an open community contribution in [Issue #7](https://github.com/WIKKIwk/VirtRig/issues/7) (SCPI-1999 adapter plugin over real TCP/PTY).

---

## 4. RFID Readers & Barcode Scanners — **`VERIFIED` (TCP/Serial Mode)**
- **Protocol Reality:**
  - Industrial fixed UHF RFID readers (e.g., Impinj/Zebra) commonly expose **LLRP** (EPCglobal Low Level Reader Protocol, binary TCP port `5084`) or **ASCII/JSON over TCP/Serial**.
  - Industrial barcode scanners commonly expose **TCP raw sockets**, **RS-232 / USB-CDC serial**, or **USB HID**.
- **VirtRig Today:** Declarative ASCII/binary TCP & serial RFID/barcode responders can be modeled directly today using `generic_tcp` (`delimiter` / `length_prefix` / `fixed_length` framing + regex state capture) over `tcp` (all OSes) or `pty` (Linux/macOS) without writing any core code.

---

## 5. Virtual Printers (Label Printers & IPP) — **`VERIFIED` (Raw 9100) / `PARTIALLY VERIFIED` (IPP)**
- **Raw Socket Label Printers (`VERIFIED`, built-in):**
  - Industrial ZPL/EPL/ESC-POS thermal label printers commonly listen on raw TCP **port `9100`** (JetDirect) or serial/PTY. VirtRig's `examples/factory_station/` already demonstrates a stateful virtual TCP label printer using `generic_tcp`.
- **Standard OS IPP / AirPrint Printers (`PARTIALLY VERIFIED`, external Apache-2.0 tools):**
  - **`istopwg/ippsample`** (<https://github.com/istopwg/ippsample>, `v2026.04`, `2026-04-10`, `250` stars, `Apache-2.0`): official IEEE-ISTO Printer Working Group `ippeveprinter` / `ippserver` that advertises real IPP Everywhere virtual printers discoverable by CUPS, macOS, and Windows!
  - **`michaelrsweet/pappl`** (<https://github.com/michaelrsweet/pappl>, `v1.4.13`, `2026-11-27`, `351` stars, `Apache-2.0`): Printer Application Framework by the CUPS author for building virtual printer applications.
  - **VirtRig Position:** Reuse `ippsample` (`ippeveprinter`) or `pappl` for OS-level IPP printer testing rather than implementing an IPP/mDNS server inside VirtRig core.
