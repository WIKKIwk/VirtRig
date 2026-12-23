# Milestone 40 Engineering Audit Report — Memory Investigation & Optimization, Declarative IPP, Windows Interop & Industrial Fidelity

**Date:** 2026-12-23
**Baseline M38 Commit:** `5135056e89dc583ed072b288e8b56254ca2c7f49`
**Baseline M39 Commit:** `2e9c1f6722bdda7eb1382f285f397df2941ac407` (final M39 docs commit: `cbd140ec945515e5163a541c41bcbd5b1f8a16c9`)
**Qualified M40 Commits:** `4e34d77` (memory optimization), `e9d7859` (declarative `ipp_server`), `d3fd3a3` & `8756388` (Windows native PowerShell IPP verifier), `f499008` (ESC/POS & ZPL II fidelity), `ce25e0f` (Linux M38–M40 benchmark harness), `091aabb` (IPP artifact export ordering), `fbea69f` (`VirtualIppServer` listener shutdown)
**Release Status:** `v0.7.0-rc.5` & stable `v0.7.0` remain on **HOLD** pending upstream PyPI Pillow release `> 13.0.0` (`GHSA-rr9w-vmjp-9cg9` / `CVE-2026-137940`).

---

## 1. Root Cause Investigation: Observed M38 vs. M39 1-Hour RSS Increase

During Milestone 39's single local macOS 1-hour soak (`3,600.669 s`), observed Peak RSS was `77.59 MB` (Final RSS `72.92 MB`) versus Milestone 38's `67.42 MB` (Final `63.41 MB`), an apparent `+15.1%` increase.

### 1.1 Controlled Evidence Ruling Out a Leak or M39 Code Regression

Using identical locked Python `3.12.13` dependencies (`pillow==13.0.0`, `pypdfium2==5.15.2`, `python-barcode==0.16.1`, `segno==1.6.6`, `zxing-cpp==3.2.1`) across detached Git worktrees (`M38 5135056`, `M39 2e9c1f6`, `MAIN cbd140e`):

1. **Python Heap (`tracemalloc`) & Object Retention:**
   - Post-GC Python heap after identical mixed-protocol workloads was identical across all three revisions: **`3.75 MB` (M38) / `3.78 MB` (M39) / `3.76 MB` (MAIN)** (peak `8.35 / 8.86 / 8.80 MB`).
   - Retained `PrintJob`, `RenderedPage`, `PIL.Image.Image`, and `PIL.ImageFont.FreeTypeFont` instances after `SimulationEngine.stop()` + GC: **`0` across all revisions**.
2. **Full-Speed Alternating macOS RSS Blocks (3 paired blocks, same binary & venv):**
   - Block 0 (baseline `52.3–52.5 MB`): M38 `72.95 MB`, M39 `73.11 MB`, MAIN `72.86 MB`.
   - Block 1 (baseline `44.75–44.86 MB`): M38 `67.06 MB`, M39 `67.31 MB`, MAIN `66.88 MB`.
   - Block 2 (baseline `44.73–44.81 MB`): M38 `67.22 MB`, M39 `66.78 MB`, MAIN `66.36 MB`.
   - 3-block means: M38 **`69.08 MB`** vs. M39 **`69.07 MB`** vs. MAIN **`68.70 MB`** (`-0.01 MB` M39 vs. M38).
3. **Controlled Linux 10-Block Comparison (`#51247996999`, AMD EPYC 7763, glibc `2.43`):**
   - Paired `M39 - M38` Peak RSS: **`-0.855 MB`** (`-0.55%`, 95% CI `[-5.54%, +4.44%]`, `4` positive / `6` negative pairs).
   - Paired `M39 - M38` throughput: **`+0.249 ops/s`** (`+0.12%`, 95% CI `[-0.86%, +1.10%]`).

**Verified Conclusion:** The M38 -> M39 `+15.1%` RSS difference was **not a memory leak or code regression**. It resulted from (a) macOS VM shared-cache residency baseline shifts (`~7.6 MB` observed between consecutive blocks on identical binaries) and macOS memory compressor reclaiming dirty pages mid-run during the M38 soak (`67.42 -> 53.16 MB` at `t=2700 s`), compounded by (b) native C-heap allocator retention (`libmalloc` `MALLOC_LARGE` on macOS, `glibc` per-thread `M_ARENA_MAX` arenas on Linux) holding `~18–45 MB` of unreturned native imaging buffers after rendering.

