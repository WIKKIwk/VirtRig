# VirtRig Extended Stability & 60-Minute Soak Benchmark Report (Milestone 6)

**Test Date:** 2026-12-07  
**Baseline Tested:** `virtrig` `main` (`17085f2`, post-Milestone 5 `STAB-1`–`STAB-4` fixes)  
**Benchmark Harness:** `scripts/soak_benchmark.py`

---

## 1. Hardware Specifications & Benchmark Conditions

| Parameter | Measured Value |
| :--- | :--- |
| **OS** | `macOS-27.3-arm64-arm-64bit` |
| **CPU** | `Apple M4` (`10` logical cores, `arm64`) |
| **System RAM** | `16 GiB` (`17,179,869,184` bytes) |
| **Python Runtime** | `CPython 3.12.13` (`pymodbus==3.16.3`, `pydantic==2.14.4`, `PyYAML==6.0.4`) |
| **File Descriptor Limit (`RLIMIT_NOFILE`)** | `soft=1,048,576`, `hard=9,223,372,036,854,775,807` |
| **Network Transport** | Real OS IPv4 loopback (`127.0.0.1`, ephemeral ports) |
| **RSS Measurement** | Live process RSS via `ps -o rss= -p <pid>` (not peak-only `ru_maxrss`) |
| **Python Heap Measurement** | `tracemalloc.get_traced_memory()` |

> **Honest scope statement:** These results verify single-process local loopback stability on macOS arm64 for integration-testing workloads (up to 500 concurrent local clients and 60 continuous minutes at `~913 ops/s`). They do **not** claim multi-node distributed scalability, WAN/kernel-driver behavior, or Windows/Linux identical latency distributions.

---

## 2. Gradual Concurrency Ramp (50 -> 100 -> 250 -> 500 Simultaneous Clients)

Each level holds all `N` real TCP clients connected simultaneously across 3 heterogeneous virtual devices (`modbus_tcp`, `mt_sics`, `generic_tcp`), executing 5 sequential request/response exchanges per client (`5 × N` total real TCP operations):

| Concurrent Clients | Total Ops | Errors | Elapsed (s) | Throughput (ops/s) | CPU (%) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Live RSS Peak (KiB) | Open FDs Peak | Post-Stop FD Delta |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **50** | 250 | **0** | 0.031 | `8,122.4` | 77.0% | 2.132 | 2.792 | 2.880 | 2.892 | 44,192 | 21 | **0** |
| **100** | 500 | **0** | 0.045 | `11,066.2` | 82.4% | 4.031 | 4.679 | 4.730 | 4.784 | 45,168 | 110 | **0** |
| **250** | 1,250 | **0** | 0.134 | `9,305.5` | 92.6% | 13.185 | 23.788 | 24.167 | 24.180 | 48,288 | 260 | **0** |
| **500** | 2,500 | **0** | 0.238 | `10,522.4` | 76.7% | 21.858 | 27.250 | 27.324 | 27.415 | 53,264 | 510 | **0** |

---

## 3. Targeted Stress Categories

| Category | Workload | Measured Result | Verdict |
| :--- | :--- | :--- | :--- |
| **Repeated Startup & Shutdown** | `30` full cycles × `5` mixed devices (`2× modbus_tcp`, `modbus_rtu`, `mt_sics`, `generic_tcp`) + live TCP exchange per cycle | `0.520 s` total, `fd_delta=0`, `py_heap_delta=+64.1 KiB` (peak `1,161.6 KiB`), `lingering_tasks=0` | **PASS** |
| **Unexpected Client Disconnections** | `50` abrupt mid-frame `RST` (`transport.abort()` after truncated 4-byte MBAP header) followed by clean `AsyncModbusTcpClient` read | `recovery_ok=True`, `active_connections_after_cleanup=0` | **PASS** |
| **Slow & Non-Reading Clients (Backpressure)** | `10` stalled clients start `10 ms` `SIR` continuous streaming and never read; `10` healthy sibling clients query `S` | Healthy sibling `p95=1.083 ms`; `engine.stop()` latency **`0.65 ms`** | **PASS** |
| **Task Cancellation** | Cancel active `ScenarioEngine` (`5 s` wait) + stop active `5 s`-delayed TCP connection mid-flight | Scenario cancelled cleanly; delayed connection `stop()` **`0.38 ms`**; `lingering_tasks=0` | **PASS** |
| **Malformed & Oversized Frames** | `1,000` seeded random streams (`0..320` bytes) across all 5 framers (`delimiter`, `length_prefix`, `fixed_length`, `modbus_mbap`, `modbus_rtu`) | `0` hangs, `0` unhandled exceptions | **PASS** |
| **Concurrent Recording & Replay** | `20` concurrent `AsyncModbusTcpClient` workers querying `ReplayProtocolAdapter(cursor_scope="per_connection", modbus_mbap_echo_tid=True)` while `TrafficRecorder` records & redacts (`max_records=500`) | `100/100` replay ops passed; `220` events recorded, `100` redacted, `0` errors | **PASS** |
| **Multi-Device State Isolation** | `10` concurrent devices (`5× modbus_tcp` + `5× mt_sics`) undergoing simultaneous independent writes & reads | `0` cross-device state bleed | **PASS** |

