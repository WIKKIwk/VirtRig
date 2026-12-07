# Expand read-only `virtrig hardware doctor` diagnostics for optional external providers

**Difficulty:** Intermediate  
**Target Expertise:** Python, Linux / macOS / Windows Systems, CLI Diagnostics  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `cli`

---

## Actual Developer Problem
`virtrig hardware doctor` currently diagnoses core OS facilities (TCP loopback, POSIX PTYs, `pyserial`, `socat`, Linux `vcan`/`vxcan`, Linux `dummy_hcd` / `configfs`, macOS IOKit, Windows COM registry/SetupAPI). However, several cataloged optional external tools in `src/virtrig/hardware/catalog.json`—such as `can-utils` (`cansend`/`candump`), `ser2net`, `ippsample` (`ippserver`), Linux `/dev/uhid`, Linux `/dev/vhci`, and optional Python libraries (`python-can`, `bumble`)—are not yet checked in `diagnose_host_hardware()`, leaving users to verify each prerequisite manually.

## Evidence and Verified Source URLs
- [`src/virtrig/hardware/doctor.py`](../../src/virtrig/hardware/doctor.py) — Current 6-state read-only host diagnostic engine (`verified_in_environment`, `available`, `installed`, `missing_prerequisite`, `documented`, `unsupported`).
- [`src/virtrig/hardware/catalog.json`](../../src/virtrig/hardware/catalog.json) — 35 audited providers referencing `detection_procedure` strings that should stay consistent with `doctor.py`.
- [`docs/hardware/SECURITY_AND_PRIVILEGES.md`](../hardware/SECURITY_AND_PRIVILEGES.md) — Strict read-only, least-privilege detection contract.

## Why This Task Matters
A single `virtrig hardware doctor` (or `--json`) call gives engineers and CI debuggers an immediate, trustworthy inventory of which virtual hardware capabilities work on their host right now—and exact non-destructive instructions for anything missing.

## Current VirtRig Behavior
`diagnose_host_hardware()` checks built-in transports and primary serial/CAN/USB kernel paths, returning structured `CapabilityCheck` entries with deterministic status values and JSON serialization. Several cataloged optional tools (`can-utils`, `ser2net`, `ippserver`, `/dev/uhid`, `/dev/vhci`, optional Python packages via `importlib.util.find_spec`) are not yet probed.

## Relevant Files and Architecture
- `src/virtrig/hardware/doctor.py` — Add read-only probes (`shutil.which`, `os.path.exists` / `os.access`, `importlib.util.find_spec`) mapped to the existing 6 status states.
- `src/virtrig/cli.py` — Verify human-readable and `--json` rendering remain concise and structured.
- `tests/test_hardware_catalog.py` — Add mocked/monkeypatched unit tests verifying every new probe across Linux, macOS, and Windows branches.

## Suggested Proven Solution or Reference Implementation
Add purely read-only, zero-side-effect checks (never executing arbitrary external binaries with destructive flags, never calling `sudo`, never modifying files or loading modules):
- `shutil.which("cansend")` / `shutil.which("candump")` (`can-utils` on Linux).
- `shutil.which("ser2net")` (RFC 2217 bridge on POSIX).
- `shutil.which("ippserver")` (`pwg-ippsample` virtual IPP printer).
- Read-only device-node presence/access checks on Linux for `/dev/uhid` and `/dev/vhci` (reporting `installed` vs `missing_prerequisite` with permission hint if present but unreadable by current UID).
- `importlib.util.find_spec("can")` and `importlib.util.find_spec("bumble")` (without actually importing heavyweight packages).

## Explicit Scope and Non-Goals
- **In scope:** Read-only probe additions in `doctor.py`, accurate 6-state classification, human/JSON CLI output, and cross-platform unit tests.
- **Non-goals:** Do **not** install tools automatically, do **not** run `sudo`/`modprobe`, do **not** spawn long-running background daemons, and do **not** add new core dependencies.

## Required Environment and Dependencies
- Python 3.11+ with `uv sync --dev`. Zero new dependencies.

## Measurable Acceptance Criteria
1. All new checks run in `< 50 ms` total with zero side effects and zero subprocess privilege escalation.
2. `virtrig hardware doctor --json` schema remains backward compatible (existing top-level keys preserved).
3. Unit tests cover both present and absent states across simulated Linux, macOS, and Windows environments.
4. `mypy --strict`, `ruff`, and `pytest` pass on all 3 OSes in CI.

## Required Tests
- `uv run pytest tests/test_hardware_catalog.py tests/test_cli_and_cleanup.py -v`
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests`

## Platform Limitations
- Linux-only device nodes (`/dev/uhid`, `/dev/vhci`, `can-utils`) must report `unsupported` or be skipped cleanly on macOS and Windows without raising `OSError`.

## Security and Privilege Restrictions
- Strictly read-only inspection (`os.path.exists`, `os.access`, `shutil.which`, `importlib.util.find_spec`).
- Must never execute `modprobe`, `sudo`, driver installers, or network calls.
