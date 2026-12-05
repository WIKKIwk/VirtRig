# VirtRig Benchmarks

## Benchmark Conditions

- **Script:** [`scripts/benchmark.py`](../scripts/benchmark.py) (`uv run python scripts/benchmark.py`)
- **Environment:** Python `3.12.13` on `Darwin 27.3.0 (arm64)` (macOS Apple Silicon, local loopback `127.0.0.1`)
- **Workload:** Equal mix of real-socket virtual devices:
  - `generic_tcp` (delimiter framing, `PING` -> `PONG`)
  - `modbus_tcp` (MBAP framing + PyModbus PDU codec, FC `0x03` Read Holding Register)
  - `mt_sics` (CRLF framing, `S` stable weight query)
- **Measurement method:**
  - `Startup (ms)`: `SimulationEngine(cfg)` + `await engine.start()` binding real OS TCP sockets (`port: 0`).
  - `All-Device RT (ms)`: Concurrent real TCP connect, request, response verification, and close across all `N` devices simultaneously (`asyncio.gather`).
  - `Shutdown (ms)`: `await engine.stop()` tearing down all listeners, sockets, and tasks.
  - `Peak PyAlloc (MiB)`: Peak Python heap delta via `tracemalloc.get_traced_memory()`.
  - `Max RSS (MiB)`: Process high-water resident set size via `resource.getrusage(RUSAGE_SELF).ru_maxrss`.

## Measured Results (2026-12-05)

| Concurrent Devices | Startup (ms) | All-Device Concurrent RT (ms) | Shutdown (ms) | Peak PyAlloc (MiB) | Max RSS (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 10.21 | 0.80 | 0.36 | 0.31 | 38.11 |
| 10 | 11.34 | 4.96 | 0.62 | 0.54 | 38.53 |
| 50 | 18.80 | 23.20 | 1.87 | 1.51 | 40.25 |
| 100 | 28.55 | 70.73 | 8.86 | 2.70 | 42.61 |

## Key Takeaways

- Spinning up **100 concurrent mixed-protocol virtual devices** over real OS TCP sockets takes **~28.6 ms** and **~2.7 MiB** of Python heap (~27 KiB per device).
- These measurements empirically validate ADR-0002: pure Python 3.11+ `asyncio` easily handles multi-device hardware integration testing workloads without native extensions.
