# Virtual Printing Lab — Reliability, Stress & Rendering Qualification Report (`v0.7.0-rc.1`)

> **Qualification Date:** `2026-12-11`  
> **Release Candidate:** `v0.7.0-rc.1` (`virtrig==0.7.0rc1`)  
> **Primary Benchmark Host:** macOS `27.3` (`Darwin 27.3.0 arm64`, Apple Silicon), Python `3.12.13`  
> **Reproducible Script:** [`scripts/printing_stress_qualification.py`](../../scripts/printing_stress_qualification.py)  
> **Regression Suite:** [`tests/test_printing_reliability_and_security.py`](../../tests/test_printing_reliability_and_security.py)

---

## 1. Executive Summary

This report completes Milestone 18 and Milestone 20 reliability qualification for VirtRig's Virtual Printing Lab (`virtrig[printing]` and `virtrig[printing-ipp]`) prior to publishing `v0.7.0-rc.1`.

Stress qualification uncovered and enabled remediation of **two genuine production reliability defects** before publication:
1. **Post-job / `on_disconnect` stale-state race (`1420fd7`, `6274213`):** Under rapid fault-injection -> reject -> `set_state(READY)` sequences on Linux CI, a delayed TCP `FIN` triggered `on_disconnect()`, which previously republished a stale `self.printer_state` over `DeviceStateStore`. Fixed by publishing post-job state prior to `PrintJobStore.add()` and calling `_sync_state_from_store(state)` at the top of both `on_disconnect` handlers, verified via 15× rapid back-to-back fault/recovery loops (`test_regression_zpl_and_escpos_disconnect_state_race`).
2. **Upstream `ippeveprinter` unread `stdout` pipe-buffer deadlock (`SEC-P6`):** Under the 100-job IPP stress workload, `ippeveprinter`'s unread 64 KiB `stdout=subprocess.PIPE` buffer filled after ~40–60 jobs and blocked further `write(2)` calls. Fixed in `src/virtrig/printing/ipp.py` by streaming `ippeveprinter` logs to a private `0o700` temporary log file cleaned up on `stop()`, after which all 100 multi-page IPP jobs completed cleanly in `22.69 s`.

> **Honest Finite-Test Boundary:** Finite stress and soak runs (`1,000` ZPL + `1,000` ESC/POS + `100` multi-page IPP jobs) demonstrate bounded storage eviction, zero observed file-descriptor leaks (`fd_delta = 0`), and zero orphan subprocesses under these workloads; they do **not** prove the absolute absence of memory leaks across unbounded multi-day workloads or unseen native PDFium edge cases.

---

## 2. Full-Scale Stress Telemetry (`scripts/printing_stress_qualification.py`)

Command executed:
```bash
uv run --extra printing --extra printing-ipp python scripts/printing_stress_qualification.py \
  --zpl-jobs 1000 --escpos-jobs 1000 --ipp-jobs 100
```

| Workload | Jobs / Pages | Elapsed | Throughput | `p50` | `p95` | `p99` | FIFO Store (`stored / evicted / bytes`) | Peak Py Heap | Max Process RSS | `fd_delta` | Orphans / Spool Leftovers |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Sequential ZPL II** (`50×70mm @ 203 DPI`, real TCP) | `1,000` / `1,000` | `3.252 s` | **`307.52 jobs/s`** | `3.15 ms` | `3.31 ms` | `3.45 ms` | `50 / 950 / 125,085 B` | `8.50 MiB` | `62.20 MiB` | **`0`** | `0` |
| **Sequential ESC/POS** (`80mm roll @ 203 DPI`, real TCP) | `1,000` / `1,000` | `4.078 s` | **`245.21 jobs/s`** | `4.04 ms` | `4.31 ms` | `4.46 ms` | `50 / 950 / 191,555 B` | `5.88 MiB` | `70.75 MiB` | **`0`** | `0` |
| **Multi-Page IPP PDF** (`2-page A4 @ 150 DPI`, live `ippeveprinter` + isolated PDFium subprocess) | `100` / `200` | `22.689 s` | **`4.41 jobs/s`** (`8.82 pages/s`) | `222.25 ms` | `241.43 ms` | `279.89 ms` | `20 / 80 / 1,419,620 B` | *(isolated child)* | `71.70 MiB` | **`0`** | `0` orphans / **`0` spool PDFs left** |
| **Mixed Concurrent** (`2× ZPL + 1× ESC/POS + 1× IPP`) | `80` (`25+25+25+5`) | `2.112 s` | Concurrent | — | — | — | All `80/80` captured | — | `71.70 MiB` | **`0`** | `0` |
| **Start / Stop / Recovery Cycles** (`10×` thermal + `5×` IPP outage/recovery) | `15` cycles | Included | — | — | — | — | Clean teardown | — | `71.70 MiB` | **`0`** | `0` |

