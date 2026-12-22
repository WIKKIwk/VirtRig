# Controlled Performance Investigation & M37 Stress Qualification (M35 vs. M36 vs. M37)

- **Date:** 2026-12-22
- **Host & Runtime:** macOS Apple Silicon (`darwin arm64`), CPython `3.12.13`, identical locked dependency environment (`uv.lock`)
- **Compared Revisions:**
  - **M35:** `7c49f103ba02871c39395b154d2d9e4e1f34cb10`
  - **M36:** `42d8155ee81f569f7e115eb8c9ad622b3630a6e0`
  - **M37:** `a5a9bba61dc3d57c73ff548c95c87c6c5cf81d80` (20s compare + 1-hour mixed-protocol soak)

---

## 1. Executive Conclusion

The previously observed single-run throughput difference between Milestone 35 (`464.65 ops/s`) and Milestone 36 (`348.46 ops/s`, ~25%) is **NOT a code regression**.

1. **Source Diff Audit (`7c49f10..42d8155 -- src/ pyproject.toml uv.lock`):** Only 4 files in `src/` changed (`+22 / -8` lines: `formats=["PNG"]` on `PIL.Image.open`, ZPL `~HS` status flags, and `testing.py`), none of which execute in the hot `compare` rendering loop; `pyproject.toml` and `uv.lock` were identical.
2. **Controlled 10× Alternating A/B Benchmark (`n=10` pairs = `20` trials):** Median aggregate throughput was **`409.11 ops/s`** (M35, 95% CI `[356.44, 427.04]`) vs. **`401.43 ops/s`** (M36, 95% CI `[340.97, 432.18]`), a **`-1.88%`** median difference with completely overlapping 95% confidence intervals and virtually identical CPU cost per operation (**`2.801` vs. `2.817 ms/op`**).
3. **Controlled 60-Second Sustained Runs:** M36 achieved **`448.38 ops/s`** (`2.6905 ms/op`) vs. M35 **`392.93 ops/s`** (`2.9831 ms/op`) — M36 was **`+14.1%` faster** during the 60s window.
4. **M37 Confirmation:** M37 `compare` (20s) achieved **`502.19 ops/s`** (`10,362` ops, `0` errors), and the **genuine 1-hour (`3,600.663 s`) mixed-protocol soak** completed **`1,510,703` ops** (`419.56 ops/s`, `0` errors, `23/23` fault/recovery & isolation cycles, peak RSS **`63.55 MB`**, `fd_delta = 0`, `task_delta = 0`), matching and slightly outperforming M35's 1-hour soak (`1,508,509` ops, `418.96 ops/s`, peak RSS `66.69 MB`).
5. **Root Cause of Prior 25% Gap:** Normal macOS host scheduling and thermal variance (`stdev = 49.3–63.8 ops/s`, single 10s trials ranging `269.90–488.29 ops/s` on identical code).

---

## 2. Controlled A/B Methodology

- Two clean isolated Git worktrees (`/tmp/wt-m35` at `7c49f10`, `/tmp/wt-m36` at `42d8155`).
- Identical CPython `3.12.13` interpreter and locked dependencies, swapping only `PYTHONPATH` to `<worktree>/src` and verifying `virtrig.__file__` on every trial.
- Identical benchmark driver (`scripts/mixed_protocol_soak.py --mode compare`, seed `42`, ZPL II + TSPL2 + ESC/POS + Modbus TCP + Modbus RTU-over-TCP concurrency).
- **10 alternating pairs** (`Pair 1: M35->M36`, `Pair 2: M36->M35`, ..., `Pair 10: M36->M35`) to eliminate drift/thermal ordering bias; each trial executed a `2 s` warm-up, `10 s` measured window, and `2 s` cooldown.
- Followed by **`60 s` sustained runs** (`5 s` warm-up, `5 s` cooldown) on both revisions.
- No concurrent builds, tests, or unrelated heavy workloads ran during measurement.