---

## 4. Continuous 60-Minute Multi-Device Soak Test

### Workload Composition
- **4 virtual devices running continuously:** `modbus_tcp` (4 persistent async workers writing & reading distinct registers), `modbus_rtu` over TCP (3 persistent RTU workers), `mt_sics` scale (3 persistent TCP workers), and `generic_tcp` + churn/chaos worker continuously executing short-lived TCP sessions, abrupt mid-frame `RST` disconnects, and corrupted-CRC Modbus RTU frames every `250 ms`.
- **Bounded `TrafficRecorder` attached throughout:** `max_records=50,000`, `max_file_bytes=20 MiB`.

### Aggregate 60-Minute Summary

| Metric | Measured Result |
| :--- | :--- |
| **Actual Continuous Duration** | **`3,600.34 s` (`60.01` minutes, 60 × 60s snapshots)** |
| **Total Protocol Operations** | **`3,286,620`** |
| **Average Sustained Throughput** | **`912.9 ops/s`** |
| **Fault / Churn / Bad-CRC / RST Chaos Cycles** | **`14,140`** |
| **Unexpected Errors** | **`0` (`0.0000%` error rate)** |
| **Median Latency (`p50` across 60 windows)** | `2.458 ms` (range `1.947–3.170 ms`) |
| **Tail Latency (`p95` / `p99` median across 60 windows)** | `4.591 ms` / `5.317 ms` (`p99` range `5.075–15.874 ms`, max single op `157.781 ms`) |
| **Average CPU Utilization** | `33.4%` of 1 core (range `29.7%–48.7%`) |
| **Live RSS During Soak (Min / Max / Min-60)** | `41,664 KiB` / `60,624 KiB` / `43,056 KiB` (OS reclaimed transient pages; no monotonic climb) |
| **Python Heap (`tracemalloc`) Steady State (Min-1 -> Min-60)** | `8,663.4 KiB` -> `9,015.7 KiB` (peak `10,722.8 KiB`; steady plateau once `EventBus` reached `max_history=10,000`) |
| **Open File Descriptors (Start / Active / End / Delta)** | `8` / `33` steady / `8` / **`0` delta** |
| **Lingering Asyncio Tasks Post-Stop** | **`0`** |
| **`TrafficRecorder` Bound Enforcement** | `50,000` written, `7,653,195` dropped cleanly after limit (zero crash/leak) |

### Selected Minute-by-Minute Trajectory (60-Minute Soak)

| Elapsed | Cumulative Ops | Window Ops/s | p99 (ms) | CPU (%) | Live RSS (KiB) | Py Heap (KiB) | Open FDs | Errors |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `60.0 s` | 47,674 | 794.4 | 15.874 | 48.7% | 41,904 | 8,663.4 | 33 | 0 |
| `300.1 s` | 268,195 | 919.9 | 5.309 | 32.1% | 53,760 | 8,962.4 | 33 | 0 |
| `600.2 s` | 543,150 | 911.0 | 5.217 | 33.8% | 53,824 | 8,923.7 | 33 | 0 |
| `1,200.4 s` | 1,092,912 | 908.3 | 5.356 | 33.8% | 49,568 | 8,985.5 | 33 | 0 |
| `1,800.7 s` | 1,640,684 | 914.8 | 5.165 | 33.7% | 49,808 | 8,956.2 | 33 | 0 |
| `2,400.9 s` | 2,186,621 | 907.0 | 5.131 | 34.2% | 60,384 | 8,873.1 | 33 | 0 |
| `3,001.2 s` | 2,732,412 | 911.8 | 5.388 | 33.8% | 50,272 | 8,935.5 | 33 | 0 |
| `3,600.0 s` | **3,286,605** | **930.4** | **5.329** | **31.3%** | **43,056** | **9,015.7** | **33** | **0** |

---

## 5. Confirmed Defects During Extended Testing

- **New defects discovered during the 50–500 client ramp and 60-minute continuous soak:** **None (`0` errors, `0` FD leaks, `0` task leaks, flat steady-state Python heap).**
- **Note on post-stop heap observation (`8,644.9 KiB` while `SimulationHarness` remains in scope):** `EventBus._history` intentionally retains its bounded `deque(maxlen=10_000)` (`~8.5 MiB` when full) after `stop()` so test assertions can inspect events post-teardown; freeing the harness releases the deque immediately. Long-running CLI daemon users who do not inspect in-memory history can rely on the hard `10,000`-event cap to bound memory permanently at `~9 MiB`.
- **Previously confirmed defects fixed in the `v0.5.0rc1` cycle (Milestone 5 -> 6):** `STAB-1` (Modbus `state.reset()`), `STAB-2` (MT-SICS `state.reset()`), `STAB-3` (`DelimiterFramer` oversized delimiterless stream rejection), and `STAB-4` (`ScenarioEngine` `match_hex` beyond 64 bytes), all locked down in `tests/test_stability_and_stress.py`.
