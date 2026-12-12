# Draft Issue 22: Add Optional External `BinaryKits.Zpl` (.NET) Reference Renderer Backend & Cross-Renderer Diff Suite

> **Status:** Local draft — publication-ready, awaiting maintainer approval before opening remotely on GitHub. Reserved strictly for external contributors.

**Difficulty:** Intermediate  
**Target Expertise:** Python, C# / .NET, ZPL II, Subprocess Isolation, Visual Regression Testing  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `testing`, `printing`

---

## Problem Statement

VirtRig's built-in `PillowZplBackend` provides fast, pure-Python, offline ZPL II rendering with verified dot-level geometry (`docs/audits/PRINT_RENDERING_FIDELITY_REPORT.md`), while [`BinaryKits.Zpl`](https://github.com/BinaryKits/BinaryKits.Zpl) (`MIT`, C#/.NET + SkiaSharp) is a widely adopted independent open-source ZPL II viewer/renderer.

Teams with `.NET` available in CI want an optional, strictly offline external `RenderBackend` wrapping `BinaryKits.Zpl` so they can cross-check label dimensions, barcode placement, and font wrapping between two independent ZPL implementations without sending proprietary ERP/WMS labels to third-party web APIs such as Labelary.

## Verified Upstream References

- **BinaryKits.Zpl Repository (`MIT`):** <https://github.com/BinaryKits/BinaryKits.Zpl> (`BinaryKits.Zpl.Viewer` NuGet package)
- **VirtRig Renderer Evaluation:** `docs/research/PRINT_RENDERER_COMPARISON.md`
- **VirtRig Print Rendering Fidelity Report:** `docs/audits/PRINT_RENDERING_FIDELITY_REPORT.md`
- **VirtRig Backend & Testing Interfaces:**
  - `src/virtrig/printing/backends.py` (`RenderBackend` protocol)
  - `src/virtrig/printing/testing.py` (`compare_png_images`, `PrintAssertions`)
  - `src/virtrig/printing/document_renderer.py` (reference subprocess timeout/isolation pattern)

## Implementation Boundaries & Non-Goals

- **In scope:** Optional subprocess-isolated `BinaryKitsZplBackend` implementing `RenderBackend`, a small pinned `.NET` CLI helper wrapper, graceful detection when `dotnet` is unavailable, and a reproducible cross-renderer comparison harness under `scripts/app_compat/` comparing `PillowZplBackend` vs. `BinaryKitsZplBackend`.
- **Non-goals:** Do **not** require `.NET` or `BinaryKits.Zpl` in core `virtrig` or default `virtrig[printing]` installs; do **not** call external HTTP APIs (e.g., Labelary); do **not** weaken VirtRig's `SecurityLimits` or claim physical Zebra hardware equivalence.
- **Community preservation:** Do not overwrite `PillowZplBackend` defaults or overlap with Issue #11 (`examples/profiles/zpl_label_printer.yaml`).

## Reproduction & Verification Workflow

1. Render identical synthetic ZPL II test labels (`50×70 mm` ERP product label, `40×30 mm` inventory label, `100×150 mm` shipping label) at `8 dpmm` and `12 dpmm` through both `PillowZplBackend` and `BinaryKitsZplBackend`.
2. Independently verify on both outputs:
   - Exact raster pixel dimensions (`width_px × height_px`).
   - Independent `zxing-cpp` barcode decoding parity (Code 128, Code 39, EAN-13, QR Code, Data Matrix).
   - Quantified bounding-box / visual MAE comparison report (honestly documenting expected FreeType vs. SkiaSharp font-metric deltas).

## Measurable Acceptance Criteria

1. `BinaryKitsZplBackend` executes a pinned `BinaryKits.Zpl.Viewer` CLI helper via `subprocess.run(..., shell=False)` with explicit `timeout=limits.max_render_seconds`, bounded stdout/stderr, safe temporary directory cleanup, and no network access during rendering.
2. Missing `dotnet` SDK produces an actionable error/skip without impacting standard `virtrig` or `virtrig[printing]` users.
3. Cross-renderer verification script compares at least 3 synthetic industrial labels across both backends and verifies identical dimensions and 100% barcode payload parity via `zxing-cpp`.
4. Unit tests mock the subprocess boundary for cross-platform CI without requiring `.NET`, plus an opt-in live `.NET` integration test.
5. Zero modifications to VirtRig core runtime dependencies (`pyproject.toml` `[project].dependencies`).

## Testing Instructions

```bash
uv sync --dev --extra printing
uv run pytest tests/test_virtual_printing.py tests/test_printing_fidelity_and_inspector.py -v
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
```

## Security & Privilege Restrictions

- Always invoke `dotnet` with `shell=False` and explicit argument arrays (zero shell injection).
- Enforce `SecurityLimits` (`max_job_bytes`, `max_pixels`, `max_render_seconds`) before and after subprocess execution.
- Note honestly that subprocess separation bounds crashes/timeouts rather than acting as an OS kernel sandbox.
- Zero elevated privileges required.
