# [Good First Issue] Add `virtrig init modbus_rtu` Starter Profile Template

- **Difficulty:** Beginner
- **Suggested Labels:** `good first issue`, `cli`, `dx`

## Problem Statement
`virtrig init` currently scaffolds `generic_tcp`, `modbus_tcp`, and `mt_sics` starter profiles, but lacks a ready-to-run `modbus_rtu` (RTU-over-TCP) template despite widespread use of Modbus RTU-over-TCP serial-to-Ethernet gateways.

## Verified Source References
- [`stephane/libmodbus#192`](https://github.com/stephane/libmodbus/issues/192) (RTU-over-TCP gateway demand).
- [`home-assistant/core#99784`](https://github.com/home-assistant/core/issues/99784) (multi-device `rtuovertcp` deployments).
- `docs/protocols/MODBUS_RTU_AND_SERIAL.md`.

## Relevant Source Files
- `src/virtrig/templates.py`
- `src/virtrig/cli.py`
- `tests/test_cli_and_cleanup.py`

## Implementation Constraints
- Must bind `127.0.0.1` by default (cross-platform Linux/macOS/Windows via `transport.type: tcp`).
- Must include a `typed_holding_registers` (`float32`, `CDAB`) example and clear inline comments noting POSIX `pty` usage on Linux/macOS.
- Zero new dependencies.

## Acceptance Criteria
- `virtrig init modbus_rtu -o rtu_plc.yaml` writes a valid YAML profile that passes `virtrig validate rtu_plc.yaml`.
- Running the generated profile accepts real `AsyncModbusTcpClient(..., framer=FramerType.RTU)` reads cleanly.

## Required Tests
- Extend `tests/test_cli_and_cleanup.py` to test `virtrig init modbus_rtu` + `virtrig validate`.
- `uv run ruff check . && uv run mypy src tests examples scripts`
