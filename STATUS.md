# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, stability audits, real-world research, CI verification results, and published releases.
>
> **Last updated:** 2026-12-07

---

## 1. Current State: Milestone 5 Completed on `main` (Published PyPI Baseline: `0.4.0rc1`)

> **Publication Gate:** Milestone 5 changes are verified and pushed to `origin/main`. No new Git tag, GitHub release, or PyPI publication has been created pending explicit maintainer approval. Current live PyPI release remains `virtrig==0.4.0rc1`.

| # | Milestone 5 Deliverable | Status | Reference |
| :--- | :--- | :--- | :--- |
| 1 | Phase 1: Deep stability audit, stress/soak/backpressure/fuzz benchmarks, and 4 surgical defect fixes (`STAB-1`–`STAB-4`) | **Completed & Verified** | `docs/audits/STABILITY_REPORT.md`, `tests/test_stability_and_stress.py` |
| 2 | Phase 2–3: 23 verified real-world GitHub issues across 7 ecosystems & proven solution mapping | **Completed** | `docs/research/REAL_WORLD_ISSUES.md`, `docs/research/VERIFIED_SOLUTIONS.md` |
| 3 | Phase 4: Real-world regression scenario library (8 YAML scenarios across 9 failure categories + independent-client suite) | **Completed & Verified** | `examples/regression_scenarios/`, `docs/REGRESSION_SCENARIOS.md`, `tests/test_real_world_regressions.py` |
| 4 | Phase 5: RFC 2217 feasibility evaluation (deferred core server; documented localhost-only `ser2net` + PTY composition & security boundaries) | **Evaluated & Documented** | `docs/research/VERIFIED_SOLUTIONS.md`, `docs/protocols/MODBUS_RTU_AND_SERIAL.md` |
| 5 | Phase 6: Authorized physical-device capture import (`import_tshark_json` / `virtrig import-trace`, zero new deps, bounded & redactable) | **Completed & Verified** | `src/virtrig/recording.py`, `src/virtrig/cli.py`, `docs/TRAFFIC_RECORDING_AND_REPLAY.md`, `tests/test_recording_and_replay.py` |
| 6 | Phase 7: Refreshed community contribution opportunities (obsolete tasks removed; 7 evidence-backed beginner/intermediate tasks) | **Completed** | `docs/CONTRIBUTION_OPPORTUNITIES.md` |

---

## 2. Verified Local Quality & Benchmark Summary (`main`)

- **Lint & Format:** `ruff check .` (`0` issues), `ruff format --check .` (`107` files clean).
- **Static Typing:** `mypy src tests examples scripts` (`0` issues across `65` source files).
- **Test Suite (Python 3.12.13, macOS arm64):** **85 / 85 passed** in `4.82s`.
- **Test Suite (Python 3.11.15, isolated venv, macOS arm64):** **85 / 85 passed** in `5.35s`.
- **Phase 1 Measured Reliability Benchmarks:**
  - Concurrency stress (40 simultaneous TCP clients, 1,500 real Modbus TCP + MT-SICS ops): `0.082 s` (`18,189 ops/s`), `0` errors.
  - 25× repeated start/stop soak: `0.192 s`, FD delta `0`, heap delta `+40.1 KiB`, `0` lingering asyncio tasks.
  - Backpressure isolation (stalled unread 10 ms `SIR` stream): sibling client latency `0.65 ms`, TCP `stop()` latency `0.28 ms`, PTY `stop()` latency `0.5 ms`.
  - Seeded framer fuzzing (1,000 random malformed streams across all 5 framers): `0` hangs, `0` crashes.
- **Dependencies & Security:** **0 new runtime dependencies** (remains 6 permissive packages: `pydantic`, `pydantic-core`, `annotated-types`, `typing-extensions`, `PyYAML`, `pymodbus`); `0` OSV vulnerabilities; `0` private paths/credentials.

---

## 3. Published Pre-Release Baseline (`v0.4.0-rc.1` / `virtrig==0.4.0rc1`)

- **GitHub Pre-Release:** `https://github.com/WIKKIwk/VirtRig/releases/tag/v0.4.0-rc.1` (Release ID `470243034`)
- **PyPI:** `https://pypi.org/project/virtrig/0.4.0rc1/` (Trusted Publishing Run `47511818287`)
- **Verified Checksums (PyPI == GitHub Release == Local Build):**
  - `virtrig-0.4.0rc1-py3-none-any.whl` (`83,262` bytes): `2cb2d254865ac903d8e159d2baaa56f845a3c03fd25843d1d65d3838b8cbe3e6`
  - `virtrig-0.4.0rc1.tar.gz` (`150,971` bytes): `b080ea7b3315fe1a80af421ce78d104e5f83b3e3aa744c99707dd694ad987b47`

---

## 4. Explicit Platform & Protocol Boundaries

- **Windows Virtual COM (`COMx`):** Explicitly unsupported (`UNSOLVED` without WHQL-signed kernel drivers). Use `modbus_rtu` over `tcp` or Linux/WSL containers on Windows.
- **Electrical RS-232/RS-485 Physics:** POSIX PTYs do not emulate baud-rate bit timing, parity errors, RTS/CTS/DTR control lines, bus collisions, or Modbus RTU `t3.5` silence windows.
- **RFC 2217:** Deferred from core (no stale `pyserial` runtime dependency); external `ser2net` on `127.0.0.1` + VirtRig PTY is documented as an unauthenticated, unencrypted localhost-only workaround.
- **Simulated-Device Recording vs. Physical-Device Capture:** `TrafficRecorder` records simulated-device `EventBus` traffic; physical hardware captures must be collected externally with explicit authorization (e.g., `tshark`) and imported via `virtrig import-trace`.
- **Redaction & Replay Boundaries:** `RedactionRule` is best-effort for configured patterns on recorded frames and event metadata strings; `protocol: replay` reproduces bounded exchanges and does not replace stateful protocol adapters for TLS, dynamic auth nonces, or arbitrary write-then-read state machines.
