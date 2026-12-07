# Add verified external hardware provider entries and compatibility recipes to the Hardware Catalog

**Difficulty:** Beginner  
**Target Expertise:** Technical Documentation, Hardware Research, JSON, Python  
**Recommended GitHub Labels:** `good first issue`, `help wanted`, `documentation`

---

## Actual Developer Problem
VirtRig's Virtual Hardware Knowledge Base (`docs/hardware/` and `src/virtrig/hardware/catalog.json`, schema `2.0`) currently catalogs 35 audited virtualization tools across 8 categories. However, several actively maintained, permissive-licensed virtual hardware tools discovered during real developer problem research—such as Rust ESC/POS printer emulator `jflaflamme/escpresso` (MIT), pure-Python LLRP RFID library `esitarski/pyllrp` (MIT), `cantools` (MIT) DBC tooling for SocketCAN, and `canopen-python/canopen` (MIT)—are not yet indexed in `catalog.json` with standardized metadata and compatibility recipes.

## Evidence and Verified Source URLs
- [`jflaflamme/escpresso`](https://github.com/jflaflamme/escpresso) — Active MIT-licensed Rust ESC/POS thermal receipt printer emulator listening on TCP port `9100`.
- [`esitarski/pyllrp`](https://github.com/esitarski/pyllrp) — Active MIT-licensed pure-Python EPCglobal LLRP RFID protocol library with message serialization examples (while older `iomz/golemu` was archived `2026-08-19`).
- [`cantools/cantools`](https://github.com/cantools/cantools) — Active MIT-licensed CAN DBC/SYM/KCD parser and simulator tooling (`2,340+` stars).
- [`canopen-python/canopen`](https://github.com/canopen-python/canopen) — Active MIT-licensed Python CANopen stack (`568+` stars) testable over Linux `vcan0`.
- Existing catalog schema validator: [`src/virtrig/hardware/catalog.py`](../../src/virtrig/hardware/catalog.py) & [`tests/test_hardware_catalog.py`](../../tests/test_hardware_catalog.py).

## Why This Task Matters
VirtRig's core philosophy is **Discover → Research → Verify → Reuse → Integrate → Standardize → Document**. Allowing engineers to contribute rigorously audited catalog entries and compatibility guides without touching core simulation code grows the ecosystem knowledge base cleanly.

## Current VirtRig Behavior
`src/virtrig/hardware/catalog.json` validates strictly against schema `2.0` (requiring all 14 structured fields including `license`, `privileges`, `driver_signing`, `capability_levels`, `redistribution_restrictions`, `install_instructions`, `detection_procedure`, and `independent_test_evidence`) and exposes entries via `virtrig hardware list|show`.

## Relevant Files and Architecture
- `src/virtrig/hardware/catalog.json` — Machine-readable provider catalog (schema `2.0`).
- `src/virtrig/hardware/catalog.py` — Pydantic schema definitions (do not weaken validation).
- `docs/hardware/SOLUTION_REGISTRY.md` & category guides (`docs/hardware/INDUSTRIAL.md`, `docs/hardware/CAN.md`).
- `tests/test_hardware_catalog.py` — Automated schema, enum, and count/integrity assertions.

## Suggested Proven Solution or Reference Implementation
Pick **2 to 4** verified, actively maintained open-source tools (from the list above or another documented hardware virtualization tool), verify their current repository URL, license, latest version, platform support, and privilege model directly from upstream sources, and:
1. Add complete schema `2.0` entries to `src/virtrig/hardware/catalog.json` with honest `verification_status` (`PARTIALLY VERIFIED` if source-audited only, or `VERIFIED` only if you independently executed and recorded real test output).
2. Update `docs/hardware/SOLUTION_REGISTRY.md` and the corresponding category doc (`CAN.md` or `INDUSTRIAL.md`) with a brief composition recipe showing how the tool complements VirtRig.
3. Update `tests/test_hardware_catalog.py` if any provider-count or ID assertion needs adjusting.

## Explicit Scope and Non-Goals
- **In scope:** Verified schema `2.0` catalog entries, truthful status labels, upstream source URLs, and concise docs updates.
- **Non-goals:** Do **not** mark any unexecuted tool as `VERIFIED`; do **not** add abandoned/archived projects as recommended solutions without clearly marking `NOT APPLICABLE` / archived; do **not** add runtime dependencies to `pyproject.toml`.

## Required Environment and Dependencies
- Python 3.11+ with `uv sync --dev`.
- Optional: local install of a tool if you choose to run live independent verification.

## Measurable Acceptance Criteria
1. `uv run virtrig hardware list --json` and `uv run pytest tests/test_hardware_catalog.py -v` pass with zero schema warnings or errors.
2. Every new entry includes all required schema `2.0` fields with accurate SPDX licenses, upstream URLs, and honest `verification_status`.
3. `docs/hardware/SOLUTION_REGISTRY.md` matches `catalog.json` counts and IDs.

## Required Tests
- `uv run pytest tests/test_hardware_catalog.py tests/test_cli_and_cleanup.py -v`
- `uv run ruff check .` and `uv run ruff format --check .`

## Platform Limitations
- Catalog inspection works identically on Linux, macOS, and Windows.

## Security and Privilege Restrictions
- Never recommend disabling OS security features (Secure Boot, HVCI, SIP) or downloading unsigned binaries.
- Clearly note redistribution/license restrictions for GPL/LGPL tools.
