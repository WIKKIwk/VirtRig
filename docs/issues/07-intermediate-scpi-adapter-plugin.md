# [Intermediate] SCPI-1999 / IEEE 488.2 Virtual Instrument Adapter Plugin

- **Difficulty:** Intermediate
- **Suggested Labels:** `enhancement`, `protocol`, `help wanted`

## Problem Statement
Lab and hardware-in-the-loop engineers frequently integrate with SCPI-1999 / IEEE 488.2 instruments (bench power supplies, DMMs, electronic loads) over raw TCP sockets (commonly port `5025`) or POSIX PTYs. Currently users must approximate SCPI with `generic_tcp` regex rules, which lack native IEEE 488.2 error queues (`SYST:ERR?`) and semicolon-chained command dispatch.

## Verified Source References
- IEEE 488.2-1992 & SCPI-1999 Standard Commands for Programmable Instruments.
- `docs/TUTORIAL_FIRST_ADAPTER.md` & `docs/PLUGIN_DEVELOPMENT.md`.

## Relevant Source Files
- New adapter under `src/virtrig/protocols/scpi.py` (or standalone `virtrig.protocols` entry-point plugin)
- `src/virtrig/testing/adapter_suite.py` (`verify_adapter_contract`)
- `tests/test_scpi.py` (new)

## Implementation Constraints
- Document the exact supported SCPI subset (`*IDN?`, `*RST`, `*CLS`, `*OPC?`, `*ESR?`, `SYST:ERR?`, plus declarative command/query tree); do not claim full vendor instrument compliance.
- Implement `build_protocol_fault(...)` to inject SCPI error queue entries or syntax errors (`-113,"Undefined header"`).
- Zero new mandatory runtime dependencies.

## Acceptance Criteria
- Supports semicolon-chained commands on a single line (e.g., `OUTP ON;MEAS:VOLT?`) and FIFO SCPI error queue (`0,"No error"` when empty).
- Passes `verify_adapter_contract(...)` over real local TCP.

## Required Tests
- Contract suite + independent client tests (raw TCP socket and/or `pyvisa-py` `TCPIP::127.0.0.1::<port>::SOCKET`) verifying queries, error queue, reset, and fault recovery.
