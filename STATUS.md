# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, audit fixes, verified test & benchmark results, open limitations, and roadmap status.
>
> **Last updated:** 2026-12-05

---

## 1. Current Milestone: Milestone 2 — Industrial Protocol Integration (`v0.2.0`) — Complete

| # | Deliverable | Status | Location |
| :--- | :--- | :--- | :--- |
| 1 | Apache-2.0 license finalization & metadata | Done | `LICENSE`, `NOTICE`, `pyproject.toml`, `docs/adr/0001-licensing-evaluation.md` |
| 2 | PyPI package-name availability check (`virtrig`) | Done | Verified HTTP 404 on `https://pypi.org/pypi/virtrig/json` (available; **not** published) |
| 3 | Milestone 1 architecture/concurrency audit & 7 regression fixes | Done | `tests/test_audit_regressions.py` |
| 4 | Modbus TCP adapter (`modbus_tcp`) + `ModbusMbapFramer` | Done | `src/virtrig/protocols/modbus_tcp.py`, `docs/protocols/MODBUS_TCP.md`, `tests/test_modbus_tcp.py` |
| 5 | MT-SICS virtual weighing scale (`mt_sics`) | Done | `src/virtrig/protocols/mt_sics.py`, `docs/protocols/MT_SICS.md`, `tests/test_mt_sics.py` |
| 6 | Unified transport vs. protocol fault injection (`connection_refused`, `protocol_error`, layer tags) | Done | `src/virtrig/faults.py`, `src/virtrig/transport/tcp.py`, `docs/adr/0004-modbus-pymodbus-and-transport-refusal.md` |
| 7 | Extended declarative YAML scenarios (triggers, `wait_for_event`, assertions, strict validation) | Done | `src/virtrig/scenarios.py`, `examples/scenarios/weighing_line_scenario.yaml`, `tests/test_declarative_scenarios.py` |
| 8 | Reusable adapter contract test suite & contribution guide | Done | `src/virtrig/testing/adapter_suite.py`, `tests/test_adapter_contract.py`, `docs/PLUGIN_DEVELOPMENT.md` |
| 9 | Multi-device independent reference application (`Modbus TCP` + `MT-SICS` + `Generic TCP`) | Done | `examples/factory_station/`, `tests/test_reference_station.py` |
| 10 | Reproducible startup, memory & concurrency benchmarks | Done | `scripts/benchmark.py`, `docs/BENCHMARKS.md` |
| 11 | Updated open-source & protocol documentation | Done | `README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/protocols/` |

---

## 2. Milestone 1 Audit — Confirmed Defects & Fixes

1. **EventBus async subscriber cleanup & error isolation:** Added `EventBus.close()` invoked in `SimulationEngine.stop()` plus exception logging in `_consume_awaitable` (`test_regression_event_bus_async_subscriber_cleanup_and_error_isolation`).
2. **Transport `stop()` shutdown stall under active `timeout`/`delay` faults:** `AsyncioTcpTransport.stop()` now cancels active connection tasks before closing sockets (`test_regression_stop_cancels_sleeping_timeout_fault_promptly`).
3. **Concurrent write safety & continuous streaming teardown:** Added per-connection `asyncio.Lock` in `TcpClientConnection.send_bytes` and leak-free per-connection stream task management in `VirtualDevice` for MT-SICS `SIR` (`test_regression_sir_stream_task_cleaned_up_on_disconnect_and_stop`).
4. **True OS-level connection refusal vs. post-accept rejection:** Separated `connection_refused` (closes listening socket -> genuine `ConnectionRefusedError`, rebinds same port on recovery) from `unavailable` (listener stays open, rejects accepted connections -> `ConnectionResetError`/EOF + `connection.rejected`) (`test_regression_connection_refused_is_distinct_from_unavailable`).
5. **Protocol default framing resolution:** `DeviceConfig.framing` is now optional and defaults to `ProtocolAdapter.default_framing()` (`modbus_mbap` for Modbus TCP, `\r\n` for MT-SICS) (`test_regression_protocol_default_framing_when_omitted`).
6. **Fault trigger count history wiped on rule removal:** Preserved `_trigger_counts` across `remove_rule` and `clear_rules` so post-recovery assertions remain accurate (`test_regression_fault_trigger_count_preserved_after_removal`).
7. **Anchored `match_preview` regexes in scenarios:** Evaluated `match_preview` against `preview` and `hex` fields independently rather than concatenating them (`test_declarative_yaml_scenario_with_triggers_faults_and_assertions`).