### 1.2 Real Native Allocation Hotspots Identified & Optimized (`4e34d77`)

Profiling isolated subsystems revealed four genuine native-memory & CPU inefficiencies in `src/virtrig/printing/`:

1. **Upfront 4.09 MB ESC/POS Scratch Canvas (`backends.py`):** Every `PillowEscPosBackend.render()` allocated a full `640 × 6394` grayscale `PIL.Image` (`4.09 MB`) regardless of receipt length (`~400–800 px`). Replaced with a dynamically growing canvas starting at `min(max_h_px, 512)` px and doubling on demand up to `max_h_px`, closing the previous buffer on growth.
2. **Repeated FreeType Face Re-Opening Across Worker Threads (`backends.py`):** Every text block re-opened `ImageFont.truetype(...)` on disk. Naive `threading.local()` caching caused 14× native memory duplication under `asyncio.to_thread` (`ThreadPoolExecutor` spawns `min(32, cpu+4)` threads). Replaced with a globally bounded, exclusive-checkout pool (`_FONT_POOL`, max `24` keys × `2` instances) plus font-path caching and a 1×1 measurement `ImageDraw`.
3. **Delayed Native Buffer Release on Intermediate PIL Images (`backends.py`, `barcodes.py`, `document_renderer.py`, `testing.py`):** Added deterministic `.close()` calls on short-lived intermediate `PIL.Image` buffers in `_composite_bw`, `_encode_pdf`, ZPL/TSPL/ESC-POS renderers, barcode/QR/DataMatrix encoders, and PDFium/PWG Raster document rendering.
4. **Python Pixel-Loop 1D Barcode Construction (`barcodes.py`):** Replaced `O(width * height)` Python pixel assignments in `render_1d_barcode()` with a single scanline `bytearray` replicated via `Image.frombytes`.

### 1.3 Before/After Subsystem & Mixed-Protocol Memory Evidence

| Benchmark | Pre-M40 (`cbd140e`) | Post-M40 (`4e34d77` / `ce25e0f`) | Delta |
| :--- | ---: | ---: | ---: |
| Isolated `escpos_2000` RSS delta (macOS) | `+7.64 MB` | **`+1.59 MB`** | **`-79.2%`** |
| Isolated `escpos_2000` throughput | `255.9 jobs/s` | **`300.5 jobs/s`** | **`+17.4%`** |
| Isolated `zpl_2000` throughput | `327.8 jobs/s` | **`395.4 jobs/s`** | **`+20.6%`** |
| Isolated `tspl_2000` throughput | `313.4 jobs/s` | **`349.5 jobs/s`** | **`+11.5%`** |
| 20 s mixed soak private USS delta (macOS) | `+17.87` to `+19.27 MB` | **`+14.06 MB`** | **`-24%` to `-27%`** |
| 10-block Linux Peak RSS (`#51247996999`, mean) | `109.35 MB` (M39) | **`71.19 MB`** (M40) | **`-38.16 MB` (`-34.81%`)** |
| 10-block Linux Final RSS (`#51247996999`, mean) | `109.29 MB` (M39) | **`69.24 MB`** (M40) | **`-40.05 MB` (`-36.55%`)** |
| 60 s sustained Linux End USS (`#51247996999`) | `101.25 MB` (M39) | **`56.39 MB`** (M40) | **`-44.86 MB` (`-44.3%`)** |
| Genuine 1-hour macOS Soak Peak RSS | `77.59 MB` (M39) / `67.42 MB` (M38) | **`57.36 MB`** (M40) | **`-26.1%` vs M39 / `-14.9%` vs M38** |
| Genuine 1-hour macOS Soak Final RSS | `72.92 MB` (M39) / `63.41 MB` (M38) | **`56.00 MB`** (M40) | **`-23.2%` vs M39 / `-11.7%` vs M38** |

All golden PNG visual parity checks remain **`MAE = 0.0`**; zero forced `gc.collect()` calls were added; all security limits remain intact.

---

## 2. Unified Declarative IPP Device Integration (`e9d7859`, `091aabb`)