---

## 3. Summary Comparison: M35 vs. M36 (10× Alternating A/B & 60s Sustained)

### 3.1 10× Alternating A/B Summary (`n = 10` per revision)

| Metric | M35 (`7c49f10`) Median | M35 Mean ± SD (95% CI) | M36 (`42d8155`) Median | M36 Mean ± SD (95% CI) | Delta (Median) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Aggregate Throughput (`ops/s`)** | **409.11** | `391.74 ± 49.35` (`[356.44, 427.04]`) | **401.43** | `386.58 ± 63.76` (`[340.97, 432.18]`) | `-1.88%` (CI overlap) |
| **CPU Time / Op (`ms/op`)** | **2.801** | `2.910 ± 0.338` (`[2.668, 3.151]`) | **2.817** | `2.962 ± 0.419` (`[2.662, 3.262]`) | `+0.57%` (CI overlap) |
| **ZPL Throughput (`ops/s`)** | `77.70` | `74.34 ± 9.94` (`[67.24, 81.45]`) | `75.91` | `72.92 ± 12.09` (`[64.27, 81.57]`) | `-2.30%` |
| **TSPL Throughput (`ops/s`)** | `77.65` | `74.32 ± 9.92` (`[67.22, 81.41]`) | `75.91` | `72.90 ± 12.10` (`[64.25, 81.55]`) | `-2.24%` |
| **ESC/POS Throughput (`ops/s`)** | `77.60` | `74.30 ± 9.92` (`[67.20, 81.40]`) | `75.86` | `72.89 ± 12.09` (`[64.24, 81.54]`) | `-2.24%` |
| **Modbus TCP (`ops/s`)** | `86.13` | `83.75 ± 9.92` (`[76.66, 90.85]`) | `85.77` | `83.25 ± 13.85` (`[73.34, 93.16]`) | `-0.42%` |
| **Modbus RTU (`ops/s`)** | `87.36` | `85.03 ± 10.03` (`[77.86, 92.20]`) | `87.13` | `84.61 ± 14.00` (`[74.60, 94.62]`) | `-0.26%` |
| **ZPL Latency `p50 / p95 / p99` (`ms`)** | `4.299 / 8.771 / 11.718` | `4.137 / 9.116 / 13.040` | `4.511 / 8.814 / 12.239` | `4.470 / 9.882 / 13.986` | Noise-bound |
| **Peak RSS (`MB`)** | `69.24` | `68.67 ± 2.77` (`[66.69, 70.66]`) | `69.65` | `69.15 ± 2.58` (`[67.31, 70.99]`) | `+0.41 MB` |
| **Errors / Max FD Delta / Max Task Delta** | `0 / 0 / 0` | `0 / 0 / 0` | `0 / 0 / 0` | `0 / 0 / 0` | Identical |

### 3.2 60-Second Sustained Runs & M37 Compare

| Run | Duration | Total Ops | Aggregate (`ops/s`) | ZPL / TSPL / ESC-POS (`ops/s`) | Modbus TCP / RTU (`ops/s`) | CPU Time / Op | Peak / End RSS (`MB`) | Errors / FDΔ / TaskΔ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **M35 Sustained (`7c49f10`)** | `60.632 s` | `23,824` | `392.93` | `73.81 / 73.79 / 73.79` | `84.97 / 86.57` | `2.9831 ms` | `71.88 / 71.58` | `0 / 0 / 0` |
| **M36 Sustained (`42d8155`)** | `60.636 s` | `27,188` | **`448.38`** | `84.36 / 84.34 / 84.34` | `96.86 / 98.49` | `2.6905 ms` | `71.39 / 71.39` | `0 / 0 / 0` |
| **M37 Compare (`a928b52`)** | `20.633 s` | `10,362` | **`502.19`** | `94.22 / 94.22 / 94.17` | `108.76 / 110.84` | *(avg CPU 121.5%)* | `70.98 / 70.98` | `0 / 0 / 0` |

