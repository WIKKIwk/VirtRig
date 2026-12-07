# [Good First Issue] Add Modbus V1.1b3 Quantity & Bit-Packing Boundary Conformance Tests

- **Difficulty:** Beginner
- **Suggested Labels:** `good first issue`, `testing`, `modbus`

## Problem Statement
Modbus Application Protocol V1.1b3 defines strict maximum quantities per request (`125` registers for FC `0x03`/`0x04`, `123` registers for FC `0x10`, `2000` coils/discrete inputs for FC `0x01`/`0x02`, `1968` coils for FC `0x0F`) and LSB-first bit-packing across byte boundaries (8/9/16/17 bits). Adding explicit boundary and off-by-one tests prevents regressions across both `modbus_tcp` and `modbus_rtu`.

## Verified Source References
- MODBUS Application Protocol Specification V1.1b3 (§6.1–§6.12).
- [`pymodbus-dev/pymodbus#2706`](https://github.com/pymodbus-dev/pymodbus/issues/2706) (discrete input bit ordering).
- `docs/protocols/MODBUS_TCP.md`.

## Relevant Source Files
- `src/virtrig/protocols/modbus_tcp.py`
- `src/virtrig/protocols/modbus_rtu.py`
- `tests/test_modbus_tcp.py`
- `tests/test_modbus_rtu_and_pty.py`

## Implementation Constraints
- Zero new runtime or dev dependencies.
- Use independent `pymodbus.client.AsyncModbusTcpClient` over real local TCP sockets (both MBAP and `FramerType.RTU`).
- Do not weaken existing assertions.

## Acceptance Criteria
- Reading exact max quantities (`125` holding/input regs, `2000` coils/discrete inputs) and writing exact max quantities (`123` holding regs, `1968` coils) succeed cleanly.
- Exceeding each limit by 1 (`126`, `124`, `2001`, `1969`) returns `ExceptionResponse` with `ExcCodes.ILLEGAL_VALUE` (`0x03`).
- Coil and discrete-input reads across 8, 9, 16, and 17 bits verify exact LSB-first bit ordering.

## Required Tests
- `uv run pytest -v tests/test_modbus_tcp.py tests/test_modbus_rtu_and_pty.py`
- `uv run ruff check . && uv run mypy src tests examples scripts`
