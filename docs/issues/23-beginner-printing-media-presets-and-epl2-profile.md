# Expand Virtual Printing Lab media presets, EPL2/CPCL starter parsers, and compatibility tests

**Difficulty:** Beginner  
**Target Expertise:** Python, Thermal Printing (EPL2 / CPCL / ZPL / ESC/POS), QA / Testing  
**Recommended GitHub Labels:** `good first issue`, `help wanted`, `enhancement`, `printing`

---

## Actual Developer Problem
Logistics and retail deployments use additional standard label sizes (e.g., `4x6 inch` / `101.6 × 152.4 mm`, `2x1 inch` / `50.8 × 25.4 mm`, `58 × 40 mm` price labels, `70 × 100 mm` pallet stickers) and legacy EPL2/CPCL commands. Expanding `MediaConfig.preset(...)` and adding targeted command-coverage regression tests makes VirtRig's Virtual Printing Lab immediately useful for more teams.

## Relevant Files and Architecture
- `src/virtrig/printing/media.py` — `MediaConfig.preset(...)`.
- `src/virtrig/printing/zpl_parser.py` & `src/virtrig/printing/escpos_parser.py` — Additional command support (e.g., ZPL `^GD` diagonal lines, `^GE` ellipses, `^CF` font widths; ESC/POS `ESC *` bit-image mode).
- `tests/test_virtual_printing.py`.

## Acceptance Criteria
1. Add verified imperial/metric shipping & retail label presets to `MediaConfig.preset(...)` with exact 203/300/600 DPI dot assertions.
2. Add at least two additional documented ZPL II or ESC/POS drawing/formatting commands with unit tests, clipping tests, and diagnostic tests.
3. Pass `uv run ruff check .`, `uv run mypy src tests`, and `uv run pytest tests/test_virtual_printing.py -v`.
4. Do **not** overlap with community-reserved [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) (`examples/profiles/zpl_label_printer.yaml`).
