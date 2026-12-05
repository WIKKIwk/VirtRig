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

## 3. Milestone 3 — Control API, Serial/PTY Transport & Distribution Readiness (Next Recommended)

- [ ] Lightweight local HTTP/JSON Control & Event Stream API (optional extra `virtrig[api]`) so Go/C#/Java/Node.js test runners can inject faults and assert events dynamically.
- [ ] Virtual Serial / PTY transport plugin (Linux/macOS PTY pairs + documented Windows guidance) unlocking Modbus RTU and serial MT-SICS testing.
- [ ] Built-in `pytest` plugin entry point (`pytest11`) providing ergonomic `virtrig_harness` fixtures out of the box.
- [ ] Traffic trace export (JSONL / hex session replay) for debugging CI failures offline.
- [ ] Cross-platform CI verification on hosted GitHub Actions (Linux, macOS, Windows × Python 3.11–3.13) and PyPI publication readiness (after maintainer approval).

---

## 4. Milestone 4 — Visual Workbench UI & Ecosystem Growth

- [ ] TypeScript + React desktop/web workbench (`ui/`) consuming the headless Control API.
- [ ] Interactive device state editor, live hex/ASCII traffic inspector, and fault timeline controls.
- [ ] Community adapter catalog (SCPI instruments, barcode scanners, additional industrial protocols).
