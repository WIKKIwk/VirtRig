# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, stability benchmarks, real-world research, CI verification, and release readiness.
>
> **Last updated:** 2026-12-07

---

## 1. Current State: Milestone 6 Completed on `main` — `v0.5.0rc1` Prepared (Awaiting Release Approval)

> **Publication Gate:** `v0.5.0rc1` is prepared and verified on `origin/main`. **No `v0.5.0-rc.1` Git tag, no GitHub release, no PyPI publication, and no remote GitHub issues** have been created pending explicit maintainer approval. Current live PyPI release remains `virtrig==0.4.0rc1`.

| # | Milestone 6 Deliverable | Status | Reference |
| :--- | :--- | :--- | :--- |
| 1 | Extended stress ramp (`50/100/250/500` clients) + **genuine 60-minute continuous soak** (`3,286,620` ops, `0` errors) | **Completed & Verified** | `scripts/soak_benchmark.py`, `docs/audits/EXTENDED_STABILITY_REPORT.md` |
| 2 | Independent manufacturing batching/dosing integration example (zero VirtRig imports, retries, dedup, 6 business invariants) | **Completed & Tested** | `examples/manufacturing_batcher/`, `tests/test_manufacturing_batcher.py` |
| 3 | Community contribution audit & 7 ready-to-review local GitHub issue drafts (not opened remotely) | **Completed** | `docs/CONTRIBUTION_OPPORTUNITIES.md`, `docs/issues/` |
| 4 | Evidence-based language-independent Control API architecture proposal (`virtrig[api]`, `starlette`+`uvicorn`, localhost-only, OpenAPI 3.1) | **Proposed** | `docs/CONTROL_API_PROPOSAL.md`, `docs/decisions/ADR-0004-control-api-architecture.md` |
| 5 | `v0.5.0rc1` release preparation, clean wheel/sdist build tests, example verification & readiness report | **Prepared** | `docs/releases/v0.5.0-rc.1.md`, `docs/audits/RELEASE_READINESS_V0_5_0_RC1.md`, `CHANGELOG.md` |

---

## 2. Verified Quality & Extended Reliability Metrics (`0.5.0rc1` on `main`)

- **Lint, Format & Typing:** `ruff` clean (`125` files), `mypy` clean (`70` source files).
- **Test Suite:** **`87 / 87` passed** on Python `3.12.13` (`5.78s`) and Python `3.11.15` (`6.26s`).
- **Concurrency Ramp (Apple M4, 16 GiB RAM, macOS arm64, Python 3.12.13):**
  - `50` clients: `8,122 ops/s`, `p99=2.88 ms`, `0` errors, `fd_delta=0`
  - `100` clients: `11,066 ops/s`, `p99=4.73 ms`, `0` errors, `fd_delta=0`
  - `250` clients: `9,306 ops/s`, `p99=24.17 ms`, `0` errors, `fd_delta=0`
  - `500` clients: `10,522 ops/s`, `p99=27.32 ms`, `0` errors, `fd_delta=0`
- **60-Minute Continuous Multi-Device Soak (`3,600.34 s`):** `3,286,620` real ops (`912.9 ops/s`), `14,140` fault/RST/bad-CRC cycles, **`0` unexpected errors**, `p50=2.46 ms`, `p99=5.32 ms`, steady-state Python heap `8.66 -> 9.02 MiB`, live RSS end `43.1 MiB`, `fd_delta=0`, `lingering_tasks=0`.
- **Clean Packaging Verification (`0.5.0rc1`):** Both wheel (`Mode.STRICT` `pytest 9.2.0` + `pytest-asyncio 1.5.0`) and sdist (plain `pytest 9.2.0`) installed and passed outside the repository.
- **Dependencies & Security:** **0 new runtime dependencies** (6 permissive packages); `0` OSV vulnerabilities; `0` private paths/credentials.

---

## 3. Published PyPI Baseline (`v0.4.0-rc.1` / `virtrig==0.4.0rc1`)

- **GitHub Pre-Release:** `https://github.com/WIKKIwk/VirtRig/releases/tag/v0.4.0-rc.1`
- **PyPI:** `https://pypi.org/project/virtrig/0.4.0rc1/`
- **Checksums:** wheel `2cb2d254865ac903d8e159d2baaa56f845a3c03fd25843d1d65d3838b8cbe3e6`, sdist `b080ea7b3315fe1a80af421ce78d104e5f83b3e3aa744c99707dd694ad987b47`.

---

## 4. Explicit Platform & Operational Boundaries

- **Windows Virtual COM (`COMx`):** Explicitly unsupported (WHQL kernel driver signing constraint); use `modbus_rtu` over `tcp` or Linux/WSL.
- **Electrical RS-232/RS-485 & USB Hotplug:** Not emulated by POSIX PTYs.
- **RFC 2217:** Deferred from core; external localhost-only `ser2net` composition is documented with plaintext/no-auth warnings.
- **Control API (`virtrig[api]`):** Architecture proposal (`ADR-0004`) only; implementation awaits ADR acceptance.
- **Single-Process Scope:** Soak and 500-client benchmarks validate local integration-test reliability on Apple M4/macOS; not a distributed WAN load generator.
