# Add optional external `BinaryKits.Zpl` (.NET) reference renderer backend & cross-renderer diff suite

**Difficulty:** Intermediate  
**Target Expertise:** Python, C# / .NET, ZPL II, Subprocess Isolation, Visual Regression Testing  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `testing`, `printing`

---

## Actual Developer Problem
VirtRig's built-in `PillowZplBackend` provides fast, offline, pure-Python ZPL II rendering, while [`BinaryKits.Zpl`](https://github.com/BinaryKits/BinaryKits.Zpl) (`MIT`, C#/.NET + SkiaSharp) is a widely adopted independent open-source ZPL viewer. Allowing teams with `.NET` installed to run `BinaryKits.Zpl` as an optional external `RenderBackend` enables cross-renderer visual comparison without relying on online APIs such as Labelary.

## Relevant Files and Architecture
- `src/virtrig/printing/backends.py` — `RenderBackend` protocol.
- `src/virtrig/printing/testing.py` — `compare_png_images` and `PrintAssertions`.
- `docs/research/PRINT_RENDERER_COMPARISON.md` — License & architecture evaluation of `BinaryKits.Zpl`.

## Acceptance Criteria
1. Implement an isolated subprocess adapter (`BinaryKitsZplBackend`) invoking a pinned `BinaryKits.Zpl.Viewer` CLI helper with strict timeouts, `shell=False`, bounded stdout/stderr, and temp-file cleanup.
2. Gracefully detect missing `dotnet` SDK without affecting default `virtrig[printing]` users.
3. Add a cross-renderer verification script under `scripts/app_compat/` comparing `PillowZplBackend` vs `BinaryKitsZplBackend` outputs (dimensions + independent `zxing-cpp` barcode decoding parity).
4. Zero modifications to VirtRig core dependencies.