---

## 4. Raw 20 Alternating A/B Trial Measurements

| Trial | Pair | Revision | Aggregate (`ops/s`) | ZPL (`ops/s`) | ZPL `p50` (`ms`) | ZPL `p95` (`ms`) | ZPL `p99` (`ms`) | CPU (`ms/op`) | Peak RSS (`MB`) | Errors |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | Pair 1 | M35 | 451.72 | 86.24 | 3.547 | 6.877 | 10.713 | 2.554 | 74.45 | 0 |
| 2 | Pair 1 | M36 | 417.29 | 80.13 | 4.456 | 7.918 | 10.615 | 2.739 | 74.42 | 0 |
| 3 | Pair 2 | M36 | 438.69 | 83.90 | 4.052 | 7.506 | 10.173 | 2.637 | 69.41 | 0 |
| 4 | Pair 2 | M35 | 411.26 | 78.75 | 4.200 | 8.705 | 17.416 | 2.731 | 66.20 | 0 |
| 5 | Pair 3 | M35 | 409.92 | 79.39 | 4.397 | 8.837 | 10.993 | 2.809 | 66.91 | 0 |
| 6 | Pair 3 | M36 | 392.04 | 74.48 | 3.844 | 8.695 | 14.886 | 2.846 | 66.86 | 0 |
| 7 | Pair 4 | M36 | 269.90 | 49.75 | 7.196 | 17.166 | 26.272 | 3.837 | 66.83 | 0 |
| 8 | Pair 4 | M35 | 426.03 | 82.72 | 3.788 | 7.559 | 9.342 | 2.710 | 69.53 | 0 |
| 9 | Pair 5 | M35 | 382.80 | 72.47 | 4.435 | 9.523 | 12.443 | 2.919 | 68.95 | 0 |
| 10 | Pair 5 | M36 | 410.82 | 77.33 | 4.802 | 9.301 | 12.400 | 2.788 | 70.31 | 0 |
| 11 | Pair 6 | M36 | 488.29 | 89.81 | 4.116 | 7.339 | 9.266 | 2.442 | 70.05 | 0 |
| 12 | Pair 6 | M35 | 408.30 | 76.64 | 4.441 | 9.822 | 13.320 | 2.793 | 70.09 | 0 |
| 13 | Pair 7 | M35 | 432.91 | 80.84 | 3.610 | 7.810 | 10.750 | 2.648 | 69.62 | 0 |
| 14 | Pair 7 | M36 | 412.48 | 77.53 | 4.565 | 8.933 | 12.079 | 2.748 | 68.58 | 0 |
| 15 | Pair 8 | M36 | 343.83 | 64.37 | 1.549 | 6.682 | 9.427 | 3.193 | 69.89 | 0 |
| 16 | Pair 8 | M35 | 285.17 | 53.16 | 6.633 | 15.028 | 23.016 | 3.709 | 64.86 | 0 |
| 17 | Pair 9 | M35 | 342.96 | 64.10 | 4.847 | 10.543 | 12.685 | 3.196 | 66.12 | 0 |
| 18 | Pair 9 | M36 | 310.22 | 58.59 | 5.450 | 15.621 | 20.280 | 3.458 | 65.00 | 0 |
| 19 | Pair 10 | M36 | 382.23 | 73.33 | 4.667 | 9.658 | 14.462 | 2.934 | 70.16 | 0 |
| 20 | Pair 10 | M35 | 366.31 | 69.12 | 1.474 | 6.460 | 9.724 | 3.028 | 70.00 | 0 |

---

## 5. Genuine 1-Hour Mixed-Protocol Stress Test (Milestone 37)

Executed undisturbed (`2026-12-22T07:30:48.857Z` to `08:30:49.525Z`, `duration = 3,600.663 s`) via:

