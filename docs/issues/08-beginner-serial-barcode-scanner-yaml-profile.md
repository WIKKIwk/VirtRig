# Add declarative YAML profile and tests for an RS-232 / TCP industrial barcode scanner

**Difficulty:** Beginner  
**Target Expertise:** YAML, Python, QA / Testing, Industrial Automation  
**Recommended GitHub Labels:** `good first issue`, `help wanted`, `enhancement`, `device-profile`

---

## Actual Developer Problem
Warehouse, manufacturing, and point-of-sale applications commonly integrate RS-232 or Ethernet fixed-mount barcode scanners (for example Honeywell, Zebra, or Cognex readers configured in serial/TCP mode) that accept trigger/status commands and return framed scan payloads (such as `CR/LF`-delimited or `STX`/`ETX`-framed barcodes, plus no-read/error tokens like `NOREAD`). Developers testing scanner parsers and retry logic in CI usually lack physical scanner hardware and end up writing ad-hoc socket mocks that miss framing, partial reads, or duplicate-scan handling.

## Evidence and Verified Source URLs
- [`serialport/node-serialport#1580`](https://github.com/serialport/node-serialport/issues/1580) — Developer demand for virtual serial loopback/device testing in automated suites.
- [`pyserial/pyserial#457`](https://github.com/pyserial/pyserial/issues/457) — Serial device integration testing without physical hardware.
- Existing VirtRig declarative profile guide: [`docs/CONTRIBUTING_PROFILES.md`](../CONTRIBUTING_PROFILES.md).
- Existing generic TCP/PTY rule engine: [`docs/protocols/GENERIC_TCP.md`](../protocols/GENERIC_TCP.md).

## Why This Task Matters
Adding a realistic, ready-to-run barcode scanner profile lets developers test serial/TCP barcode parsing, no-read recovery, and stateful scan counting in CI with zero core Python changes—expanding VirtRig's ready-to-use industrial device library.

## Current VirtRig Behavior
VirtRig already includes `GenericTcpAdapter` (`protocol: generic_tcp`) with regex state capture, template substitution, `increment_state`, delimiter framing, and both `tcp` (all OSes) and `pty` (Linux/macOS) transports. However, `examples/profiles/` currently only ships `generic_tcp.yaml`, `modbus_tcp.yaml`, and `mt_sics_scale.yaml`—there is no barcode scanner profile.

## Relevant Files and Architecture
- `examples/profiles/` — Add a new YAML profile (e.g., `barcode_scanner.yaml`).
- `src/virtrig/protocols/generic_tcp.py` — Reference for supported rule fields (`match`, `regex`, `response`, `set_state`, `increment_state`, `default_response`).
- `docs/CONTRIBUTING_PROFILES.md` — Conventions and documentation checklist for community profiles.
- `tests/` — Add a concise real-loopback test (e.g., inside `tests/test_pytest_plugin.py` or a dedicated `tests/test_profiles.py`).

## Suggested Proven Solution or Reference Implementation
Model a clean, vendor-neutral RS-232/TCP triggerable barcode scanner using `protocol: generic_tcp` with `framing.mode: delimiter` (`\r\n`) on `127.0.0.1` (`port: 0` or a documented local port) and deterministic `seed`:
- Stateful `initial_state` tracking current barcode payload, scanner readiness, and `scan_count`.
- Rules for common operations: software trigger (returning the configured barcode and incrementing `scan_count`), status/health query, configuration/reset, and unknown-command fallback.
- Document in YAML comments how users can switch `transport.type: pty` on Linux/macOS to attach `pyserial` or `node-serialport`.

## Explicit Scope and Non-Goals
- **In scope:** Declarative YAML profile, inline documentation comments, validation via `virtrig validate`, and real-socket round-trip tests (happy path + unknown command + fault injection such as `partial_response` or `drop_response`).
- **Non-goals:** Do **not** emulate USB HID keyboard-wedge keystrokes (out of scope for TCP/PTY), do **not** embed proprietary vendor manuals or firmware binaries, and do **not** modify VirtRig's core simulation engine.

## Required Environment and Dependencies
- Python 3.11+ with VirtRig dev dependencies (`uv sync --dev`).
- Zero new runtime or dev dependencies.

## Measurable Acceptance Criteria
1. `examples/profiles/barcode_scanner.yaml` passes `uv run virtrig validate examples/profiles/barcode_scanner.yaml`.
2. Profile starts cleanly via `SyncSimulationHarness` and `virtrig run` with `127.0.0.1` default binding and an explicit RNG `seed`.
3. Profile documents supported commands, expected wire responses, and explicit non-goals (HID wedge mode, vendor-specific binary protocols).
4. Automated real-loopback test verifies at least 2 distinct commands, stateful scan counter increment, 1 error/unknown-command response, and 1 injected fault recovery.

## Required Tests
- `uv run pytest -v` (including your new real-loopback TCP test; optional POSIX-only PTY test skipped cleanly on Windows).
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy src tests`.

## Platform Limitations
- TCP mode works identically on Linux, macOS, and Windows.
- Switching the profile to `transport.type: pty` applies to Linux and macOS only (not Windows `COMx`).

## Security and Privilege Restrictions
- Must bind strictly to `127.0.0.1` by default (never `0.0.0.0`).
- Zero elevated privileges required.
- Never include real proprietary barcodes, internal corporate serial numbers, or credentials.
