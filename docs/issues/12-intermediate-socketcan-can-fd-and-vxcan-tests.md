# Add live Linux SocketCAN CAN FD (64-byte) and `vxcan` cross-namespace interoperability tests

**Difficulty:** Intermediate  
**Target Expertise:** Linux Systems, Automotive / Robotics / Embedded, Python, C (`can-utils`)  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `testing`

---

## Actual Developer Problem
Modern automotive, EV battery management, and industrial robotics networks increasingly use **CAN FD** (up to 64-byte payloads with Bit Rate Switch `BRS` and Error State Indicator `ESI` flags) and **containerized virtual CAN topologies** bridged via Linux `vxcan` pairs across network namespaces. While VirtRig's `SocketCanTransport` implements `CAN_RAW_FD_FRAMES` (72-byte `struct canfd_frame`) and can bind `vxcan` interfaces, only 16-byte Classical CAN frames on `vcan0` are currently live-verified in CI.

## Evidence and Verified Source URLs
- [`hardbyte/python-can#1538`](https://github.com/hardbyte/python-can/issues/1538) — Real-world `SocketcanBus` socket-option / kernel capability issues.
- [`linux-can/can-utils`](https://github.com/linux-can/can-utils) — Canonical `cansend` (`123##1...` CAN FD syntax) and `candump` tools.
- [`docs/research/SOCKETCAN_INTEGRATION.md`](../research/SOCKETCAN_INTEGRATION.md) — Verified Linux `struct canfd_frame` (`72` bytes), `CAN_RAW_FD_FRAMES`, and `vxcan` architecture audit.
- [`docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`](../audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md) — Current Classical CAN live `vcan0` CI verification evidence.

## Why This Task Matters
Automotive and robotics engineers evaluating VirtRig for CAN FD or containerized CI testing need live-verified evidence—not only unit tests—that 64-byte CAN FD frames, BRS/ESI flag bits, and `vxcan` namespace forwarding work reliably with `can-utils` and `python-can`.

## Current VirtRig Behavior
`src/virtrig/transport/socketcan.py` exposes `can_fd: bool`, enables `SOL_CAN_RAW` / `CAN_RAW_FD_FRAMES`, and decodes/encodes 72-byte `struct canfd_frame` payloads, verified via unit tests and Classical CAN live `vcan0` CI checks. Live 64-byte CAN FD round-trip tests and multi-namespace `vxcan` verification are not yet implemented.

## Relevant Files and Architecture
- `src/virtrig/transport/socketcan.py` — Stdlib `AF_CAN`/`SOCK_RAW`/`CAN_RAW` transport (`struct can_frame` & `struct canfd_frame`).
- `tests/test_socketcan_transport.py` — Unit and live `vcan0` tests (gracefully skipped on non-Linux or when `vcan0` is absent).
- `scripts/interop/socketcan/verify_vcan.py` — Independent `can-utils` and `python-can` verifier script.
- `.github/workflows/interop.yml` — Linux `ubuntu-latest` CI workflow provisioning `vcan0` (`mtu 72` or higher supports CAN FD).

## Suggested Proven Solution or Reference Implementation
1. Verify MTU >= `72` on `vcan0` (`ip link set dev vcan0 mtu 72` / `vcan` default `mtu=72` or `2060`) in the live test fixture.
2. Add live CAN FD round-trip tests sending/receiving 64-byte payloads with `CANFD_BRS` (`0x01`) and `CANFD_ESI` (`0x02`) flags between `SocketCanTransport(can_fd=True)` and:
   - `can-utils` (`cansend vcan0 123##1...`), and
   - `python-can` (`can.Message(..., is_fd=True, bitrate_switch=True)`).
3. Add an optional Linux test (or reproducible verification script/doc) demonstrating a `vxcan0` ↔ `vxcan1` pair across network namespaces (`ip netns`) when `vxcan` kernel module is available, skipping cleanly with an explicit reason if `vxcan` or namespace privileges are unavailable.

## Explicit Scope and Non-Goals
- **In scope:** Live CAN FD 64-byte tests, BRS/ESI flag assertions, multi-node broadcast check, optional `vxcan` verification, and updating `docs/hardware/CAN.md` with observed evidence.
- **Non-goals:** Do **not** add `python-can` as a core dependency in `pyproject.toml` (`LGPL-3.0` conflict with Apache-2.0 core); do **not** break non-Linux test runs; do **not** run `modprobe` inside `SocketCanTransport` itself.

## Required Environment and Dependencies
- Linux host or GitHub Actions `ubuntu-latest` runner with `vcan` kernel module and `can-utils`.
- `python-can` installed only in isolated test/interop scripts (never in core `dependencies`).

## Measurable Acceptance Criteria
1. Live 64-byte CAN FD round-trip passes against both `can-utils` and `python-can` when `vcan0` is present, and skips cleanly on macOS/Windows or hosts without `vcan0`.
2. Any bug found in `SocketCanTransport` CAN FD flag/length packing is fixed with a dedicated regression test.
3. Zero FD leaks after start/stop cycles.
4. `.github/workflows/interop.yml` runs the new CAN FD checks green on `ubuntu-latest`.

## Required Tests
- `uv run pytest tests/test_socketcan_transport.py -v` (both with and without `vcan0`).
- `uv run python scripts/interop/socketcan/verify_vcan.py` on Linux with `vcan0`.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests`.

## Platform Limitations
- Linux only (`AF_CAN` / `vcan` / `vxcan` are Linux kernel networking subsystems). Tests must skip gracefully on macOS and Windows.

## Security and Privilege Restrictions
- VirtRig itself must remain strictly unprivileged at runtime; `sudo modprobe vcan` / `ip link add` belongs exclusively in CI setup steps or user provisioning instructions, never inside `src/virtrig/`.