- Registered protocol identifier **`ipp_server`** (`IppServerAdapter` in `src/virtrig/printing/ipp_adapter.py`) lazily inside `src/virtrig/registry.py` so core installs continue to pull zero printing dependencies.
- Runs natively through `EngineConfig`, `SimulationEngine`, `SimulationHarness`, `virtrig validate`, and `virtrig run` alongside `zpl_printer`, `tspl_printer`, `escpos_printer`, `modbus_tcp`, `modbus_rtu`, `mt_sics`, and `generic_tcp` devices.
- Implements an incremental HTTP/1.1 parser supporting `Content-Length`, `Transfer-Encoding: chunked`, `Expect: 100-continue`, strict header/body caps (`400`/`405`/`413`/`431`/`503`), loopback-only host validation (`127.0.0.1`/`localhost`/`::1`), unprivileged port validation (`0` or `1024..65535`), strict `protocol_options` allowlisting, custom `width_mm`/`height_mm` shorthand, `output_dir` export, live `DeviceStateStore` fault injection & recovery, and `emit_raw_payload_hex = False` to prevent multi-MB PDF hex bloat in `EventBus._history`.
- Added runnable profiles [`examples/printing/ipp_server_profile.yaml`](../../examples/printing/ipp_server_profile.yaml) and [`examples/mes_packaging_line/profile_with_ipp.yaml`](../../examples/mes_packaging_line/profile_with_ipp.yaml) (keeping `examples/mes_packaging_line/profile.yaml` untouched), updated `examples/mes_packaging_line/line_controller.py --with-ipp` to run declaratively via `SimulationHarness`, and added `tests/test_declarative_ipp_device.py` (7 end-to-end tests covering startup rollback, multi-printer store isolation, faults, `connection_refused`, chunked uploads, `Expect: 100-continue`, and CLI `validate`/`run`).

---

## 3. Windows Native IPP Interoperability (`d3fd3a3`, `8756388`, CI `#51254626458`)

