# Changelog

All notable changes to VirtRig will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0-rc.1] - 2026-12-05 (Public Release Candidate)

### Added
- Built-in `pytest11` plugin (`virtrig.testing.pytest_plugin`) auto-registering `virtrig_sync`, `virtrig_harness`, `virtrig_modbus_plc`, and `virtrig_mt_sics_scale` fixtures with automatic startup and teardown.
- `SyncSimulationHarness` (`virtrig.testing.sync_harness`) enabling plain synchronous scripts and `pytest` suites to manage virtual devices without `pytest-asyncio`.
- Standalone ready-to-run YAML device profiles (`examples/profiles/generic_tcp.yaml`, `modbus_tcp.yaml`, `mt_sics_scale.yaml`) and minimal Python SDK quickstart (`examples/quickstart/minimal_sdk.py`).
- Non-root `Dockerfile` and `.dockerignore` for containerized execution.
- Community onboarding guides: `docs/TUTORIAL_FIRST_ADAPTER.md`, `docs/CONTRIBUTING_PROFILES.md`, `docs/CONTRIBUTION_OPPORTUNITIES.md`, `docs/RELEASING.md`, `docs/GITHUB_METADATA.md`, `docs/releases/v0.3.0-rc.1.md`, and `.github/ISSUE_TEMPLATE/device_profile_submission.yml`.
- PyPI Trusted Publishing OIDC workflow (`.github/workflows/release.yml`), CI wheel build/clean-install verification job, and automated security/secret/OSV audit script (`scripts/audit_security.py`).
- Complete PyPI package metadata (`[project.urls]`, classifiers, `pytest11` entry point, sdist include list).

### Fixed
- **Windows Python 3.11/3.12 CI failure:** Replaced `time.monotonic()` with high-resolution `time.perf_counter()` in `SystemClock` and guarded `SystemClock.sleep()` against coarse OS timer resolution (`15.625 ms` `GetTickCount64` tick causing `asyncio.sleep(0.015)` to return in `0 ms`), with regression test coverage.
- **GitHub license detection (`Other` -> `Apache-2.0`):** Replaced `LICENSE` with the exact canonical Apache-2.0 text from `https://www.apache.org/licenses/LICENSE-2.0.txt`.

### Changed
- Redesigned `README.md` with clear problem statement, tagline (`Real protocols. Virtual devices.`), honest pre-PyPI installation instructions, verified compatibility matrix, and quick-start examples.

## [0.2.0] - 2026-12-05 (Milestone 2 — Industrial Protocol Integration)

### Added
- Finalized **Apache-2.0** licensing (`LICENSE`, `NOTICE`, `pyproject.toml`, accepted ADR-0001).
- **Modbus TCP Adapter (`modbus_tcp`)** powered by `pymodbus` PDU codecs and `ModbusMbapFramer` (Coils, Discrete Inputs, Input/Holding Registers, FC `0x01`–`0x06`, `0x0F`, `0x10`, standard exceptions `0x01`–`0x04`, `0x06`, `0x0B`).
- **MT-SICS Virtual Weighing Scale (`mt_sics`)** implementing verified METTLER TOLEDO Level 0 & core Level 1 commands (`I0`–`I4`, `S`, `SI`, continuous `SIR`, `Z`, `ZI`, `T`, `TI`, `TA`, `TAC`, `@`, `ES`/`ET`/`EL`).
- Unified transport vs. protocol fault injection including true OS-level `connection_refused` (`ConnectionRefusedError`) vs. post-accept `unavailable`, plus `protocol_error` hooks.
- Extended declarative YAML scenarios with `initial_states`, request-triggered hooks (`triggers`), `wait_for_event`, and built-in assertions.
- Reusable adapter contract test suite (`verify_adapter_contract`), multi-device independent reference application (`examples/factory_station/`), benchmarks (`docs/BENCHMARKS.md`), and protocol docs (`docs/protocols/`).

### Fixed
- `EventBus.close()` async subscriber cleanup and error isolation; prompt cancellation of active connection tasks during `AsyncioTcpTransport.stop()`; per-connection `asyncio.Lock` write serialization; fault trigger count preservation across rule removal; automatic `default_framing()` resolution.

## [0.1.0] - 2026-12-05 (Milestone 1 — Core Platform)

### Added
- Evidence-based research (`docs/research/`), headless `asyncio` simulation engine, `GenericTcpAdapter`, deterministic fault injection, basic `ScenarioEngine`, Plugin SDK, CLI, and real-network integration tests.
