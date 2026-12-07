# Product Roadmap & MVP Scope

## 1. Milestone 1 — Core Platform & Generic TCP Vertical Slice (Completed)

- [x] Evidence-based market, competitor, pain-point, and protocol research (`docs/research/`).
- [x] Headless modular `asyncio` architecture, ADRs (`0001`–`0003`), and open-source foundations.
- [x] Generic TCP virtual device with 4 framing codecs, deterministic fault injection, CLI, Plugin SDK, and real-network integration tests.

---

## 2. Milestone 2 — Industrial Protocol Integration (Completed — `v0.2.0`)

- [x] Finalized **Apache-2.0** licensing (`LICENSE`, `NOTICE`, `pyproject.toml`, ADR-0001 Accepted).
- [x] Audited Milestone 1 and fixed 6 confirmed architectural/lifecycle/concurrency defects with regression coverage.
- [x] **Modbus TCP Virtual Device (`ModbusTcpAdapter`)** using `pymodbus` PDU codecs + `ModbusMbapFramer` (Coils, Discrete Inputs, Input/Holding Registers, FC `0x01`–`0x06`, `0x0F`, `0x10`, standard exceptions, unit IDs, read-only maps, dynamic state, independent `pymodbus` client tests).
- [x] **MT-SICS Virtual Weighing Scale (`MtSicsScaleAdapter`)** (Level 0 & Level 1 commands `I0`–`I4`, `S`, `SI`, `SIR` continuous streaming, `Z`, `ZI`, `T`, `TI`, `TA`, `TAC`, `@`, `ES`/`ET`/`EL`, precision, limits, gross/net/tare/zero).
- [x] **Unified Transport vs. Protocol Fault Injection** including true OS-level `connection_refused` (`ConnectionRefusedError`) vs. `unavailable`, plus `protocol_error` hooks.
- [x] **Extended Declarative YAML Scenarios** with `initial_states`, request-triggered hooks (`triggers`), `wait_for_event`, and built-in assertions.
- [x] **Community Adapter Contract Test Suite** (`verify_adapter_contract`), updated adapter guide, and protocol docs.
- [x] **Independent Multi-Device Reference Application** (`examples/factory_station/`) combining Modbus TCP, MT-SICS, and Generic TCP.
- [x] Reproducible startup/memory/100-device concurrency benchmarks (`scripts/benchmark.py`, `docs/BENCHMARKS.md`).

---

## 3. Milestone 3 — Public Release Readiness (Completed — `v0.3.0-rc.1`)

- [x] Built-in `pytest11` plugin (`virtrig_sync`, `virtrig_harness`, `virtrig_modbus_plc`, `virtrig_mt_sics_scale`) + `SyncSimulationHarness`.
- [x] Cross-platform CI matrix verified (Ubuntu/macOS/Windows × Python 3.11–3.13 + Docker smoke test).
- [x] Canonical Apache-2.0 license detection on GitHub, OSV security audit, wheel/sdist build verification, GitHub pre-release `v0.3.0-rc.1`, and PyPI publication (`virtrig==0.3.0rc1`).

---

## 4. Milestone 4 — Evidence-Driven Engineering & Proven Solution Integration (Completed — `v0.4.0-rc.1`)