Verified `virtrig printing ipp --backend builtin` live on **`windows-latest`** (`Microsoft Windows NT 10.0.26100.0` / Windows Server 2025, PowerShell `7.6.11`, job [`158321941296`](https://github.com/WIKKIwk/VirtRig/actions/runs/51254626458/job/158321941296)) using an independently implemented zero-VirtRig-import PowerShell / .NET `System.Net.Http.HttpClient` RFC 8010/8011 client ([`scripts/interop/windows_ipp_interop.ps1`](../../scripts/interop/windows_ipp_interop.ps1)):

| Scenario | Verified Result (`windows-latest`) |
| :--- | :--- |
| Printer attribute discovery (`Get-Printer-Attributes`) | **PASS** (`printer-name=VirtRig-Win-IPP`, `printer-state=3`, all 5 media keywords advertised) |
| Multi-document & multi-page (`Create-Job` + 2× `Send-Document`) | **PASS** (`job-id=1`, `2` docs, `3` impressions completed) |
| Media A4 (`iso_a4_210x297mm`) @ `150 DPI` | **PASS** (`job-id=2`, `1241 × 1754 px`, `17,610 B` PNG) |
| Media A5 (`iso_a5_148x210mm`) @ `150 DPI` | **PASS** (`job-id=3`, `875 × 1241 px`, `13,326 B` PNG) |
| Media Letter (`na_letter_8.5x11in`) @ `150 DPI` | **PASS** (`job-id=4`, `1275 × 1651 px`, `18,387 B` PNG) |
| Media Legal (`na_legal_8.5x14in`) @ `150 DPI` | **PASS** (`job-id=5`, `1275 × 2100 px`, `20,907 B` PNG) |
| Custom media (`120 × 180 mm`) @ `150 DPI` | **PASS** (`job-id=6`, `709 × 1063 px`, `13,526 B` PNG) |
| `Cancel-Job` & post-cancel recovery `Print-Job` | **PASS** (`job-id=7` -> `job-state=7`, recovery `job-id=8` -> `job-state=9`) |
| Concurrent parallel `Print-Job` tasks | **PASS** (`4/4` completed) |
| Exported PNG artifact validation | **PASS** (`13/13` valid PNG signatures + IHDR pixel bounds) |
| Default isolated subprocess render + graceful `--duration` shutdown | **PASS** (`rc=0`, `STOPPED backend=builtin`, loopback port released) |

No permanent OS printer queues are registered, no Microsoft IPP Class Driver / WPP compatibility is claimed, and community Issues `#31` and `#32` remain untouched.

---

## 4. Industrial Printing Fidelity (`f499008`)

- **ESC/POS (`src/virtrig/printing/{escpos_parser,backends}.py`):**
  - Enabled official Epson `ESC *` double-density bit-image modes `1` (8-dot) and `33` (24-dot) alongside modes `0` and `32`, preserving `UNSUPPORTED_COMMAND` warnings for undefined modes.
  - Added `ESC $ nL nH` absolute horizontal position and `GS L nL nH` left margin.
  - Carried `line_spacing_dots` onto `EscPosBitmapItem` so `ESC 3 24` + `ESC * 33` multi-band graphics stitch cleanly with zero vertical gap while preserving default `+6` dot padding when unset.
  - Expanded official Epson `ESC t` codepage table with 12 additional multilingual pages (`cp737`, `cp851`, `cp855`, `cp857`, `cp862`, `cp864`, `cp869`, `cp1250`, `cp1253`, `cp1254`, `cp1255`, `cp1257` — 23 total mapped codepages).
- **ZPL II (`src/virtrig/printing/{zpl_parser,backends,barcodes,models}.py`):**
  - Implemented official Zebra `^TBa,w,h` text-block handling: word wrapping, strict height hard-clipping (unlike `^FB`), `N`/`R`/`I`/`B` rotation, alignment, reverse-video (`^FR`), SVG `<clipPath>` parity, and PDF `/MediaBox` consistency.
  - Implemented GS1-128 (`^BC` modes `D`, `U` auto Mod-10 check digit, `>;>8` FNC1 prefix, `>8` variable-length AI separator, `>:`/`>5`/`>6`/`>7` subset switches, `>0` literal `>` escape) via `python-barcode` `gs1_128`, independently decoded by `zxing-cpp` as `content_type="GS1"`, `symbology_identifier="]C1"`.
  - Added optional `content_type` and `symbology_identifier` metadata to `DecodedBarcode`.
- **Golden Fixtures & TCP Interop (`tests/test_zpl_escpos_fidelity_m40.py`):** Added cross-OS font-free golden fixtures `golden_fontfree_escpos_escstar_m40_80mm.{bin,png}` and `golden_fontfree_zpl_gs1_128_m40_50x70.{zpl,png}` (`MAE = 0.0`).

---

## 5. Controlled Linux M38–M40 Performance & IPP Qualification (`#51247996999`)

Executed on isolated GitHub Actions Linux (`ubuntu-latest`, `AMD EPYC 7763`, `4` logical cores, `15.61 GB` RAM, Python `3.12.13`, `glibc 2.43`, identical locked environment, `10` balanced alternating blocks × `10 s` + `60 s` sustained per revision).

### 5.1 10-Block Balanced Comparison (`n = 10` per revision)

| Metric | M38 (`5135056`) Mean [95% CI] | M39 (`2e9c1f6`) Mean [95% CI] | **M40 (`ce25e0f`) Mean [95% CI]** | Paired `M40 - M39` [95% CI] | Pairs Won |
| :--- | ---: | ---: | ---: | ---: | :---: |
| Aggregate `ops/s` | `226.30` [`224.77`, `227.82`] | `226.55` [`225.36`, `227.73`] | **`257.43`** [`255.38`, `259.49`] | **`+13.64%`** [`+12.36%`, `+14.93%`] | **10 / 10** |
| CPU `ms/op` | `5.953` [`5.920`, `5.985`] | `5.952` [`5.927`, `5.977`] | **`5.490`** [`5.449`, `5.531`] | **`-7.76%`** [`-8.68%`, `-6.83%`] | **10 / 10** |
| Peak RSS (`MB`) | `110.20` [`106.84`, `113.57`] | `109.35` [`106.14`, `112.56`] | **`71.19`** [`70.18`, `72.20`] | **`-34.81%`** [`-36.84%`, `-32.77%`] | **10 / 10** |
| Final RSS (`MB`) | `110.15` [`106.75`, `113.55`] | `109.29` [`106.07`, `112.51`] | **`69.24`** [`68.07`, `70.41`] | **`-36.55%`** [`-38.73%`, `-34.36%`] | **10 / 10** |
| ZPL `p50 / p95 / p99` (ms) | `10.91 / 22.88 / 25.53` | `10.55 / 22.93 / 25.03` | **`10.27 / 19.51 / 21.43`** | Lower across all percentiles | — |
| Errors / FD / Task delta | `0 / 0 / 0` | `0 / 0 / 0` | **`0 / 0 / 0`** | — | — |

### 5.2 Sustained 60-Second Linux Comparison

| Revision | Total Ops | Throughput | CPU `ms/op` | Peak RSS | Final RSS | End USS (Private) | Errors / FD / Task |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| M38 (`5135056`) | `14,460` | `238.50 ops/s` | `5.9129` | `114.63 MB` | `114.02 MB` | `102.23 MB` | `0 / 0 / 0` |
| M39 (`2e9c1f6`) | `14,375` | `237.05 ops/s` | `5.9506` | `113.11 MB` | `112.93 MB` | `101.25 MB` | `0 / 0 / 0` |
| **M40 (`ce25e0f`)** | **`16,289`** | **`268.65 ops/s`** (`+13.3%`) | **`5.5129`** (`-7.4%`) | **`72.43 MB`** (`-36.0%`) | **`68.16 MB`** (`-39.6%`) | **`56.39 MB`** (`-44.3%`) | **`0 / 0 / 0`** |

### 5.3 Dedicated IPP Benchmarks (Linux `#51247996999` & macOS)

| Workload | Linux (`AMD EPYC 7763`) | macOS (`Apple Silicon`) | Verified PNGs / Leaks |
| :--- | :--- | :--- | :--- |
| In-process `[2, 1]` (`24` jobs, `48` docs, `72` pages) | `6.86 jobs/s` (`20.59 pages/s`), RSS `92.77 MB` | `38.26 jobs/s` (`114.77 pages/s`), RSS `83.56 MB` | `72/72` PNGs, `0` FD/orphan |
| Isolated `[2, 1]` (`12` jobs, `24` docs, `36` pages) | `1.20 jobs/s` (`3.60 pages/s`), RSS `73.68 MB` | `2.62 jobs/s` (`7.87 pages/s`), RSS `83.73 MB` | `36/36` PNGs, `0` FD/orphan |
| In-process `[3, 3]` (`24` jobs, `48` docs, `144` pages) | `3.43 jobs/s` (`20.58 pages/s`), RSS `96.41 MB` | `19.32 jobs/s` (`115.91 pages/s`), RSS `87.36 MB` | `144/144` PNGs, `0` FD/orphan |
| Isolated `[3, 3]` (`12` jobs, `24` docs, `72` pages) | `1.03 jobs/s` (`6.15 pages/s`), RSS `66.52 MB` | `2.53 jobs/s` (`15.16 pages/s`), RSS `87.38 MB` | `72/72` PNGs, `0` FD/orphan |
| Mid-render `Cancel-Job` (`10` trials) | `p50=0.540 ms`, `max=0.579 ms`, `0` leaked/orphans | `p50=0.333 ms`, `max=0.406 ms`, `0` leaked/orphans | `0` leaks |
| 20-cycle heavy render + mid-render cancel (macOS) | — | RSS `54.03 -> 54.19 MB` (cycles 5–20), USS `40.91 -> 41.06 MB` | `0` FD/orphan |

---

## 6. Genuine 1-Hour M40 Mixed-Protocol Soak Qualification

Executed undisturbed on macOS (`Python 3.12.13`) from `2026-12-23T04:34:25Z` to `2026-12-23T05:34:26Z` (`3,600.653 s`):

- **Total Operations:** `1,518,000` (`421.59 ops/s`)
  - ZPL II: `116,298` (`116,296` rendered; `p50=0.473 ms`, `p95=1.095 ms`, `p99=3.869 ms`)
  - TSPL2: `115,018` (`115,018` rendered; `p50=0.459 ms`, `p95=0.882 ms`, `p99=1.369 ms`)
  - ESC/POS: `115,017` (`115,017` rendered; `p50=0.437 ms`, `p95=0.853 ms`, `p99=1.310 ms`)
  - Modbus TCP: `573,744` (`p50=0.366 ms`, `p95=1.059 ms`, `p99=3.925 ms`)
  - Modbus RTU: `574,875` (`p50=0.393 ms`, `p95=1.161 ms`, `p99=3.985 ms`)
  - Live Protocol Status Queries (`~HS` / `<ESC>!?` / `DLE EOT`): `23,048` (`p50=3.857 ms`, `p95=6.890 ms`, `p99=10.343 ms`)
- **Fault Injection & Isolation Cycles:** `23/23` verified (`0` errors)
- **Memory & Resources:**
  - Start RSS: `44.50 MB` | **Peak RSS: `57.36 MB`** | **Final RSS: `56.00 MB`**
  - Steady-state slope (`t=900 s` `56.28 MB` -> `t=3600 s` `56.00 MB`): **`~0.00 MB / 1,000 ops`**
  - Avg CPU: `45.29%` | FDs: `7 -> 17 peak -> 7` (`fd_delta = 0`) | Tasks: `1 -> 1` (`task_delta = 0`)
- **5-Minute RSS Samples (MB):** `37.66` (`300s`), `54.42` (`600s`), `56.28` (`900s`), `53.77` (`1200s`), `54.86` (`1500s`), `42.55` (`1800s`), `39.95` (`2100s`), `56.44` (`2400s`), `57.05` (`2700s`), `57.19` (`3000s`), `57.36` (`3300s`), `56.00` (`3600s`).

---

## 7. Confirmed Defects Found & Resolved During Milestone 40

1. **Thread-Local FreeType Cache Duplication (caught during M40 profiling, fixed in `4e34d77`):** Initial `threading.local()` font caching caused 14× native memory duplication (`+12 MB`) across `asyncio.to_thread` worker threads; replaced with globally bounded exclusive-checkout `_FONT_POOL` (`max 24 keys × 2`).
2. **PowerShell Single-Element `-JobAttrs` Array Flattening (caught on `windows-latest` CI `#51247997083`, fixed in `8756388`):** Single-element nested array `@(@(0x44, "media", ...))` flattened into `Int32` in PowerShell; replaced with `New-IppAttr` hashtables and explicit `[System.Threading.Tasks.Task[]]` typing.
3. **Declarative `ipp_server` Disk-Export Ordering Race (caught on `windows-latest` CI `#51250957075`, fixed in `091aabb`):** `PrintJobStore.add()` ran before `on_job_finished` wrote PNGs to `output_dir`, allowing callers waking from `wait_for_jobs(1)` on slower NTFS I/O to observe missing `output_dir`. Fixed by exporting via `PrintJobStore.export_job_object()` in an `on_job_rendered` hook prior to `store.add()` (outside `self._lock`) and creating `output_dir` in `on_start()`.
4. **Python 3.12+ Windows `ProactorEventLoop` `wait_closed()` Block on Active Connections (caught on `windows-latest` CI `#51252754935`, fixed in `fbea69f`):** `VirtualIppServer._close_listener_only()` awaited `server.wait_closed()` before cancelling `_active_connections`, risking hangs when going offline during active client polling. Fixed by cancelling `_active_connections` before `wait_closed()` with bounded `asyncio.timeout(1.0)`.

---

## 8. Reproduction Commands

```bash
# 1. Controlled 10-block M38-M40 benchmark + 60s sustained comparison
uv run python scripts/controlled_perf_benchmark.py --blocks 10 --duration 10 --sustained-duration 60 --output m38_m40.json

# 2. Dedicated IPP multi-document & cancellation benchmark
uv run python scripts/ipp_workload_benchmark.py --output ipp_benchmark.json

# 3. Genuine 1-hour mixed-protocol soak
uv run python scripts/mixed_protocol_soak.py --mode soak --duration 3600 --sample-interval 300 --output m40_1h_soak.json

# 4. Windows native PowerShell IPP verifier (Windows PowerShell 7+)
./scripts/interop/windows_ipp_interop.ps1 -PythonExe ".venv/Scripts/python.exe"

# 5. Lifecycle stress (1000 normal + 100x fault/cancel/concurrency cycles)
uv run python scripts/lifecycle_stress.py --cycles 1000 --trials 100
```
