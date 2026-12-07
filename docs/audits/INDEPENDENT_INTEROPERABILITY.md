# Independent Cross-Language Interoperability Report

**Date:** 2026-12-07  
**VirtRig Version Tested:** `0.5.0rc1` (`main` commit `74d5d91`)  
**Execution Environments:**
- **Linux (`ubuntu-latest` x86_64):** GitHub Actions Run [`#47775004243`](https://github.com/WIKKIwk/VirtRig/actions/runs/47775004243) (C `libmodbus`, Node.js `modbus-serial`, Go `simonvetter/modbus`, Rust `tokio-modbus`)
- **macOS (`arm64`, Apple M4, macOS 27.3):** Local execution (Node.js `modbus-serial` on Node `v22.23.1`, C11 POSIX client compiled with Apple `clang 21.0.0`)

---

## 1. Objective

Validate VirtRig's wire-level protocol fidelity and fault/recovery semantics using **established, maintained, independent non-Python client stacks**—eliminating circular reliance on VirtRig's own implementation or its Python dependency (`pymodbus`).

No language-specific VirtRig SDKs were created; every client connected directly to VirtRig's real loopback TCP endpoints (`127.0.0.1:<ephemeral_port>`).

---

## 2. Ecosystem Evaluation & Execution Matrix

| Ecosystem | Selected Client Library | Version Tested / Latest | License | Maintenance Status | Execution Status | Protocols Verified |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **Rust** | [`slowtec/tokio-modbus`](https://github.com/slowtec/tokio-modbus) | `0.17.0` | MIT OR Apache-2.0 | Active | **EXECUTED (PASS — 6/6)** | `modbus_tcp`, `mt_sics`, `generic_tcp` |
| **Go** | [`simonvetter/modbus`](https://github.com/simonvetter/modbus) *(replaces archived `goburrow/modbus`)* | `v1.6.4` | MIT | Active | **EXECUTED (PASS — 6/6)** | `modbus_tcp`, `modbus_rtu` (`rtuovertcp://`), `mt_sics`, `generic_tcp` |
| **JavaScript / TypeScript (Node.js)** | [`yaacov/node-modbus-serial`](https://github.com/yaacov/node-modbus-serial) *(alternative: `jsmodbus`, MIT)* | `8.0.25` (Node `v22.23.1` & `v24.22.3`) | ISC | Active | **EXECUTED (PASS — 7/7)** | `modbus_tcp`, `modbus_rtu` (`connectTelnet`), `mt_sics`, `generic_tcp` |
| **C / C++ (Library)** | [`stephane/libmodbus`](https://github.com/stephane/libmodbus) | `3.1.11` | LGPL-2.1-or-later | Active | **EXECUTED (PASS — 4/4)** | `modbus_tcp` |
| **C (Standalone POSIX)** | Raw C11 POSIX sockets + independent Modbus CRC-16 | Apple `clang 21.0.0` | Project Apache-2.0 | Reproducible script | **EXECUTED (PASS — 4/4)** | `modbus_tcp`, `modbus_rtu`, `mt_sics` |
| **C# (.NET)** | [`NModbus`](https://github.com/NModbus/NModbus) | Evaluated only | MIT | Active | **NOT EXECUTED** | Not claimed (evaluated for license/maintenance only) |
| **Java (JVM)** | [`digitalpetri/modbus`](https://github.com/digitalpetri/modbus) | Evaluated only | EPL-2.0 (weak copyleft) | Active | **NOT EXECUTED** | Not claimed (evaluated for license/maintenance only) |

> **Honest Scope Boundary:** Compatibility is claimed **only** for the clients and protocols actually executed over real TCP sockets above. C# (`NModbus`) and Java (`digitalpetri/modbus`) were evaluated for licensing and maintenance health but have not yet been executed in this suite.

---

## 3. Executed Test Coverage & Observed Results

All suites were orchestrated against live VirtRig devices via [`scripts/interop/run_interop.py`](../../scripts/interop/run_interop.py) and `.github/workflows/interop.yml` (manual `workflow_dispatch`):

| Scenario Verified | C (`libmodbus 3.1.11`) | Node.js (`modbus-serial 8.0.25`) | Go (`simonvetter/modbus v1.6.4`) | Rust (`tokio-modbus 0.17.0`) | C11 POSIX (`clang 21.0.0`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Normal Modbus TCP reads/writes (HR/IR/Coils/DI) | PASS | PASS (FC `0x01`/`0x02`/`0x03`/`0x04`/`0x05`/`0x06`/`0x0F`/`0x10`) | PASS | PASS (FC `0x01`/`0x02`/`0x03`/`0x04`/`0x05`/`0x06`/`0x0F`/`0x10`) | PASS (FC `0x03`) |
| Typed `float32` (`CDAB`, `word_order: little`) | — | PASS (`25.5`) | PASS (`25.5`) | PASS (`25.5`) | — |
| Read-only register write rejection (`0x02` Illegal Data Address) | PASS (`EMBXILADD`) | PASS (`modbusCode === 2`) | PASS (`ErrIllegalDataAddress`) | PASS (`ExceptionCode::IllegalDataAddress`) | — |
| Injected `protocol_error` (`0x06` Server Device Busy) + recovery | PASS (`EMBXSBUSY`) | PASS (`modbusCode === 6`) | PASS (`ErrServerDeviceBusy`) | PASS (`ExceptionCode::ServerDeviceBusy`) | — |
| Injected `malformed_payload` (`deadbeef0102`) + reconnect recovery | — | PASS (`504.66 ms`) | PASS | PASS (`402.51 ms`) | — |
| Injected `drop_response` client timeout + recovery | PASS (`ETIMEDOUT`) | PASS (`ETIMEDOUT`, `304.89 ms`) | PASS (`ErrRequestTimedOut`) | PASS (`302.88 ms`) | PASS (`EAGAIN`/`EWOULDBLOCK`) |
| Abrupt `disconnect` + OS-level `ECONNREFUSED` + same-port recovery | PASS (`ECONNREFUSED`) | PASS (`507.25 ms`) | PASS | PASS (`1.25 ms`) | PASS (`ECONNREFUSED`) |
| Modbus RTU-over-TCP (CRC-16) | — | PASS (`connectTelnet`, `2.46 ms`) | PASS (`rtuovertcp://`) | — *(TCP feature)* | PASS (independent C CRC-16) |
| MT-SICS & Generic TCP (`S`, `T`, `ET` recovery, `PING`, `TEMP?`) | — | PASS (`4.56 ms`) | PASS | PASS (`0.55 ms`) | PASS (`S\r\n`) |

### Real-World Interoperability Finding During Testing
- **`modbus-serial` RTU-over-TCP method distinction:** During initial Node.js execution, `client.connectTcpRTUBuffered(...)` timed out against VirtRig's `modbus_rtu` TCP endpoint. Inspecting `modbus-serial@8.0.25/ports/tcprtubufferedport.js` confirmed that `connectTcpRTUBuffered` actually parses 6-byte MBAP headers (Modbus TCP), whereas `client.connectTelnet(...)` speaks raw Modbus RTU-over-TCP (CRC-16 without MBAP). Switching to `connectTelnet` passed immediately (`2.46 ms`). This is a real third-party client quirk worth documenting for Node.js adopters.

---

## 4. Reproducing Locally

```bash
# Node.js (requires Node 18+ and npm)
mkdir -p /tmp/vt-node && cp scripts/interop/node_client/test_interop.mjs /tmp/vt-node/
(cd /tmp/vt-node && npm init -y && npm install modbus-serial)
uv run python scripts/interop/run_interop.py node /tmp/vt-node/test_interop.mjs

# C11 POSIX client (requires clang or gcc)
cc -std=c11 -Wall -Wextra -Werror scripts/interop/c_posix/interop.c -o /tmp/vt-c-posix
uv run python scripts/interop/run_interop.py /tmp/vt-c-posix

# Full 4-language Linux suite (C libmodbus + Node.js + Go + Rust)
# Trigger `.github/workflows/interop.yml` via GitHub Actions `workflow_dispatch`.
```
