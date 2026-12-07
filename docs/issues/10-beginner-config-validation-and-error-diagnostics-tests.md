# Expand strict configuration validation and CLI diagnostic tests for new transports and fault rules

**Difficulty:** Beginner  
**Target Expertise:** Python, QA / Testing, Pydantic  
**Recommended GitHub Labels:** `good first issue`, `help wanted`, `testing`, `cli`

---

## Actual Developer Problem
In VirtRig `v0.5.0`, strict schema validation (`ConfigDict(extra="forbid")`) was enabled to catch YAML configuration typos early instead of silently ignoring them. Milestone 10 subsequently introduced two new transports (`SerialPortTransport` / `transport.type: serial` and `SocketCanTransport` / `transport.type: socketcan`) and new CLI flags (`virtrig hardware list --level L1|L2|L3`). Misconfigured YAML profiles—such as misspelled fault fields (e.g., `malformed_hex` instead of `malformed_payload_hex`, which actually broke a pre-existing interop script during Milestone 10), missing `serial` path options, or invalid `socketcan` filter structures—need systematic regression tests so users always get clear, actionable error messages instead of raw tracebacks.

## Evidence and Verified Source URLs
- Commit `4ba77dd` in `WIKKIwk/VirtRig` — Caught a real typo (`malformed_hex` vs `malformed_payload_hex`) in interop scripts after strict validation was introduced.
- [`docs/audits/STABLE_RELEASE_READINESS.md`](../audits/STABLE_RELEASE_READINESS.md) — `REL-1` / `REL-3` / `REL-4` diagnostic findings.
- [`CHANGELOG.md`](../../CHANGELOG.md) — `v0.5.0` strict configuration validation backward-compatibility note.

## Why This Task Matters
Clear, fast-failing configuration validation is the first experience new developers have when writing their first VirtRig YAML profile. Comprehensive boundary tests protect users from regressions across releases.

## Current VirtRig Behavior
Basic config validation is tested in `tests/test_cli_and_cleanup.py`, `tests/test_serial_port_transport.py`, and `tests/test_socketcan_transport.py`, but negative-path coverage for `virtrig validate` on invalid `serial`/`socketcan` options, misspelled `FaultRuleConfig` keys, invalid `ScenarioConfig` triggers, and invalid `--level` / `--category` CLI flags is incomplete.

## Relevant Files and Architecture
- `src/virtrig/config.py` — Pydantic v2 models (`EngineConfig`, `DeviceConfig`, `TransportConfig`, `FaultRuleConfig`, `ScenarioConfig`).
- `src/virtrig/cli.py` — `virtrig validate`, `virtrig run`, and `virtrig hardware` exit codes and error formatting.
- `tests/test_cli_and_cleanup.py` — Existing CLI subprocess and validation tests.
- `tests/test_hardware_catalog.py` — Existing `virtrig hardware` tests.

## Suggested Proven Solution or Reference Implementation
Add parametrized `pytest` test cases covering realistic user mistakes:
- Misspelled keys in `FaultRuleConfig`, `DeviceConfig`, `TransportConfig`, and `ScenarioConfig` failing with Pydantic `ValidationError` and clean exit code `1` from `virtrig validate` (no unhandled Python traceback on CLI stderr).
- Invalid `malformed_payload_hex` (odd-length or non-hex string) and out-of-range probability/delay values.
- Invalid `transport.type: serial` / `socketcan` option types (e.g., non-integer `baudrate`, invalid CAN filter IDs, missing required `port`/`channel` keys).
- CLI `virtrig hardware list --level INVALID` and `virtrig hardware show nonexistent-id` returning clean non-zero exit codes with readable diagnostics.

## Explicit Scope and Non-Goals
- **In scope:** Automated tests (and minimal error-handling polish in `src/virtrig/cli.py` or `src/virtrig/config.py` *only* if a test uncovers a real raw traceback or missing validation check).
- **Non-goals:** Do **not** relax `extra="forbid"`, do **not** break open extension maps (`protocol_options`, `initial_state`, `TransportConfig.options`, `state_updates`), and do **not** change existing public API signatures.

## Required Environment and Dependencies
- Python 3.11+ with `uv sync --dev`.
- Works fully cross-platform without physical hardware or elevated privileges.

## Measurable Acceptance Criteria
1. At least 12 distinct negative/boundary validation cases added and passing across Linux, macOS, and Windows.
2. Every tested invalid CLI invocation exits with a non-zero status code and prints a human-readable diagnostic without an uncaught Python traceback.
3. Zero regressions in existing `tests/`.

## Required Tests
- `uv run pytest -v`
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests`

## Platform Limitations
- None — all validation and CLI tests must run cleanly on Linux, macOS, and Windows.

## Security and Privilege Restrictions
- No network exposure beyond loopback, no root/admin privileges, no external binaries.
