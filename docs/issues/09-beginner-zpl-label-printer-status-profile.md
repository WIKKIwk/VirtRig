# Add declarative YAML profile and tests for a ZPL TCP port-9100 host-status label printer

**Difficulty:** Beginner  
**Target Expertise:** YAML, Python, QA / Testing, Industrial & Logistics Systems  
**Recommended GitHub Labels:** `good first issue`, `help wanted`, `enhancement`, `device-profile`

---

## Actual Developer Problem
Logistics, shipping, and factory MES applications talk to Zebra-compatible thermal label printers over raw TCP port `9100` using ZPL (`^XA...^XZ` label jobs and host-status queries like `~HS` / `~HI`). In CI pipelines without physical printers, developers struggle to test printer health polling (`paper out`, `head up`, `pause` flags), TCP disconnect handling during label spooling, and connection-refused retries.

## Evidence and Verified Source URLs
- [`python-escpos/python-escpos#507`](https://github.com/python-escpos/python-escpos/issues/507) & [`python-escpos/python-escpos#637`](https://github.com/python-escpos/python-escpos/issues/637) — Real-world network thermal printer reliability and emulator connection testing issues.
- [`examples/factory_station/`](../../examples/factory_station/) — Existing minimal generic printer stub inside VirtRig's multi-device example.
- [`docs/hardware/INDUSTRIAL.md`](../hardware/INDUSTRIAL.md) — Documents PWG `ippsample` for full IPP rendering vs. raw TCP device status simulation.
- Public Zebra ZPL II Programming Guide (`~HI` Host Identification and `~HS` Host Status Return command formats).

## Why This Task Matters
Teams that do not need pixel-level label image rendering (which belongs in dedicated renderers like Labelary or `escpresso`) still need a deterministic, headless CI responder that verifies TCP framing, ZPL host-status parsing, paper-out/head-up error handling, and socket outages without physical printers.

## Current VirtRig Behavior
VirtRig provides `generic_tcp` with regex matching, state updates, and deterministic transport faults (`disconnect`, `partial_response`, `connection_refused`), but does not include a standalone ZPL status responder profile under `examples/profiles/`.

## Relevant Files and Architecture
- `examples/profiles/` — Add `zpl_label_printer.yaml`.
- `src/virtrig/protocols/generic_tcp.py` — Rule matching (`match`, `regex`), state templates, and counters.
- `docs/CONTRIBUTING_PROFILES.md` — Profile guidelines and verification expectations.
- `tests/` — Add real TCP loopback tests exercising `~HI`, `~HS`, label submission, and fault/state-change scenarios.

## Suggested Proven Solution or Reference Implementation
Create a clean-room declarative YAML profile using `protocol: generic_tcp`:
- Respond to `~HI` (Host Identification) with a synthetic model/firmware string.
- Respond to `~HS` (Host Status Return) with the documented three-line comma-separated status fields driven by `initial_state` (e.g., paper-out, pause, head-up flags) so tests can mutate device state via `SimulationHarness.set_state(...)` or `FaultRuleConfig(kind="state_change")` to trigger paper-out recovery.
- Accept minimal `^XA...^XZ` frames and increment a `labels_printed` counter in `DeviceStateStore` so tests can assert label counts.

## Explicit Scope and Non-Goals
- **In scope:** Declarative YAML profile for ZPL status queries (`~HI`, `~HS`) and basic `^XA...^XZ` job counting, inline specification notes, and real TCP tests including state-triggered paper-out simulation.
- **Non-goals:** Do **not** build a ZPL raster/PNG/PDF renderer or ESC/POS bitmap engine; do **not** copy copyrighted Zebra manual text verbatim; do **not** add external dependencies.

## Required Environment and Dependencies
- Python 3.11+ with `uv sync --dev`.
- Zero new dependencies.

## Measurable Acceptance Criteria
1. `uv run virtrig validate examples/profiles/zpl_label_printer.yaml` passes cleanly.
2. Independent TCP client test confirms `~HI` response, `~HS` response reflecting `initial_state`, `^XA...^XZ` job counter increment, and runtime state change (e.g., toggling paper-out flag) reflected on subsequent `~HS` queries.
3. Profile comments explicitly state that visual label rendering is out of scope and link to external renderers/IPP tools.

## Required Tests
- Real loopback TCP `pytest` test using `virtrig_sync` or `virtrig_harness`.
- Full lint/typecheck/test suite (`pytest`, `ruff check`, `ruff format --check`, `mypy`).

## Platform Limitations
- Fully cross-platform (Linux, macOS, Windows) over local TCP (`127.0.0.1`).

## Security and Privilege Restrictions
- Bind strictly to `127.0.0.1` by default (use an unprivileged port such as `19100` or ephemeral `0` in tests).
- Zero elevated privileges required.
