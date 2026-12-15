# BinaryKits.Zpl Cross-Renderer Suite (`scripts/app_compat/binarykits_zpl/`)

Optional, strictly offline cross-check of VirtRig's built-in `PillowZplBackend`
against the independent open-source `BinaryKits.Zpl` viewer (MIT, C#/.NET +
SkiaSharp), via the subprocess-isolated `BinaryKitsZplBackend`
(`scripts/app_compat/binarykits_zpl/binarykits_backend.py`). No `.NET` is required by core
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

Requires the .NET 8 SDK on `PATH` (`dotnet --version`). `packages.lock.json`
is committed, so restore is reproducible:

```bash
python3 scripts/app_compat/binarykits_zpl/cross_renderer_compare.py --build-helper
# equivalently:
dotnet restore --locked-mode scripts/app_compat/binarykits_zpl/VirtrigBinaryKitsHelper
dotnet build -c Release --no-restore scripts/app_compat/binarykits_zpl/VirtrigBinaryKitsHelper
dotnet list scripts/app_compat/binarykits_zpl/VirtrigBinaryKitsHelper package --vulnerable --include-transitive
```

Rendering itself is offline on POSIX (Linux/macOS, where process-group
containment is verified; Windows reports the optional backend unavailable): the
backend invokes the pre-built helper with `subprocess.Popen(..., shell=False,
start_new_session=True)` under `timeout=limits.max_render_seconds`, owns and
reaps the entire process group on all exits (normal return, early parent exit,
timeout, and cancellation), closes/joins stream reader threads, runs with a
minimal allowlisted child environment (no proxies, dynamic-loader overrides
such as `LD_LIBRARY_PATH`/`DYLD_LIBRARY_PATH`, or unrelated caller variables)
plus a CoreCLR `DOTNET_GCHeapHardLimit` heap cap, drains stdout/stderr
concurrently under hard byte caps, and enforces input-size, media-dimension,
per-axis pixel, page, element, total-pixel, and output-byte budgets inside the
helper (`--max-input-bytes`, `--max-pages`, `--max-pixels`,
`--max-total-pixels`, `--max-width-px`, `--max-height-px`, `--max-elements`,
`--max-output-bytes`, `--max-total-output-bytes`). The helper's manifest, PNG
and PDF outputs must be regular, non-symlink files inside the private output
directory and are read under hard byte caps. Subprocess separation bounds
crashes/timeouts; it is not an OS kernel sandbox, and results are not claimed
to be physically identical to Zebra hardware output.

### How offline rendering is verified

- Unit tests (`tests/test_binarykits_backend.py`) mock the subprocess boundary
  and cover pipe bounds, minimal environment, symlink/escape rejection, byte
  caps, budget argument passing, and pre-render canvas/page-limit rejection.
- `VIRTRIG_BINARYKITS_LIVE=1 pytest tests/test_binarykits_backend.py -k live`
  runs the real pinned helper and compares six label/dpmm combinations against
  `PillowZplBackend`, including zxing-cpp payload decoding.
- `cross_renderer_compare.py` performs no network calls; only the one-time
  NuGet restore above needs the network.

### Dependency audit note

`BinaryKits.Zpl.Viewer` 1.3.1 is the latest upstream release. It pulls
`BinaryKits.Zpl.Label` 3.3.1 -> `SixLabors.ImageSharp` 3.1.12, which currently
has published advisories; no compatible licensed ImageSharp release fixes them
without changing the upstream renderer. The graph is committed in
`packages.lock.json` and the audit command above reports the current status
honestly rather than suppressing it.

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
