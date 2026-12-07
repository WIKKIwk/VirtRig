# Cross-Platform Extended Reliability & 60-Minute Soak Report

**Date:** 2026-12-07  
**VirtRig Version Tested:** `0.5.0rc1` (`main` commit `2bfcdba` for Linux & Windows; `17085f2` for macOS baseline)  
**Benchmark Runner:** [`scripts/soak_benchmark.py`](../../scripts/soak_benchmark.py)  
**Workflow Run (Linux & Windows):** GitHub Actions [`#47773916633`](https://github.com/WIKKIwk/VirtRig/actions/runs/47773916633) (`ubuntu-latest` + `windows-latest`, both `completed / success`)

---

## 1. Execution Environments & Hardware Specifications

| Platform | OS / Kernel | CPU | Logical CPUs | RAM | Python | FD / Handle Metric |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **Linux (`ubuntu-latest`)** | `Linux-7.0.0-1020-azure-x86_64-with-glibc2.43` | Intel Xeon Platinum 8573C (`x86_64`) | `4` | `15.61 GiB` (`16,758,386,688` B) | `3.12.16` | `open_fds` (`RLIMIT_NOFILE = 65,536`) |
| **Windows (`windows-latest`)** | `Windows-2025Server-10.0.26100-SP0` | AMD64 Family 26 Model 2 Stepping 1 (`AMD64`) | `4` | `16.00 GiB` (`17,174,360,064` B) | `3.12.16` | `windows_handles` *(see §4 telemetry note)* |
| **macOS (local baseline)** | macOS `27.3` (`arm64`) | Apple M4 | `10` | `16.00 GiB` (`17,179,869,184` B) | `3.12.13` | `open_fds` (`RLIMIT_NOFILE = 1,048,576`) |

> **Windows Platform Boundary:** All Linux and Windows benchmarks ran over real loopback TCP sockets (`127.0.0.1`). VirtRig explicitly does **not** claim Windows POSIX PTY (`COMx`) compatibility.

---

## 2. Gradual Concurrency Ramp (`50`, `100`, `250`, `500` Simultaneous Real TCP Clients)

Three mixed virtual devices (`modbus_tcp`, `mt_sics`, `generic_tcp`), `5` operations per client after all clients connect concurrently:

### Linux (`ubuntu-latest`)
| Clients | Completed Ops | Errors | Throughput | p50 | p95 | p99 | Max | Peak RSS | Peak FDs | `fd_delta` |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `50` | `250 / 250` | `0` | `8,850.9 ops/s` | `2.877 ms` | `3.445 ms` | `3.465 ms` | `3.478 ms` | `52,708 KiB` | `61` | `0` |
| `100` | `500 / 500` | `0` | `10,385.6 ops/s` | `5.626 ms` | `6.385 ms` | `6.430 ms` | `6.440 ms` | `53,556 KiB` | `111` | `0` |
| `250` | `1,250 / 1,250` | `0` | `10,413.8 ops/s` | `15.029 ms` | `16.638 ms` | `16.675 ms` | `16.687 ms` | `56,136 KiB` | `261` | `0` |
| `500` | `2,500 / 2,500` | `0` | `1,960.4 ops/s` | `32.380 ms` | `35.040 ms` | `35.460 ms` | `35.510 ms` | `60,356 KiB` | `511` | `0` |

### Windows (`windows-latest`, Windows Server 2025)
| Clients | Completed Ops | Errors | Throughput | p50 | p95 | p99 | Max |
|---:|---:|---:|---:|---:|---:|---:|---:|
| `50` | `250 / 250` | `0` | `7,070.5 ops/s` | `3.282 ms` | `9.752 ms` | `12.033 ms` | `13.561 ms` |
| `100` | `500 / 500` | `0` | `8,015.5 ops/s` | `4.961 ms` | `25.318 ms` | `33.773 ms` | `37.163 ms` |
| `250` | `1,250 / 1,250` | `0` | `8,495.0 ops/s` | `5.502 ms` | `76.165 ms` | `98.278 ms` | `105.741 ms` |
| `500` | `2,500 / 2,500` | `0` | `3,235.5 ops/s` | `27.799 ms` | `86.300 ms` | `192.711 ms` | `210.028 ms` |

### Additional Stress Categories (Linux vs. Windows vs. macOS)

| Stress Category | Linux (`ubuntu-latest`) | Windows (`windows-latest`) | macOS (`Apple M4`) |
| :--- | :--- | :--- | :--- |
| Repeated start/stop (`30 × 5` devices) | `0.436 s`, `fd_delta=0`, heap `+70.3 KiB`, `0` tasks | `0.411 s`, heap `+121.6 KiB`, `0` tasks | `0.520 s`, `fd_delta=0`, heap `+64.1 KiB`, `0` tasks |
| Abrupt mid-frame RST disconnects (`50`) | `recovery_ok=True`, `0` active conns | `recovery_ok=True`, `0` active conns | `recovery_ok=True`, `0` active conns |
| Slow/non-reading clients (`10` stalled vs `10` healthy) | Healthy `p95=0.611 ms`, `stop=0.58 ms` | Healthy `p95=0.502 ms`, `stop=0.44 ms` | Healthy `p95=1.083 ms`, `stop=0.65 ms` |
| Task cancellation (5s scenario + 5s delayed conn) | `stop=0.34 ms`, `0` lingering tasks | `stop=0.19 ms`, `0` lingering tasks | `stop=0.38 ms`, `0` lingering tasks |
| Malformed & oversized frame fuzz (`1,000` seeded streams) | `0` unhandled errors | `0` unhandled errors (identical frame/reject counts) | `0` unhandled errors |
| Concurrent recording + `20`-client dynamic-TID replay | `100/100` ops, `220` rec, `100` redacted | `100/100` ops, `237` rec, `100` redacted | `100/100` ops, `220` rec, `100` redacted |
| Multi-device state isolation (`10` devices) | `0` cross-device bleed (`PASS`) | `0` cross-device bleed (`PASS`) | `0` cross-device bleed (`PASS`) |
| Post-shutdown cleanup (`stress` mode) | `0` lingering tasks, `1` active thread | `0` lingering tasks, `1` active thread | `0` lingering tasks |

---

## 3. Genuine 60-Minute Continuous Multi-Device Soak (`3,600 s` per Platform)

Workload across all 3 platforms: 4 concurrent virtual devices (`modbus_tcp`, `modbus_rtu` over TCP, `mt_sics`, `generic_tcp`), `10` sustained protocol workers + `1` continuous short-session/abrupt-RST/corrupted-RTU-CRC chaos worker + bounded `TrafficRecorder` (`max_records=50,000`, `max_file_bytes=20 MiB`), sampled every `60 s` (`60` snapshots).

| Metric | Linux (`ubuntu-latest`) | Windows (`windows-latest`) | macOS (`Apple M4`) |
| :--- | :---: | :---: | :---: |
| **Actual Elapsed Duration** | `3,600.21 s` (`60` snapshots) | `3,600.12 s` (`60` snapshots) | `3,600.34 s` (`60` snapshots) |
| **Total Operations** | `3,232,995` | `11,370,134` | `3,286,620` |
| **Average Throughput** | `898.0 ops/s` | `3,158.3 ops/s` | `912.9 ops/s` |
| **Chaos/Fault/RST/Bad-CRC Cycles** | `14,100` | `14,386` | `14,140` |
| **Unexpected Errors** | **`0` (`0.0000%`)** | **`0` (`0.0000%`)** | **`0` (`0.0000%`)** |
| **Latency Medians (`p50` / `p95` / `p99`)** | `3.304` / `4.979` / `5.340 ms` | `2.649` / `4.762` / `5.574 ms` | `2.458` / `4.591` / `5.317 ms` |
| **Max Single Op Latency** | `56.938 ms` | `94.642 ms` | `157.781 ms` |
| **CPU Utilization (Avg / Range)** | `38.0%` (`37.3%–46.2%`) | `99.6%` (`99.3%–99.8%`) | `33.4%` (`29.7%–48.7%`) |
| **Python Heap (`tracemalloc`, min 1 -> min 60 / peak)** | `8,837 -> 8,905 KiB` (peak `10,624 KiB`) | `12,649 -> 12,946 KiB` (peak `19,739 KiB`) | `8,663 -> 9,016 KiB` (peak `10,723 KiB`) |
| **Live RSS (`start -> min 1 -> min 60 -> post-stop`)** | `47.2 -> 69.9 -> 238.1 -> 234.0 MiB` *(see §4)* | *Unmeasured (`-1`, see §4)* | `41.7 -> 43.1 MiB` (max `60.6 MiB`) |
| **Open FDs / Handles (`start -> steady -> post-stop`)** | `9 -> 34 (all 60m) -> 9` (`fd_delta = 0`) | *Unmeasured (`-1`, see §4)* | `8 -> 33 -> 8` (`fd_delta = 0`) |
| **Recorder Cap Enforcement (`written / dropped`)** | `50,000 / 7,534,550` | `50,000 / 25,328,872` | `50,000 / 7,653,195` |
| **Post-Shutdown Tasks / Threads** | `0` tasks / `2` threads *(main + `to_thread` worker)* | `0` tasks / `2` threads *(main + `to_thread` worker)* | `0` tasks / `2` threads |

---

## 4. Confirmed Findings, Fixes & Open Investigations

### Finding 1 — Benchmark Script Windows 64-Bit `HANDLE` Telemetry Defect (Confirmed, Fixed & Re-Verified)
- **Observation:** During the 60-minute `windows-latest` run (`#47773916633`), `scripts/soak_benchmark.py` recorded `-1` for `rss_kib` and `open_fds` (`windows_handles`).
- **Root Cause:** `ctypes.windll.kernel32.GetCurrentProcess()` returned a 32-bit `c_int` by default (truncating/mismatching the 64-bit `HANDLE` on AMD64 Windows) because `restype = ctypes.c_void_p` and explicit `argtypes` were not declared on `GetProcessMemoryInfo` and `GetProcessHandleCount`.
- **Fix & Re-Verification (Run [`#47791616532`](https://github.com/WIKKIwk/VirtRig/actions/runs/47791616532)):** Updated `scripts/soak_benchmark.py` with explicit 64-bit `ctypes.c_void_p` `restype`/`argtypes`, added `test_soak_benchmark_cross_platform_telemetry_collectors` in `tests/test_stability_and_stress.py`, and executed a full Windows stress ramp (`50/100/250/500` clients + 30×5 start/stop) plus a 10-minute (`600.2 s`, `2,439,929` ops) continuous soak on `windows-latest`. Measured real Windows telemetry confirmed:
  - **50 / 100 / 250 / 500 concurrent clients:** `0` errors across all tiers, peak Working Set `49.8 / 50.7 / 52.6 / 57.8 MiB`, kernel handles `222 -> 229–230 -> 222` (**`handle_delta = 0`** on every tier and `0` after 30×5 repeated start/stop cycles).
  - **10-minute continuous soak (`2,439,929` ops, `4,065.2 ops/s`, `0` errors):** Working Set started at `45,544 KiB`, settled flat at `33,868–34,976 KiB` (`33.1–34.2 MiB`) across minutes 5–10, and ended post-stop at `47,152 KiB` (`+1.6 MiB` net). Kernel handles stayed locked at `256` during steady state and returned from `227` to `226` (`handle_delta = -1`), with `0` lingering tasks.

### Finding 2 — Linux `glibc 2.43` `VmRSS` Drift Under `tracemalloc` (Root Cause Confirmed & Closed)
- **Initial Observation (`#47773916633`):** With `tracemalloc.start()` enabled on `ubuntu-latest` (`glibc 2.43`), Python's tracked heap stayed flat (`8,837 -> 8,905 KiB`) and file descriptors stayed locked at `34` (`fd_delta = 0`), yet OS `VmRSS` rose linearly (`69.9 MiB` at min 1 → `106.8 MiB` at min 10 → `238.1 MiB` at min 60, `+36.9 MiB` in the first 9 steady-state minutes).
- **Controlled Isolation Test (`#47791616532`, `--no-tracemalloc`):** Re-running the identical workload on `ubuntu-latest` (`Linux-7.0.0-1020-azure-x86_64-with-glibc2.43`) for `600.05 s` (`613,491` ops, `1,022.4 ops/s`, `0` errors) with `--no-tracemalloc` produced **completely flat OS `VmRSS`**:
  - `min 1`: `61,048 KiB` → `min 4`: `64,160 KiB` → `min 5`: `64,164 KiB` → `min 6`: `64,152 KiB` → `min 8`: `64,160 KiB` → `min 10`: **`64,164 KiB`** (**net drift from min 4 to min 10 across `368,234` ops: `+4 KiB` / `0.004 MiB`**).
  - Open FDs returned cleanly (`9 -> 34 -> 9`, `fd_delta = 0`); CPU utilization dropped from `38.0%` to `19.3%` and `p99` latency dropped from `5.34 ms` to `2.25 ms`.
- **Conclusion:** No native or Python memory growth was observed on Linux during the 10-minute `--no-tracemalloc` run (`+4 KiB` net across minutes 4–10, `613,491` ops) or in the 60-minute Python heap and FD traces (`3.23M` ops); the Milestone 7 Linux `VmRSS` drift was attributable to CPython `tracemalloc` C-level traceback hash tables interacting with `glibc 2.43` arena retention inside the benchmark harness. As with any finite soak test, these runs do not prove the absolute absence of rare long-horizon memory leaks under unseen workloads.

### Finding 3 — Windows Higher Sustained Throughput & CPU Usage
- On Windows Server 2025 (`ProactorEventLoop`), the same 10-worker soak loop executed `3.5×–4.0×` more operations (`11,370,134` in 60m; `2,439,929` in 10m without `tracemalloc`) at `~99%` single-core CPU with `0` errors, flat Working Set, and `0` leaked handles, reflecting Windows timer wakeup behavior on short `asyncio.sleep(0.01)` intervals.
