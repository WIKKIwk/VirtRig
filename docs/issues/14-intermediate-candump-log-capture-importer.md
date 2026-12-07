# Add zero-dependency `candump -l` CAN log capture importer (`virtrig import-trace`)

**Difficulty:** Intermediate  
**Target Expertise:** Python, Linux SocketCAN, Recording / Replay, Testing  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `recording`

---

## Actual Developer Problem
Engineers capturing authorized CAN bus sessions on Linux use `can-utils` (`candump -l can0`), which writes a standard, simple text log format (`(1700000000.123456) vcan0 123#1122334455667788` for Classical CAN and `123##1...` for CAN FD). Today, developers who want to import authorized `candump -l` captures into VirtRig's redacted JSONL format for bounded `ReplayProtocolAdapter` testing over `SocketCanTransport` have to write custom one-off converters.

## Evidence and Verified Source URLs
- [`linux-can/can-utils`](https://github.com/linux-can/can-utils) — Canonical `candump -l` log format (`(<timestamp>) <interface> <can_id>#<data>` and `##<flags><data>` for CAN FD).
- [`docs/TRAFFIC_RECORDING_AND_REPLAY.md`](../TRAFFIC_RECORDING_AND_REPLAY.md) — VirtRig JSONL `schema_version: "1.0"` format, resource caps, and redaction semantics.
- [`src/virtrig/recording.py`](../../src/virtrig/recording.py) — Existing zero-dependency `import_tshark_json(...)` implementation pattern (and sibling Issue `#6` for `socat -v -x`).

## Why This Task Matters
`tshark -T json` covers TCP captures and Issue `#6` covers `socat -v -x` serial/TCP bridges; adding `candump -l` completes capture-import coverage for Linux SocketCAN (`vcan0`) users without introducing any external dependencies.

## Current VirtRig Behavior
`src/virtrig/recording.py` and `virtrig import-trace` currently only import `tshark -T json` TCP captures.

## Relevant Files and Architecture
- `src/virtrig/recording.py` — Add `import_candump_log(...)` following `import_tshark_json(...)` conventions (`max_input_bytes`, `max_records`, `max_frame_bytes`, `RedactionRule` support).
- `src/virtrig/transport/socketcan.py` — Reference for packing parsed Classical CAN (`16`-byte `struct can_frame`) and CAN FD (`72`-byte `struct canfd_frame`) frames into VirtRig's wire representation.
- `src/virtrig/cli.py` — Expose `--format candump` (alongside existing `tshark`) in `virtrig import-trace` while preserving full backward compatibility.
- `tests/test_recording_and_replay.py` — Add unit and replay integration tests.
- `docs/TRAFFIC_RECORDING_AND_REPLAY.md` — Document `candump -l` import syntax and limitations.

## Suggested Proven Solution or Reference Implementation
Implement a strict pure-Python stdlib parser for standard `candump -l` lines:
- Parse `(epoch.usec) <iface> <hex_id>#<hex_payload>` (11-bit standard and 29-bit extended IDs) and `<hex_id>##<flags><hex_payload>` (CAN FD).
- Allow specifying request/response arbitration ID sets (or direction filter options) so imported frames map cleanly into `frame_received` / `frame_sent` JSONL records compatible with `load_replay_pairs` and `ReplayProtocolAdapter`.
- Reject malformed lines with line-numbered `ValueError` diagnostics and enforce `max_input_bytes`, `max_records`, and `max_frame_bytes` caps.

## Explicit Scope and Non-Goals
- **In scope:** Pure-Python stdlib `candump -l` importer, CLI `--format candump`, redaction support, resource cap enforcement, and automated tests.
- **Non-goals:** Do **not** depend on `python-can` (`LGPL-3.0`); do **not** implement Vector BLF/ASC proprietary binary log parsers in core; do **not** claim timing-accurate bus arbitration replay.

## Required Environment and Dependencies
- Python 3.11+ with `uv sync --dev`. Zero external dependencies.
- Parsing tests run cross-platform; optional live `vcan0` replay test skips cleanly on non-Linux hosts.

## Measurable Acceptance Criteria
1. `import_candump_log(...)` parses valid Classical CAN (standard + extended IDs) and CAN FD `candump -l` logs into valid `schema_version: "1.0"` JSONL.
2. Enforces `max_input_bytes`, `max_records`, `max_frame_bytes`, and `RedactionRule` masking.
3. Existing `virtrig import-trace` default (`tshark`) behavior remains 100% backward compatible.
4. Clear error diagnostics on malformed lines or oversized files.

## Required Tests
- Cross-platform unit tests for standard IDs, 29-bit extended IDs, CAN FD lines, redaction, size caps, and malformed input errors.
- Replay test verifying imported pairs load via `load_replay_pairs(...)` (plus optional live `vcan0` replay check on Linux).
- `uv run pytest -v`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests`.

## Platform Limitations
- Importer itself is 100% pure Python and runs on Linux, macOS, and Windows; live `SocketCanTransport` replay requires Linux `vcan0`.

## Security and Privilege Restrictions
- Document clearly that only authorized captures may be imported and redacted before committing/sharing.
- Strict input byte/record limits prevent memory exhaustion on untrusted log files.
- Zero elevated privileges required.
