# ADR-0004: PyModbus Codec Reuse and True OS-Level Connection Refusal

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

Two key design decisions arose during Milestone 2:
1. How to implement the Modbus TCP adapter without rewriting mature PDU serialization logic while preserving VirtRig's unified fault injection pipeline.
2. How to provide genuine client-observable **connection refusal** (`ConnectionRefusedError`) without conflating it with post-accept connection rejection (`unavailable`).

## Decisions

### 1. Reuse PyModbus PDU Codecs Inside `ModbusTcpAdapter`
- VirtRig depends on `pymodbus>=3.16.2,<3.17` (BSD-3-Clause, zero transitive runtime dependencies, verified compatible with Apache-2.0).
- In 3.16.1, `ReadInputRegistersRequest` inherits from `ReadHoldingRegistersRequest`. The adapter's first matching handler can therefore read the holding register bank for an input register request. Version 3.16.2 separates these request classes.
- Compatibility note: [PyModbus 3.17](https://github.com/pymodbus-dev/pymodbus/releases/tag/v3.17.0) removed `DecodePDU`. Update the TCP and RTU codecs before lifting this bound.
- `ModbusMbapFramer` frames incoming TCP byte streams into discrete MBAP ADUs (`6-byte header + length bytes`), while `ModbusTcpAdapter` uses `pymodbus.framer.FramerSocket` + `DecodePDU(is_server=True)` and standard PDU response/exception classes for spec-compliant decoding and encoding.
- Register and coil tables remain stored in VirtRig's `DeviceStateStore` so declarative YAML scenarios, triggers, assertions, and fault rules work identically across Generic TCP, Modbus TCP, and MT-SICS.

### 2. Separate `connection_refused` (Listener Closed) from `unavailable` (Listener Open)
- `unavailable`: Keeps the listening TCP socket bound, disconnects active clients, and immediately aborts newly accepted connections (`connection.rejected` event; clients observe `ConnectionResetError` or EOF).
- `connection_refused`: Records the bound `(host, port)`, cancels active connection tasks, and **closes the OS listening socket** (`asyncio.AbstractServer.close()` + `wait_closed()`). Clients connecting to `(host, port)` receive a genuine OS-level `ConnectionRefusedError` (`ECONNREFUSED`). Removing the fault re-binds the exact same `(host, port)`.

## Consequences

- **Positive:** Zero hand-rolled Modbus bit-packing bugs; authentic client-observable `ConnectionRefusedError`; unified fault injection works identically across all protocols.
- **Trade-off:** On ephemeral ports, another unrelated OS process could theoretically bind a freed port during a `connection_refused` window on a heavily loaded host (documented in `STATUS.md`).
