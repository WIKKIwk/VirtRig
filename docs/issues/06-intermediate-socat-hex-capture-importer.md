# [Intermediate] Add Zero-Dependency `socat -v -x` Hex Log Importer for Authorized Captures

- **Difficulty:** Intermediate
- **Suggested Labels:** `enhancement`, `recording`, `help wanted`

## Problem Statement
VirtRig now imports authorized `tshark -T json` captures via `import_tshark_json` / `virtrig import-trace`. Many embedded and Linux developers capture authorized lab sessions with `socat -v -x` when Wireshark/`tshark` is unavailable; supporting `socat -v -x` directional hex logs (`>` / `<` blocks) extends the same zero-dependency import workflow.

## Verified Source References
- `docs/research/VERIFIED_SOLUTIONS.md` Section 3.
- `docs/TRAFFIC_RECORDING_AND_REPLAY.md`.
- `src/virtrig/recording.py` (`import_tshark_json`).

## Relevant Source Files
- `src/virtrig/recording.py`
- `src/virtrig/cli.py` (`--format tshark-json|socat-hex`)
- `tests/test_recording_and_replay.py`

## Implementation Constraints
- Pure Python standard library only (zero new runtime dependencies).
- Enforce `max_input_bytes`, `max_records`, and `max_frame_bytes` resource caps.
- Apply `RedactionRule` rules BEFORE writing output JSONL.
- Document authorization requirements and replay limitations clearly.

## Acceptance Criteria
- `import_socat_log(...)` parses standard `socat -v -x` directional hex blocks (`>` -> `frame.received`, `<` -> `frame.sent`) into `schema_version: "1.0"` JSONL.
- Imported traces replay cleanly via `ReplayProtocolAdapter`.

## Required Tests
- Unit tests covering valid multi-frame `socat -v -x` logs, malformed blocks, redaction, `max_input_bytes` rejection, and real TCP replay.
- `uv run ruff check . && uv run mypy src tests examples scripts`