---

## 3. Actual Verification Results

### Local Verified Platforms
- **macOS (`Darwin 27.3.0 arm64`) — Python `3.12.13`:**
  - `uv run pytest -v`: **50 passed, 0 failed**
  - `uv run ruff check .`: Passed (0 errors)
  - `uv run ruff format --check .`: Passed (all files formatted)
  - `uv run mypy src tests examples scripts`: Passed (`Success: no issues found in 52 source files`)
  - `uv run python scripts/audit_licenses.py`: Passed (all 6 runtime dependencies verified MIT / BSD / PSF-2.0, compatible with Apache-2.0)
  - `uv run python examples/factory_station/run_station.py`: Passed (verified genuine `ECONNREFUSED`, MT-SICS `ET`, abrupt TCP disconnect, retries, recovery, and automated assertions)
- **macOS (`Darwin 27.3.0 arm64`) — Python `3.11.15`:**
  - `pytest`: **50 passed, 0 failed** (`2.81s`)

### CI-Configured (Not Locally Executed)
- **Ubuntu Linux (`ubuntu-latest`)** × Python 3.11 / 3.12 / 3.13 — configured in `.github/workflows/ci.yml`, awaiting hosted CI execution.
- **Windows (`windows-latest`)** × Python 3.11 / 3.12 / 3.13 — configured in `.github/workflows/ci.yml`, awaiting hosted CI execution.
- **Python 3.13** — configured in `.github/workflows/ci.yml`, not locally installed.

### Benchmark Summary (`Darwin 27.3.0 arm64`, Python `3.12.13`, mixed Generic TCP + Modbus TCP + MT-SICS)
- **1 device:** Startup `10.21 ms`, RT `0.80 ms`, Shutdown `0.36 ms`, Peak PyAlloc `0.31 MiB`, RSS `38.11 MiB`
- **10 devices:** Startup `11.34 ms`, Concurrent All-RT `4.96 ms`, Shutdown `0.62 ms`, Peak PyAlloc `0.54 MiB`, RSS `38.53 MiB`
- **50 devices:** Startup `18.80 ms`, Concurrent All-RT `23.20 ms`, Shutdown `1.87 ms`, Peak PyAlloc `1.51 MiB`, RSS `40.25 MiB`
- **100 devices:** Startup `28.55 ms`, Concurrent All-RT `70.73 ms`, Shutdown `8.86 ms`, Peak PyAlloc `2.70 MiB`, RSS `42.61 MiB`

---

## 4. Remaining Limitations

1. **TCP-only transport:** Serial/PTY, UDP, and TLS transports are not yet implemented.
2. **Ephemeral port race during `connection_refused`:** Closing a listening socket frees the port until recovery; on a heavily loaded host an unrelated process could theoretically claim a freed ephemeral port before re-binding.
3. **Protocol subset boundaries:** Modbus RTU/ASCII, Modbus file/FIFO/MEI codes, and MT-SICS Level 2/3 vendor commands are intentionally unsupported and documented in `docs/protocols/`.
4. **No HTTP Control API yet:** Polyglot (non-Python) test runners can connect to VirtRig's TCP devices directly, but cannot yet toggle faults dynamically over HTTP without the Milestone 3 Control API.
5. **Cross-platform CI untested on Linux/Windows hosts locally:** Verified on macOS arm64 (Python 3.11 & 3.12); Windows socket `reuse_address` and Linux CI need hosted runner validation once pushed.

---

## 5. Recommended Milestone 3

1. Lightweight local HTTP/JSON Control & Event Stream API (`virtrig[api]`) for polyglot test suites.
2. Virtual Serial / PTY transport plugin (enabling Modbus RTU and serial MT-SICS).
3. Built-in `pytest11` fixture plugin entry point and JSONL wire trace export.
4. Hosted GitHub Actions verification across Linux, macOS, and Windows (Python 3.11–3.13) prior to any package publication.