```bash
uv run --no-sync python scripts/mixed_protocol_soak.py --mode soak --duration 3600 --sample-interval 300
```

| Metric | M35 1-Hour Soak (`7c49f10`) | M37 1-Hour Soak (`a5a9bba`) |
| :--- | :---: | :---: |
| **Duration** | `3,600.639 s` | `3,600.663 s` |
| **Total Operations** | `1,508,509` | **`1,510,703`** |
| **Aggregate Throughput** | `418.96 ops/s` | **`419.56 ops/s`** |
| **ZPL II / TSPL2 / ESC/POS Ops** | `115,969 / 114,757 / 114,757` | `116,151 / 114,913 / 114,913` |
| **Modbus TCP / Modbus RTU / Status Queries** | `569,341 / 570,693 / 22,992` | `570,120 / 571,578 / 23,028` |
| **ZPL Latency `p50 / p95 / p99` (`ms`)** | `0.382 / 0.594 / 1.186` | `0.366 / 0.565 / 1.222` |
| **TSPL Latency `p50 / p95 / p99` (`ms`)** | `0.349 / 0.586 / 0.692` | `0.339 / 0.559 / 0.656` |
| **ESC/POS Latency `p50 / p95 / p99` (`ms`)** | `0.385 / 0.548 / 0.642` | `0.374 / 0.533 / 0.620` |
| **Modbus TCP `p50 / p95 / p99` (`ms`)** | `0.219 / 0.525 / 3.457` | `0.216 / 0.527 / 3.474` |
| **Modbus RTU `p50 / p95 / p99` (`ms`)** | `0.214 / 0.502 / 3.495` | `0.210 / 0.503 / 3.540` |
| **Fault / Recovery & Isolation Cycles** | `23 / 23` | **`23 / 23`** |
| **Errors** | `0` | **`0`** |
| **RSS Start / Peak / End (`MB`)** | `43.86 / 66.69 / 64.41` | **`44.08 / 63.55 / 62.23`** |
| **Avg CPU Utilization** | `49.01%` | **`47.01%`** |
| **FD Delta (`before -> peak -> after`)** | `0` | **`0`** (`7 -> 18 -> 7`) |
| **Asyncio Task Delta (`before -> after`)** | `0` | **`0`** (`1 -> 1`) |

### 5-Minute Steady-State Progression (M37 1-Hour Soak)

| Elapsed (`s`) | RSS (`MB`) | CPU (`%`) | Open FDs | Active Tasks | Cumulative Errors |
| :---: | :---: | :---: | :---: | :---: | :---: |
| `300.0` | `59.50` | `49.7` | `16` | `10` | `0` |
| `600.0` | `63.55` | `47.0` | `17` | `12` | `0` |
| `900.0` | `63.44` | `47.5` | `16` | `10` | `0` |
| `1200.0` | `63.44` | `46.7` | `16` | `10` | `0` |
| `1500.0` | `63.48` | `46.5` | `16` | `10` | `0` |
| `1800.0` | `63.53` | `46.8` | `16` | `10` | `0` |
| `2100.0` | `63.38` | `46.8` | `18` | `13` | `0` |
| `2400.0` | `62.00` | `46.6` | `16` | `10` | `0` |
| `2700.0` | `62.08` | `46.6` | `16` | `10` | `0` |
| `3000.1` | `62.14` | `46.4` | `16` | `10` | `0` |
| `3300.1` | `62.20` | `46.5` | `16` | `10` | `0` |
| `3600.7` (end) | `62.23` | `47.0` | `7` | `1` | `0` |

Steady-state RSS remained strictly bounded (`62.00–63.55 MB`) from minute 10 through minute 60, with `fd_delta = 0` and `task_delta = 0` after clean shutdown. (Finite soak tests cannot mathematically prove the absolute absence of leaks across arbitrary unbounded workloads, but confirm zero observable growth across 1.51 million continuous operations.)
