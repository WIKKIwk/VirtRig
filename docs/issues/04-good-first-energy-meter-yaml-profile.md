# [Good First Issue] Add Synthetic Modbus Energy Meter YAML Profile (`examples/profiles/`)

- **Difficulty:** Beginner
- **Suggested Labels:** `good first issue`, `device-profile`

## Problem Statement
Developers testing energy monitoring, HVAC, or solar-inverter integrations frequently deal with Modbus meters exposing `FLOAT32` (`CDAB` or `ABCD`) electrical measurements (voltage, current, active power, frequency) across input and holding registers. Adding a clean, synthetic YAML profile gives new users a realistic starting template.

## Verified Source References
- [`aldas/modbus-tcp-client#71`](https://github.com/aldas/modbus-tcp-client/issues/71) (meter `FLOAT32` register decoding).
- `docs/CONTRIBUTING_PROFILES.md`.
- `docs/protocols/MODBUS_TCP.md`.

## Relevant Source Files
- `examples/profiles/modbus_energy_meter.yaml` (new)
- `tests/test_pytest_plugin.py` (or a new profile test)

## Implementation Constraints
- Use synthetic, clearly documented register addresses (do not copy proprietary copyrighted vendor PDF tables verbatim).
- No core engine changes; must use existing `modbus_tcp` `typed_input_registers` / `typed_holding_registers` and `read_only_holding_registers`.

## Acceptance Criteria
- `virtrig validate examples/profiles/modbus_energy_meter.yaml` passes.
- An independent `AsyncModbusTcpClient` reads voltage, current, and power registers and verifies read-only protection on calibration registers (`0x02`).

## Required Tests
- Automated real-TCP test using `SimulationHarness` or `virtrig_harness`.
- `uv run ruff check . && uv run mypy src tests examples scripts`
