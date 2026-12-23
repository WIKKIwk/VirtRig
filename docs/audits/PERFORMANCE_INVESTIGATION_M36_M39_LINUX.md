# Isolated Linux Performance Qualification (M36–M39), Instrumented IPP Benchmark & 1-Hour M39 Soak

- **Date:** 2026-12-23
- **Linux Controlled Benchmark Run:** GitHub Actions `ubuntu-latest` Run [`#51226597244`](https://github.com/WIKKIwk/VirtRig/actions/runs/51226597244) (`completed/success`, artifact `perf-compare-linux`, harness [`scripts/controlled_perf_benchmark.py`](../../scripts/controlled_perf_benchmark.py))
- **Revisions Compared (Isolated Detached Worktrees):**
  - **M36:** `42d8155ee81f569f7e115eb8c9ad622b3630a6e0`
  - **M37:** `47dd014038cdbab5c4830b9b6e9cdd04693af712`
  - **M38:** `5135056e89dc583ed072b288e8b56254ca2c7f49`
  - **M39:** `72483595f3cff7a7161cf525a327998f2cfc0cc6` (code-equivalent for simulation runtime to final M39 code commit `263e84b`)
- **Linux Host Telemetry (`#51226597244`):** `Linux-7.0.0-1024-azure-x86_64-with-glibc2.43`, `AMD EPYC 9V74 80-Core Processor` (`4` logical vCPUs, `15.61 GB` RAM), Python `3.12.13`, `cpu_freq_mhz: 3703.5 MHz` (start) / `3413.4 MHz` (end), `load_avg: [1.02, 0.24, 0.08]` → `[1.36, 1.31, 0.90]`, `system_cpu_pct: 5.3%` → `0.0%` (virtualized Azure VM exposes no `/sys/class/thermal` hardware sensors).

---

## 1. Resolving M36–M38 Thermal Uncertainty on Isolated Linux

In Milestone 38, laptop CPU thermal frequency stepping left a `~±10–13%` paired 95% confidence interval on macOS. Running the identical 10-block balanced alternating comparison (`40` trials, `10 s` each, `2 s` warmup, `1.5 s` cooldown) + `4 × 60 s` sustained runs on an isolated `ubuntu-latest` Linux VM reduced paired 95% confidence-interval widths to **`±0.5–1.0%`**.

### 10-Block Balanced Summary (`n = 10` per Revision, `40` Trials Total)

| Revision | Commit | Median `ops/s` | Mean ± SD (`ops/s`) | 95% CI (`ops/s`) | `cpu_ms/op` (Median / Mean) | Peak RSS Median (`MB`) | ZPL `p50 / p95 / p99` (`ms`) | Errors / FDΔ / TaskΔ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **M36** | `42d8155` | `284.46` | `284.57 ± 2.31` | `[282.92, 286.23]` | `4.647 / 4.645` | `110.42` | `7.66 / 13.32 / 18.05` | `0 / 0 / 0` |
| **M37** | `47dd014` | `284.70` | `284.80 ± 1.41` | `[283.79, 285.81]` | `4.643 / 4.637` | `106.82` | `7.69 / 13.20 / 18.04` | `0 / 0 / 0` |
| **M38** | `5135056` | `286.04` | `284.88 ± 2.02` | `[283.44, 286.33]` | `4.621 / 4.634` | `108.36` | `7.65 / 13.29 / 18.16` | `0 / 0 / 0` |
| **M39** | `7248359` | `284.81` | `285.45 ± 2.20` | `[283.87, 287.02]` | `4.634 / 4.626` | `106.66` | `7.66 / 13.19 / 18.01` | `0 / 0 / 0` |

### Matched Paired Differences Across All 6 Revision Pairs (`n = 10` Blocks)

| Pair | Throughput Δ Median (`ops/s` / `%`) | Throughput Δ Mean ± SD (`ops/s`) | Throughput Δ 95% CI (`%`) | Sign Split (`+ / - / =`) | `cpu_ms/op` Δ Median (`ms` / `%`) | `cpu_ms/op` Δ 95% CI (`%`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`M37 - M36`** | `+0.10` (`+0.04%`) | `+0.23 ± 2.03` | `[-0.42%, +0.59%]` | `5+ / 5- / 0=` | `+0.001` (`+0.01%`) | `[-0.69%, +0.34%]` |
| **`M38 - M36`** | `-0.39` (`-0.13%`) | `+0.31 ± 3.13` | `[-0.67%, +0.91%]` | `5+ / 5- / 0=` | `-0.012` (`-0.26%`) | `[-0.97%, +0.50%]` |
| **`M39 - M36`** | `+0.55` (`+0.19%`) | `+0.88 ± 2.71` | `[-0.37%, +0.99%]` | `5+ / 5- / 0=` | `-0.018` (`-0.38%`) | `[-1.06%, +0.22%]` |
| **`M38 - M37`** | `-0.20` (`-0.07%`) | `+0.08 ± 1.99` | `[-0.47%, +0.53%]` | `5+ / 5- / 0=` | `+0.006` (`+0.14%`) | `[-0.52%, +0.41%]` |
| **`M39 - M37`** | `+0.88` (`+0.31%`) | `+0.65 ± 2.27` | `[-0.34%, +0.80%]` | `6+ / 4- / 0=` | `-0.014` (`-0.30%`) | `[-0.80%, +0.31%]` |
| **`M39 - M38`** | `+1.48` (`+0.52%`) | `+0.56 ± 3.26` | `[-0.61%, +1.02%]` | `6+ / 4- / 0=` | `-0.016` (`-0.34%`) | `[-0.99%, +0.63%]` |

### Sustained `60 s` Comparison on Isolated Linux (`#51226597244`)

| Revision | Duration (`s`) | Total Ops | Throughput (`ops/s`) | `cpu_ms/op` | Peak / End RSS (`MB`) | Errors / FDΔ / TaskΔ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **M36** (`42d8155`) | `60.620` | `17,924` | `295.68` | `4.6759` | `110.95 / 110.42` | `0 / 0 / 0` |
| **M37** (`47dd014`) | `60.617` | `17,996` | `296.88` | `4.6560` | `110.05 / 109.98` | `0 / 0 / 0` |
| **M38** (`5135056`) | `60.638` | `18,044` | `297.57` | `4.6436` | `113.18 / 112.99` | `0 / 0 / 0` |
| **M39** (`7248359`) | `60.621` | `17,891` | `295.13` | `4.6744` | `112.98 / 112.90` | `0 / 0 / 0` |

### Statistical Interpretation & Remaining Uncertainty

- Every pairwise 95% confidence interval across M36, M37, M38, and M39 spans zero within **`[-0.67%, +1.02%]`** for throughput and **`[-1.06%, +0.63%]`** for `cpu_ms/op`, and all four `60 s` sustained runs sit within a **`0.83%`** total spread (`295.13`–`297.57 ops/s`).
- **Remaining Uncertainty:** Shared cloud VM hypervisor jitter accounts for roughly **`±0.8–1.0%`** residual variance; any true performance delta smaller than `~1%` remains below measurement noise, while any regression `>= 1.1%` is ruled out at 95% confidence across M36 → M37 → M38 → M39.

---

## 2. Instrumented IPP Workload Benchmark (`scripts/ipp_workload_benchmark.py`)

Both macOS (`Apple M4`, local) and Linux (`AMD EPYC 9V74`, CI `#51226597244`) executed the instrumented benchmark verifying `pypdfium2` fixture page counts, `IppJobRecord.document_count`, IPP `job-impressions-completed`, and valid PNG signatures on every rendered page:

| Environment | Workload (`docs × pages/doc`) | Verified (`jobs / docs / pages / PNGs`) | Throughput (`jobs/s` / `pages/s`) | Latency (`p50 / p95 / p99`) | Leaks / Errors |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **macOS arm64** | In-process `[2, 1]` (`3p/job`) | `24 / 48 / 72 / 72` | `25.61 / 76.84` | `108.04 / 372.22 / 397.64 ms` | `0 / fd=0 / orphan=0` |
| **macOS arm64** | Isolated `[2, 1]` (`3p/job`) | `12 / 24 / 36 / 36` | `2.63 / 7.88` | `1495.47 / 1548.17 / 1567.57 ms` | `0 / fd=0 / orphan=0` |
| **macOS arm64** | In-process `[3, 3]` (`6p/job`) | `24 / 48 / 144 / 144` | `19.60 / 117.62` | `198.82 / 213.44 / 218.32 ms` | `0 / fd=0 / orphan=0` |
| **macOS arm64** | Isolated `[3, 3]` (`6p/job`) | `12 / 24 / 72 / 72` | `2.22 / 13.31` | `1810.22 / 1944.02 / 1958.06 ms` | `0 / fd=0 / orphan=0` |
| **macOS arm64** | Mid-render `Cancel-Job` (`10` trials) | `0` leaked jobs | — | `0.253 / 0.633 / 0.633 ms` (`max 0.633`) | `orphan=0` |
| **Linux x86_64** | In-process `[2, 1]` (`3p/job`) | `24 / 48 / 72 / 72` | `10.12 / 30.35` | `381.22 / 401.34 / 481.60 ms` | `0 / fd=0 / orphan=0` |
| **Linux x86_64** | Isolated `[2, 1]` (`3p/job`) | `12 / 24 / 36 / 36` | `1.61 / 4.84` | `2459.72 / 2518.84 / 2521.83 ms` | `0 / fd=0 / orphan=0` |
| **Linux x86_64** | In-process `[3, 3]` (`6p/job`) | `24 / 48 / 144 / 144` | `5.15 / 30.90` | `777.94 / 782.90 / 785.16 ms` | `0 / fd=0 / orphan=0` |
| **Linux x86_64** | Isolated `[3, 3]` (`6p/job`) | `12 / 24 / 72 / 72` | `1.38 / 8.27` | `2907.34 / 2909.98 / 2916.81 ms` | `0 / fd=0 / orphan=0` |
| **Linux x86_64** | Mid-render `Cancel-Job` (`10` trials) | `0` leaked jobs | — | `0.381 / 0.496 / 0.496 ms` (`max 0.496`) | `orphan=0` |

---

## 3. Genuine 1-Hour Mixed-Protocol Soak on M39 (`2e9c1f6`)

- **Window:** `2026-12-23T02:22:11.528Z` → `2026-12-23T03:22:12.210Z` (`3,600.669 s`)
- **Total Operations:** **`1,531,267`** (**`425.27 ops/s`** aggregate)
- **Fault/Recovery & Device Isolation Cycles:** **`23 / 23 PASS`**
- **Errors:** **`0`**
- **Resource Stability:** RSS `44.20 MB` start → `77.59 MB` peak → `72.92 MB` end (`avg CPU 47.68%`), FDs `7 -> 19 peak -> 7` (**`fd_delta = 0`**), `asyncio` tasks `1 -> 1` (**`task_delta = 0`**).

### Per-Protocol Breakdown (1-Hour M39 Soak)

| Protocol / Operation | Total Count | Throughput (`ops/s`) | `p50` (`ms`) | `p95` (`ms`) | `p99` (`ms`) | `max` (`ms`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **ZPL II** (`:Z64:`/`~DG`/`^XG`) | `116,419` | `32.33` | `0.383` | `1.120` | `3.931` | `33.073` |
| **TSPL / TSPL2** | `115,367` | `32.04` | `0.357` | `0.511` | `0.627` | `10.426` |
| **ESC/POS** | `115,366` | `32.04` | `0.371` | `0.574` | `0.704` | `11.886` |
| **Modbus TCP** | `579,837` | `161.04` | `0.221` | `0.901` | `3.675` | `13.140` |
| **Modbus RTU-over-TCP** | `581,160` | `161.40` | `0.218` | `0.906` | `3.613` | `19.673` |
| **Live Status Queries** (`~HS`, `<ESC>!?`, `DLE EOT`) | `23,118` | `6.42` | `3.792` | `5.222` | `8.067` | `31.018` |

### 5-Minute Telemetry Samples (1-Hour M39 Soak)

| Elapsed (`s`) | RSS (`MB`) | CPU (`%`) | Open FDs | Active Tasks | Cumulative ZPL / TSPL / ESC/POS | Cumulative Modbus TCP / RTU | Errors |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `300.0` | `72.16` | `48.6` | `16` | `10` | `9,682 / 9,620 / 9,620` | `48,461 / 48,600` | `0` |
| `600.0` | `74.09` | `48.5` | `16` | `10` | `19,369 / 19,240 / 19,240` | `96,897 / 97,175` | `0` |
| `900.0` | `74.05` | `48.7` | `17` | `12` | `29,053 / 28,857 / 28,856` | `145,199 / 145,593` | `0` |
| `1200.0` | `74.12` | `47.3` | `16` | `10` | `38,766 / 38,473 / 38,473` | `193,743 / 194,236` | `0` |
| `1500.0` | `74.44` | `48.2` | `19` | `14` | `48,429 / 48,012 / 48,011` | `240,633 / 241,273` | `0` |
| `1800.0` | `74.28` | `47.7` | `16` | `10` | `58,117 / 57,587 / 57,587` | `288,279 / 289,042` | `0` |
| `2100.0` | `77.12` | `47.4` | `18` | `14` | `67,831 / 67,214 / 67,214` | `336,806 / 337,659` | `0` |
| `2400.1` | `77.25` | `47.2` | `16` | `10` | `77,540 / 76,833 / 76,833` | `385,208 / 386,152` | `0` |
| `2700.1` | `77.31` | `47.0` | `16` | `10` | `87,263 / 86,468 / 86,468` | `433,942 / 434,971` | `0` |
| `3000.1` | `77.59` | `47.0` | `18` | `14` | `96,983 / 96,103 / 96,102` | `482,634 / 483,761` | `0` |
| `3300.1` | `77.41` | `46.9` | `16` | `10` | `106,705 / 105,737 / 105,737` | `531,375 / 532,579` | `0` |
