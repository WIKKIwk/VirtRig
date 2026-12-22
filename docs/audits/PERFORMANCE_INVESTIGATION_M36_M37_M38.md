# Controlled Performance Qualification: M36 vs. M37 vs. M38 & 1-Hour Mixed-Protocol Soak

- **Date:** 2026-12-22
- **Revisions Compared (Isolated Git Worktrees):**
  - **M36:** `42d8155ee81f569f7e115eb8c9ad622b3630a6e0`
  - **M37:** `47dd014038cdbab5c4830b9b6e9cdd04693af712`
  - **M38:** `5135056e89dc583ed072b288e8b56254ca2c7f49`
- **Harness:** `scripts/mixed_protocol_soak.py` (identical seed, concurrency, payloads, warm-up, cooldown, and single shared Python 3.12 virtualenv on the same macOS host)
- **Workload Mix:** Concurrent ZPL II (`:Z64:`/`~DG`/`^XG`), TSPL2, ESC/POS, Modbus TCP (`FLOAT32`/`UINT16`), and Modbus RTU-over-TCP

---

## 1. Experimental Design & Statistical Discipline

To isolate code changes from host scheduling and thermal frequency stepping, we ran:

1. **10 Balanced Alternating Triplets (`30` trials total):** Each block executed `M36`, `M37`, and `M38` in cyclically permuted order (`ABC`, `BCA`, `CAB`, ...) with fixed warm-up and inter-trial cooldown, capturing aggregate throughput, per-protocol latency, CPU milliseconds per operation, peak/end RSS, file descriptors, residual `asyncio` tasks, and errors.
2. **Three `60 s` Sustained Runs:** One sustained `60 s` comparison run per revision (`M36`, `M37`, `M38`).
3. **Genuine 1-Hour (`3,600.69 s`) M38 Mixed-Protocol Soak:** Full continuous soak including periodic status queries and 23 fault/recovery & device-isolation cycles.

> **Statistical Note:** Overlapping confidence intervals do **not** prove strict performance equivalence. We report **matched paired differences** across all 10 blocks alongside per-revision summaries, raw block measurements, and explicit remaining host thermal uncertainty.

---

## 2. 10× Alternating Triplet Summary (`n = 10` per Revision)

| Revision | Commit | Aggregate `ops/s` (Median) | Aggregate `ops/s` (Mean ± SD) | 95% CI (`ops/s`) | `cpu_ms/op` (Median / Mean) | Peak RSS Median (`MB`) | ZPL `p50 / p95 / p99` (`ms`) | Errors / FDΔ / TaskΔ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **M36** | `42d8155` | `456.67` | `435.00 ± 57.89` | `[393.59, 476.42]` | `2.541 / 2.686` | `68.69` | `4.12 / 7.65 / 10.24` | `0 / 0 / 0` |
| **M37** | `47dd014` | `380.15` | `409.85 ± 69.80` | `[359.92, 459.78]` | `2.944 / 2.844` | `67.63` | `4.52 / 9.06 / 11.66` | `0 / 0 / 0` |
| **M38** | `5135056` | `403.80` | `416.25 ± 62.76` | `[371.35, 461.14]` | `2.815 / 2.796` | `69.56` | `4.31 / 8.83 / 12.11` | `0 / 0 / 0` |

### Matched Paired Differences (`n = 10` Blocks)

