# Draft Issue 23: Expand Virtual Printing Lab Media Presets & Documented ZPL II / ESC/POS Command Coverage

> **Status:** Local draft — publication-ready, awaiting maintainer approval before opening remotely on GitHub.

**Difficulty:** Beginner  
**Target Expertise:** Python, Thermal Label Printing (ZPL II / ESC/POS), Pillow, QA / Testing  
**Recommended GitHub Labels:** `good first issue`, `help wanted`, `enhancement`, `printing`

---

## Problem Statement

Logistics, warehousing, and retail teams frequently use imperial and regional shipping/retail label sizes that are not yet included in `MediaConfig.preset(...)` (such as `4×6 in` / `101.6 × 152.4 mm`, `2×1 in` / `50.8 × 25.4 mm`, `58 × 40 mm` shelf/price labels, and `70 × 100 mm` pallet stickers), as well as additional standard ZPL II and ESC/POS drawing commands (`^GD` diagonal lines, `^GE` ellipses, ESC/POS `ESC *` column bit-image mode).

Adding these verified presets and commands with independent pixel-level tests makes Virtual Printing Lab immediately more ergonomic for everyday logistics and POS testing.

## Verified Upstream References

- **Zebra ZPL II Programming Guide:** `^GD` (Graphic Diagonal Line), `^GE` (Graphic Ellipse), `^FW` (Field Orientation default).
- **Epson ESC/POS Technical Reference:** `ESC *` (`0x1B 0x2A`) Select Bit-Image Mode.
- **VirtRig Relevant Files:**
  - `src/virtrig/printing/media.py` (`MediaConfig.preset(...)`)
  - `src/virtrig/printing/zpl_parser.py` & `src/virtrig/printing/escpos_parser.py`
  - `src/virtrig/printing/backends.py`
  - `tests/test_virtual_printing.py` & `tests/test_printing_fidelity_and_inspector.py`

## Implementation Boundaries & Non-Goals

- **In scope:** Adding 4+ standard metric/imperial label presets to `MediaConfig.preset(...)` (preserving all existing presets unchanged), implementing at least 2 documented ZPL II or ESC/POS drawing commands (`^GD`, `^GE`, `^FW`, or `ESC *`), and adding pixel-level geometry & clipping tests.
- **Non-goals:** Do **not** add new core or optional dependencies; do **not** implement a full TSPL2 backend (tracked in Draft 21) or external `BinaryKits.Zpl` integration (tracked in Draft 22).
- **Community preservation:** Do **not** overlap with community-reserved [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) (`examples/profiles/zpl_label_printer.yaml`) or [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5).

## Reproduction & Verification Workflow

1. Instantiate the new presets at `dpi=203`, `dpmm=8.0`, `dpi=300`, and `dpmm=12.0` and verify exact integer dot dimensions and PDF `/MediaBox` geometry.
2. Render synthetic labels exercising the newly added commands (including clipping beyond printable bounds and white-erase/reverse behavior where specified) and verify ink bounding boxes independently.

## Measurable Acceptance Criteria

1. Add verified shipping/retail presets (`4x6in` / `101.6×152.4 mm`, `2x1in` / `50.8×25.4 mm`, `58x40`, `70x100`) to `MediaConfig.preset(...)` with exact `203`/`300`/`600` DPI and `8`/`12` dpmm dot assertions.
2. Add at least 2 additional documented ZPL II or ESC/POS drawing/formatting commands (e.g., `^GD`, `^GE`, `^FW`, or `ESC *`) with explicit clipping detection (`CONTENT_CLIPPED`) and pixel-level unit tests.
3. Update the media preset table in `docs/portal/hardware-hub/virtual-printing-lab.md` and pass strict docs verification.
4. Preserve 100% backward compatibility with all existing presets and tests.

## Testing Instructions

```bash
uv sync --dev --extra printing --group docs
uv run pytest tests/test_virtual_printing.py tests/test_printing_fidelity_and_inspector.py -v
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run zensical build --clean --strict
uv run python scripts/verify_docs_site.py
```

## Security & Privilege Restrictions

- Enforce `SecurityLimits.max_pixels` and `max_elements_per_page` on every new drawing command.
- Zero elevated privileges or external network access required.
