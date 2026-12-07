# [Good First Issue] Expand MT-SICS Formatting Edge Tests (Precision 0/4, Negative Net, Units)

- **Difficulty:** Beginner
- **Suggested Labels:** `good first issue`, `testing`, `mt-sics`

## Problem Statement
MT-SICS clients rely on strict 10-character right-aligned weight fields (`S S <10-char-value> <unit>\r\n`). Edge configurations such as integer precision (`precision: 0`), high precision (`precision: 4`), negative net weights after taring, and `mg`/`kg` units should be explicitly locked down with regression tests.

## Verified Source References
- METTLER TOLEDO MT-SICS Reference Manual (Level 0 & Level 1 weight response syntax).
- `docs/protocols/MT_SICS.md`.

## Relevant Source Files
- `src/virtrig/protocols/mt_sics.py`
- `tests/test_mt_sics.py`

## Implementation Constraints
- Keep strictly within documented MT-SICS Level 0 & Level 1 commands; do not add undocumented Level 2/3 vendor extensions.
- Zero new dependencies.

## Acceptance Criteria
- Automated tests verify exact wire bytes for `precision: 0`, `precision: 4`, negative net weights, overload (`S +`), underload (`S -`), and `mg`/`kg` units.
- Every weight field preserves the exact 10-character right-aligned width before `<unit>\r\n`.

## Required Tests
- `uv run pytest -v tests/test_mt_sics.py`
- `uv run ruff check . && uv run mypy src tests examples scripts`