### Key Reliability Observations
- **Single-active-job IPP behavior:** Upstream CUPS `ippeveprinter` processes one active print job at a time and returns IPP `server-error-busy` (`Currently printing another job.`) if a second request arrives during active hook execution. Clients submitting concurrent IPP bursts should retry on `server-error-busy` (verified cleanly in `scripts/printing_stress_qualification.py`).
- **Spool cleanup (`SEC-P2`):** After `100` multi-page IPP jobs, `spool_pdf_leftovers == 0` inside the printer's private `0o700` spool directory; disk usage remains `O(1)`.
- **Fragmented & interrupted TCP delivery:** Verified 7-byte chunked ZPL delivery (`COMPLETE`), abrupt client disconnect before `^XZ` (`interrupted=True`, `INTERRUPTED_JOB` diagnostic), and strict FIFO eviction under both `max_stored_jobs` and `max_store_bytes`.

---

## 3. Physical Rendering & Media Qualification Matrix

Independently verified rendered PNG pixel dimensions (`PIL.Image.size`), PDF `/MediaBox` geometry (`pypdfium2.PdfDocument[i].get_size()`), clipping flags, margins, origin offsets, and barcode decodability (`zxing-cpp==3.2.1`):

| Media Configuration | Orientation | Tested DPI | Expected / Verified Pixels | Verification Notes |
| :--- | :--- | :---: | :---: | :--- |
| `30 × 20 mm` (`30x20`) | Portrait | `203` | `240 × 160` | Exact ZPL PNG + PDF export verified |
| `40 × 30 mm` (`40x30`) | Portrait | `203` | `320 × 240` | Exact ZPL PNG + PDF export verified |
| `50 × 70 mm` (`50x70`) | Portrait | `203`, `300`, `600` | `400 × 559`, `591 × 827`, `1181 × 1654` | Code 128 + QR Code decoded via `zxing-cpp` |
| `70 × 50 mm` (`50x70` landscape) | Landscape | `203`, `300` | `559 × 400`, `827 × 591` | Verified landscape media rotation & PDF export |
| `100 × 150 mm` (`100x150`) | Portrait | `203`, `300` | `799 × 1199`, `1181 × 1772` | Exact ZPL shipping-label geometry |
| `58 mm` & `80 mm` receipt rolls | Continuous | `203` | `464 × dynamic`, `639 × dynamic` | Code 128, QR Code, cut detection (`cut_performed=True`) |
| `A4` (`210 × 297 mm`) | Portrait & Landscape | `150`, `300` | `1241 × 1754` / `1754 × 1241` (`150 DPI`), `2481 × 3508` (`300 DPI`) | Exact PDF `/MediaBox` (`595.28 × 841.89 pt`), RGB & monochrome `L` |
| `A5` (`148 × 210 mm`) | Portrait & Landscape | `150` | `874 × 1241` / `1241 × 874` | Verified live over IPP `Create-Job` + `Send-Document` |
| `US Letter` (`215.9 × 279.4 mm`) | Portrait | `150` | `1275 × 1650` | Exact PDF `/MediaBox` (`612.00 × 792.00 pt`) |
| `US Legal` (`215.9 × 355.6 mm`) | Portrait | `150` | `1275 × 2100` | Exact PDF `/MediaBox` (`612.00 × 1008.00 pt`) |
| Custom (`90 × 60 mm`, `120 × 180 mm`) | Portrait | `150`, `203` | `709 × 1063` (`150 DPI`) | Margins, `origin_x_dots`/`origin_y_dots`, & `CONTENT_CLIPPED` verified |

> **Fidelity Disclaimer:** VirtRig verifies logical layout, physical millimeter-to-dot geometry, clipping, text extraction, and independent barcode decodability. It does **not** claim bit-identical physical printer output or complete manufacturer firmware emulation.
