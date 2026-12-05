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

## 4. Milestone 4 — Evidence-Driven Engineering & Proven Solution Integration (Completed Locally on `main`)

- [x] Independent isolated PyPI `0.3.0rc1` acceptance testing (`docs/audits/PYPI_ACCEPTANCE_REPORT.md`) and remediation of all 3 discovered external-user defects (`pytest-asyncio` `Mode.STRICT` fixture compatibility, `virtrig init`, `virtrig --version`).
- [x] Evidence-based solution archaeology, live PyPI/OSV dependency audit, and explicit unsolved-problem boundaries (`docs/research/`, `docs/decisions/MILESTONE_4_DECISIONS.md`).
- [x] Typed multi-register Modbus mapping (`ABCD`/`CDAB`/`BADC`/`DCBA`) reusing `pymodbus` codecs with zero new dependencies.
- [x] Modbus RTU (`modbus_rtu` reusing `pymodbus.framer.FramerRTU`) over TCP (all platforms) and zero-dependency stdlib POSIX PTY transport (`pty`, Linux/macOS only).
- [x] Bounded JSON Lines (`.jsonl`) simulated-device traffic recording (`--record`), configurable regex/hex redaction (`--redact`), and bounded replay adapter (`protocol: replay`, including per-connection cursors and Modbus TCP Transaction ID echoing).

---

## 5. Milestone 5 — Polyglot Control API & Ecosystem Expansion (Next Recommended)

- [ ] Lightweight optional local HTTP/JSON Control & Event Stream API (`virtrig[api]`, reusing stdlib or maintained ASGI) so Go/C#/Java/Node.js test runners can inject faults and assert events dynamically.
- [ ] Release `v0.4.0` (after CI matrix verification on Linux/macOS/Windows and explicit maintainer approval).
- [ ] Additional evidence-driven protocol adapters reusing proven open-source parsers (e.g., SCPI instruments, OPC UA via `asyncua` as an optional extra, MQTT/industrial gateway profiles).
- [ ] Optional visual workbench UI consuming the headless Control API.
