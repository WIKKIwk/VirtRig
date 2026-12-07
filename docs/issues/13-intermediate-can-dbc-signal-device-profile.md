# Add a declarative virtual CAN ECU profile and `cantools` DBC integration example over Linux `vcan0`

**Difficulty:** Intermediate  
**Target Expertise:** Embedded Systems, Automotive / Robotics, Python, SocketCAN  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `device-profile`

---

## Actual Developer Problem
Automotive and industrial engineers rarely work with raw hexadecimal CAN payloads alone—they decode typed engineering signals (RPM, coolant temperature, battery pack voltage, fault flags) defined in **DBC** files using libraries like `cantools` alongside `python-can` over Linux SocketCAN (`vcan0`). Developers want a reproducible way to simulate a stateful virtual CAN ECU that responds to diagnostic/command frames and emits faulted or delayed frames in CI without physical CAN hardware.

## Evidence and Verified Source URLs
- [`cantools/cantools#369`](https://github.com/cantools/cantools/issues/369) & [`cantools/cantools#504`](https://github.com/cantools/cantools/issues/504) — Real developer pain points validating DBC signal byte order, float decoding, and frame handling.
- [`canopen-python/canopen#670`](https://github.com/canopen-python/canopen/issues/670) — Testing CAN clients against congested or degraded bus conditions.
- [`linux-can/can-utils#511`](https://github.com/linux-can/can-utils/issues/511) — Developers seeking lightweight Linux `vcan` vehicle/ECU emulation.
- [`src/virtrig/transport/socketcan.py`](../../src/virtrig/transport/socketcan.py) — Built-in VirtRig `SocketCanTransport` encoding CAN frames as binary payloads (`<IB3x8s` / CAN FD).

## Why This Task Matters
Providing a clean, synthetic DBC + VirtRig YAML profile + independent `cantools`/`python-can` client shows automotive and robotics teams how to pair VirtRig's deterministic fault injection (`delay`, `drop_response`, `malformed_payload`) with standard DBC workflows—without bloating VirtRig's core dependencies.

## Current VirtRig Behavior
VirtRig supports `transport.type: socketcan` with `framing.mode: raw` and binary hex rules in `generic_tcp` (`match_hex` / `response_hex`), plus fault injection on CAN frames, but ships no DBC-backed virtual CAN ECU example under `examples/`.

## Relevant Files and Architecture
- `examples/can_ecu/` (new example directory) — Synthetic `.dbc` file, VirtRig YAML profile (`transport.type: socketcan`), independent client script (zero VirtRig imports), and `README.md`.
- `src/virtrig/transport/socketcan.py` — Wire frame format (`struct can_frame`) passed between `SocketCanTransport` and `GenericTcpAdapter`.
- `src/virtrig/protocols/generic_tcp.py` — Binary `match_hex` / `response_hex` rule support.
- `docs/hardware/CAN.md` — Link the new example once verified.

## Suggested Proven Solution or Reference Implementation
1. Author a minimal, clean-room synthetic DBC file (e.g., `battery_ecu.dbc` with 2–3 messages: command request `0x200`, telemetry response `0x201` with voltage/current/SOC signals, and fault/status frame `0x202`).
2. Author a VirtRig YAML profile attaching `transport.type: socketcan` (`channel: vcan0`) with `protocol: generic_tcp` binary hex rules responding to the request frame.
3. Build an independent client script (importing `cantools` and `python-can`, zero VirtRig imports) that encodes requests via DBC, decodes responses, and verifies timeout/corruption handling when VirtRig injects `drop_response` or `malformed_payload`.

## Explicit Scope and Non-Goals
- **In scope:** Synthetic DBC file, YAML profile, independent client script, README with setup commands, and Linux `vcan0` verification test (cleanly skipped when `vcan0` or optional `cantools` is absent).
- **Non-goals:** Do **not** add `cantools` or `python-can` to `pyproject.toml` runtime dependencies; do **not** include proprietary OEM DBC files; do **not** implement a full ISO-TP or UDS stack inside VirtRig core.

## Required Environment and Dependencies
- Linux host with `vcan0` provisioned (`sudo modprobe vcan && sudo ip link add dev vcan0 type vcan && sudo ip link set up vcan0`).
- Optional example dependencies (`cantools`, `python-can`) documented in `examples/can_ecu/README.md` (not core `pyproject.toml`).

## Measurable Acceptance Criteria
1. `uv run virtrig validate examples/can_ecu/<profile>.yaml` passes cleanly.
2. Independent `cantools` + `python-can` client decodes real DBC signals returned by VirtRig over `vcan0` and verifies at least 1 injected fault path (`drop_response` or `malformed_payload`).
3. Example README clearly documents Linux-only prerequisites, `cantools`/`python-can` installation, and license notice (`python-can` is `LGPL-3.0`).

## Required Tests
- Automated `pytest` test skipping cleanly if not on Linux, if `vcan0` is missing, or if `cantools`/`python-can` are not installed.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests`.

## Platform Limitations
- Live execution requires Linux with `vcan` kernel module; `virtrig validate` works on all platforms.

## Security and Privilege Restrictions
- Strictly synthetic DBC signals; zero OEM/proprietary vehicle data.
- Never invoke `sudo` or `modprobe` from Python code.