- [x] Independent isolated PyPI `0.3.0rc1` acceptance testing (`docs/audits/PYPI_ACCEPTANCE_REPORT.md`) and remediation of all 3 discovered external-user defects (`pytest-asyncio` `Mode.STRICT` fixture compatibility, `virtrig init`, `virtrig --version`).
- [x] Evidence-based solution archaeology, live PyPI/OSV dependency audit, and explicit unsolved-problem boundaries (`docs/research/`, `docs/decisions/MILESTONE_4_DECISIONS.md`).
- [x] Typed multi-register Modbus mapping (`ABCD`/`CDAB`/`BADC`/`DCBA`) reusing `pymodbus` codecs with zero new dependencies.
- [x] Modbus RTU (`modbus_rtu` reusing `pymodbus.framer.FramerRTU`) over TCP (all platforms) and zero-dependency stdlib POSIX PTY transport (`pty`, Linux/macOS only).
- [x] Bounded JSON Lines (`.jsonl`) simulated-device traffic recording (`--record`), configurable regex/hex redaction (`--redact`), and bounded replay adapter (`protocol: replay`, including per-connection cursors and Modbus TCP Transaction ID echoing).
- [x] Published `v0.4.0-rc.1` (`virtrig==0.4.0rc1`) on GitHub and PyPI via Trusted Publishing OIDC, verified with 13/13 CI matrix and isolated PyPI acceptance suite.

---

## 5. Milestone 5 — Reliability & Real Developer Problems (Completed on `main`)

- [x] Deep stability audit with concurrency stress (`18,189 ops/s`), 25× start/stop soak (`0` FD leaks), backpressure isolation, abrupt RST recovery, and 1,000-stream framer fuzzing (`docs/audits/STABILITY_REPORT.md`, `tests/test_stability_and_stress.py`).
- [x] Fixed 4 confirmed stability defects (`state.reset()` re-initialization in Modbus & MT-SICS adapters, `DelimiterFramer` `max_frame_bytes` enforcement on delimiterless streams, `ScenarioEngine` `match_hex` beyond 64 bytes).
- [x] Verified real-world issue research (23 real GitHub issues across 7 ecosystems in `docs/research/REAL_WORLD_ISSUES.md`) and proven solution / RFC 2217 / physical capture feasibility evaluations (`docs/research/VERIFIED_SOLUTIONS.md`).
- [x] Real-world regression scenario library: 8 declarative YAML scenarios (`examples/regression_scenarios/`), `docs/REGRESSION_SCENARIOS.md`, and independent-client suite (`tests/test_real_world_regressions.py`).
- [x] Zero-dependency authorized `tshark -T json` capture importer (`import_tshark_json` / `virtrig import-trace`) with resource caps and redaction.
- [x] Refreshed community `docs/CONTRIBUTION_OPPORTUNITIES.md` removing obsolete items and detailing 7 evidence-backed beginner/intermediate tasks.

---

## 6. Milestone 6 — Production Reliability & Community Adoption (Completed on `main` — `v0.5.0rc1` Prepared)

- [x] Extended stress ramp (`50/100/250/500` clients) + **genuine 60-minute continuous soak** (`3,286,620` ops, `0` errors, `fd_delta=0`, flat steady-state heap) in `scripts/soak_benchmark.py` and `docs/audits/EXTENDED_STABILITY_REPORT.md`.
- [x] Independent manufacturing batching & dosing integration example (`examples/manufacturing_batcher/`, zero VirtRig imports, retries, commit-drop duplicate prevention, 6 business invariants).
- [x] Community contribution audit & 7 ready-to-review local GitHub issue drafts (`docs/issues/`).
- [x] Evidence-based language-independent Control API architecture proposal (`docs/CONTROL_API_PROPOSAL.md`, `ADR-0004`) for optional `virtrig[api]` (`starlette` + `uvicorn`, localhost-only, OpenAPI 3.1, bounded SSE).
- [x] Prepared `v0.5.0rc1` release notes, clean wheel/sdist build checks, and `docs/audits/RELEASE_READINESS_V0_5_0_RC1.md` (awaiting explicit release approval).

---

## 7. Milestone 7 — Control API Implementation & Stable Release (Next Recommended)

- [ ] Publish `v0.5.0-rc.1` (and subsequent stable `v0.5.0`) upon explicit maintainer approval.
- [ ] Implement optional `virtrig[api]` Control API per accepted `ADR-0004` with polyglot client smoke tests (curl / Go / Node.js).
- [ ] Review & selectively publish approved community GitHub issues from `docs/issues/`.
