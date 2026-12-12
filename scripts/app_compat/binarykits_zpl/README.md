# BinaryKits.Zpl Cross-Renderer Suite (`scripts/app_compat/binarykits_zpl/`)

Optional, strictly offline cross-check of VirtRig's built-in `PillowZplBackend`
against the independent open-source `BinaryKits.Zpl` viewer (MIT, C#/.NET +
SkiaSharp), via the subprocess-isolated `BinaryKitsZplBackend`
(`src/virtrig/printing/binarykits_backend.py`). No `.NET` is required by core
`virtrig` or by `virtrig[printing]`; this backend is only used when a caller
selects it explicitly. Labels are never sent to external APIs such as
Labelary.

## Layout

| Path | Purpose |
| :--- | :--- |
| `VirtrigBinaryKitsHelper/VirtrigBinaryKitsHelper.csproj` | Pinned helper project: `BinaryKits.Zpl.Viewer` **1.3.1**, `net8.0` |
| `VirtrigBinaryKitsHelper/Program.cs` | CLI helper: `--input/--output-dir/--width-mm/--height-mm/--dpmm [--pdf]` -> PNGs + `manifest.json`. No HTTP client code. |
| `cross_renderer_compare.py` | 3-label (50x70 ERP, 40x30 inventory, 100x150 shipping) comparison at 8 and 12 dpmm: exact dimensions, zxing-cpp payload parity, MAE + bbox-center deltas |

## Provisioning (one-time, may use the network for NuGet restore)

Requires the .NET 8 SDK on `PATH` (`dotnet --version`):

```bash
python3 scripts/app_compat/binarykits_zpl/cross_renderer_compare.py --build-helper
# equivalently:
dotnet build -c Release scripts/app_compat/binarykits_zpl/VirtrigBinaryKitsHelper
```

Rendering itself is offline: the backend invokes the pre-built helper with
`subprocess.run(..., shell=False)`, `timeout=limits.max_render_seconds`,
proxy variables stripped, `dotnet run --no-restore` when invoked from the
project, and bounded output inside a temporary directory that is removed
afterwards. Subprocess separation bounds crashes/timeouts; it is not an OS
kernel sandbox, and results are not claimed to be physically identical to
Zebra hardware output.

## Running the comparison

```bash
python3 scripts/app_compat/binarykits_zpl/cross_renderer_compare.py \
    --report-json /tmp/cross_report.json --out-dir /tmp/cross_pngs
```

Exit codes: `0` all pass, `1` a comparison failed, `2` BinaryKits backend
unavailable (actionable message printed; the Pillow side is unaffected).
Expected non-zero MAE / bounding-box deltas come from FreeType (Pillow) vs
SkiaSharp (BinaryKits) font metrics and are reported, not asserted tight.

## Pointing the backend at a non-default helper

- `VIRTRIG_BINARYKITS_HELPER`: path to a built `VirtrigBinaryKitsHelper.dll`,
  the `.csproj`, its directory, or a standalone published executable.
- `VIRTRIG_BINARYKITS_DOTNET`: explicit `dotnet` executable path.
- Or construct `BinaryKitsZplBackend(helper_path=..., dotnet_executable=...)`.

## Opt-in live test

```bash
VIRTRIG_BINARYKITS_LIVE=1 uv run pytest tests/test_binarykits_backend.py -v -k live
```

Without .NET, CI still exercises the mocked subprocess boundary and the
Pillow-side decoding of every synthetic fixture in
`tests/test_binarykits_backend.py`.