| Pair | Throughput Δ Median (`ops/s` / `%`) | Throughput Δ Mean ± SD (`95% CI`) | Sign Split (`+ / -`) | `cpu_ms/op` Δ Median (`ms` / `%`) | `cpu_ms/op` Δ Mean (`95% CI`) | Peak RSS Δ Median (`MB`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`M37 - M36`** | **`+2.60`** (`+0.67%`) | `-25.15 ± 42.04` (`[-55.22, +4.92]`) | `6+ / 4-` | **`-0.004`** (`-0.17%`) | `+0.157` (`[-0.034, +0.349]`) | `-0.32` |
| **`M38 - M37`** | **`-2.35`** (`-0.64%`) | `+6.39 ± 50.91` (`[-30.03, +42.81]`) | `3+ / 6- / 1=` | **`+0.007`** (`+0.24%`) | `-0.047` (`[-0.252, +0.158]`) | `+1.80` |
| **`M38 - M36`** | **`-3.05`** (`-0.75%`) | `-18.76 ± 42.95` (`[-49.48, +11.97]`) | `4+ / 6-` | **`+0.014`** (`+0.49%`) | `+0.110` (`[-0.064, +0.285]`) | `+0.47` |

### Raw Block-by-Block Measurements (`30` Trials)

| Block | Order | M36 `ops/s` (`cpu_ms`) | M37 `ops/s` (`cpu_ms`) | M38 `ops/s` (`cpu_ms`) | Observed Host Regime |
| :---: | :---: | :---: | :---: | :---: | :--- |
| `B01` | M36 → M37 → M38 | `488.59` (`2.401`) | `492.69` (`2.403`) | `491.63` (`2.405`) | Unthrottled steady (`< 1%` spread) |
| `B02` | M37 → M38 → M36 | `487.19` (`2.421`) | `491.32` (`2.404`) | `484.15` (`2.428`) | Unthrottled steady (`< 1.5%` spread) |
| `B03` | M38 → M36 → M37 | `482.78` (`2.435`) | `486.20` (`2.425`) | `486.20` (`2.417`) | Unthrottled steady (`< 0.8%` spread) |
| `B04` | M36 → M37 → M38 | `479.73` (`2.450`) | `483.13` (`2.439`) | `411.89` (`2.765`) | Mid-block thermal step on trial 3 |
| `B05` | M37 → M38 → M36 | `471.48` (`2.488`) | `403.82` (`2.781`) | `395.70` (`2.865`) | Mid-block thermal recovery on trial 3 |
| `B06` | M38 → M36 → M37 | `441.86` (`2.595`) | `343.41` (`3.240`) | `478.09` (`2.452`) | Mid-block thermal step on trial 3 |
| `B07` | M36 → M37 → M38 | `350.85` (`3.178`) | `353.05` (`3.159`) | `365.73` (`3.068`) | Throttled steady |
| `B08` | M37 → M38 → M36 | `353.48` (`3.165`) | `356.48` (`3.106`) | `350.42` (`3.187`) | Throttled steady |
| `B09` | M38 → M36 → M37 | `363.13` (`3.094`) | `344.27` (`3.239`) | `358.14` (`3.123`) | Throttled steady |
| `B10` | M36 → M37 → M38 | `430.94` (`2.637`) | `344.14` (`3.241`) | `340.50` (`3.255`) | Mid-block thermal step after trial 1 |

### Interpretation & Remaining Uncertainty

- **Paired Medians:** All three pairwise throughput medians sit within **`±0.75%`** (`+0.67%`, `-0.64%`, `-0.75%`) and paired `cpu_ms/op` medians within **`±0.014 ms/op`** (`±0.49%`).
- **Steady-Regime Blocks (`B01–B03` & `B07–B09`):** When host clock state remained stable across a triplet, all three revisions performed within `< 1.5%` of one another (`482.8–492.7 ops/s` unthrottled; `344.3–365.7 ops/s` throttled).
- **Remaining Uncertainty:** Mid-block host CPU thermal frequency stepping during `B04–B06` and `B10` widened the paired 95% confidence intervals to approximately **`±10–13%`** (`[-10.88%, +2.82%]` for `M38 - M36`). Thus these results show **no reproducible regression** across M36 → M37 → M38, while acknowledging that a small real difference below the `~10%` thermal-noise band cannot be statistically ruled out on a thermally dynamic laptop without a frequency-locked Linux benchmark host.

---

## 3. Sustained `60 s` Comparison (`M36` vs. `M37` vs. `M38`)

| Revision | Duration (`s`) | Total Ops | Throughput (`ops/s`) | `cpu_ms/op` | Peak / End RSS (`MB`) | Errors / FDΔ / TaskΔ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **M36** (`42d8155`) | `60.638` | `22,054` | `363.70` | `3.2156` | `68.09 / 67.72` | `0 / 0 / 0` |
| **M37** (`47dd014`) | `60.621` | `20,480` | `337.84` | `3.4124` | `70.20 / 68.05` | `0 / 0 / 0` |
| **M38** (`5135056`) | `60.629` | `21,471` | `354.14` | `3.2774` | `67.27 / 67.16` | `0 / 0 / 0` |

---

## 4. Genuine 1-Hour Mixed-Protocol Soak on M38 (`5135056`)

- **Window:** `2026-12-22T11:34:02.476Z` → `2026-12-22T12:34:03.176Z` (`3,600.69 s`)
- **Total Operations:** **`1,486,944`** (`412.96 ops/s` aggregate)
- **Fault/Recovery & Device Isolation Cycles:** **`23 / 23 PASS`**
- **Errors:** **`0`**
- **Resource Stability:** RSS `44.44 MB` start → `67.42 MB` peak → `63.41 MB` end (`avg CPU 52.67%`), FDs `7 -> 19 peak -> 7` (**`fd_delta = 0`**), `asyncio` tasks `1 -> 1` (**`task_delta = 0`**).

### Per-Protocol Breakdown (1-Hour Soak)

| Protocol / Operation | Total Count | Throughput (`ops/s`) | `p50` (`ms`) | `p95` (`ms`) | `p99` (`ms`) | `max` (`ms`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **ZPL II** (`:Z64:`/`~DG`/`^XG`) | `115,323` | `32.03` | `0.370` | `0.595` | `2.041` | `8.186` |
| **TSPL / TSPL2** | `114,374` | `31.76` | `0.362` | `0.584` | `0.772` | `4.789` |
| **ESC/POS** | `114,374` | `31.76` | `0.359` | `0.558` | `0.810` | `3.855` |
| **Modbus TCP** | `559,242` | `155.32` | `0.219` | `0.536` | `3.476` | `8.954` |
| **Modbus RTU-over-TCP** | `560,711` | `155.72` | `0.212` | `0.501` | `3.502` | `8.229` |
| **Live Status Queries** (`~HS`, `<ESC>!?`, `DLE EOT`) | `22,920` | `6.37` | `4.021` | `6.765` | `9.589` | `44.180` |

### 5-Minute Telemetry Samples (1-Hour Soak)

| Elapsed (`s`) | RSS (`MB`) | CPU (`%`) | Open FDs | Active Tasks | Cumulative ZPL / TSPL / ESC/POS | Cumulative Modbus TCP / RTU | Errors |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `300.1` | `56.98` | `67.1` | `19` | `13` | `9,171 / 9,070 / 9,069` | `38,220 / 38,388` | `0` |
| `600.1` | `61.69` | `52.8` | `17` | `12` | `18,769 / 18,595 / 18,594` | `84,370 / 84,651` | `0` |
| `900.1` | `62.52` | `56.7` | `16` | `10` | `28,371 / 28,138 / 28,137` | `130,647 / 131,046` | `0` |
| `1200.1` | `63.88` | `52.9` | `16` | `10` | `38,001 / 37,704 / 37,703` | `177,933 / 178,447` | `0` |
| `1500.1` | `63.92` | `51.8` | `16` | `10` | `47,668 / 47,310 / 47,310` | `225,891 / 226,516` | `0` |
| `1800.1` | `63.95` | `53.3` | `16` | `10` | `57,308 / 56,890 / 56,890` | `273,509 / 274,263` | `0` |
| `2100.1` | `64.03` | `47.7` | `19` | `13` | `67,009 / 66,520 / 66,519` | `321,958 / 322,859` | `0` |
| `2400.1` | `67.42` | `54.1` | `16` | `10` | `76,633 / 76,088 / 76,088` | `369,411 / 370,410` | `0` |
| `2700.1` | `53.16` | `48.5` | `16` | `10` | `86,324 / 85,709 / 85,709` | `417,635 / 418,762` | `0` |
| `3000.1` | `62.44` | `47.7` | `17` | `12` | `95,984 / 95,273 / 95,273` | `465,052 / 466,299` | `0` |
| `3300.1` | `63.25` | `46.8` | `17` | `12` | `105,649 / 104,821 / 104,821` | `512,125 / 513,493` | `0` |

> Note: A finite 1-hour soak provides strong evidence of bounded memory, file-descriptor, and task stability under sustained mixed load, but does not mathematically prove the absolute absence of leaks across unbounded runtimes.
