# Changelog

All notable changes to VirtRig will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Virtual Printing Lab (`src/virtrig/printing/`, `virtrig[printing]`, `ADR-0007`, `examples/printing/`, `tests/test_virtual_printing.py`, `docs/portal/hardware-hub/virtual-printing-lab.md`):** Added an optional, offline virtual printer ecosystem (zero new core runtime dependencies; permissive optional extra `pillow`, `python-barcode`, `segno`, `zxing-cpp`) supporting stateful `zpl_printer` (ZPL II verified subset -> PNG/PDF/SVG) and `escpos_printer` (Epson ESC/POS verified subset -> continuous roll PNG/PDF + `DLE EOT 1..4` real-time status) over real TCP and POSIX PTY transports, physical media presets (`30x20`, `40x30`, `50x70`, `100x150`, `58mm`/`80mm` receipt rolls, `A4`/`A5`, `203`/`300`/`600` DPI), independent `zxing-cpp` barcode decoding across 6 symbologies, bounded FIFO `PrintJobStore`, security limits, `PrintAssertions` + golden-image visual regression, optional read-only loopback `PrintJobInspectorServer`, synthetic ERP/POS demos, live `python-escpos==3.1` & `simple-zpl2==0.3.0` interop verification, and 3 local contributor drafts (`docs/issues/21`–`23`).
- **Reproducible Third-Party Application Compatibility Framework & Manual CI Workflow (`scripts/app_compat/`, `.github/workflows/app-compat.yml`, `docs/portal/hardware-hub/applications.md`, `docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`):** Replaced Milestone 15's ad-hoc experiments with isolated, version-pinned `pytest` suites testing published PyPI `virtrig==0.6.0` against unmodified **Node-RED `5.0.10`** (full server, Modbus TCP + MT-SICS PTY with end-to-end `\n` framing), **Home Assistant Core `2026.12.1`** (headless Core bootstrap with `modbus-connection[tmodbus]==4.12.8`), and **FUXA `v1.3.6-3098`** (full server, SHA-256-verified archive + `modbus-serial@8.0.19`, Modbus TCP + RTU PTY), verified `3/3` per app (`9/9` total, `0` flakes) with a separate least-privilege `workflow_dispatch` CI workflow and updated troubleshooting/reproduction documentation.
- **Real-World Third-Party Application Compatibility Verification & Hardware Hub Extension (`docs/research/REAL_WORLD_APPLICATIONS.md`, `docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`, `docs/portal/hardware-hub/applications.md`):** Independently executed unmodified **Node-RED `5.0.10`** (`node-red-contrib-modbus@5.62.1` + `node-red-node-serialport@2.1.1`), **Home Assistant Core `2026.12.1`** (`homeassistant.components.modbus`), and **FUXA Web SCADA `v1.3.6-3098`** (`modbus-serial@8.0.19`) against published PyPI `virtrig==0.6.0` across Modbus TCP, Modbus RTU over POSIX PTY, and MT-SICS over POSIX PTY (16/16 live normal, write, timeout, disconnect, and reconnect scenarios), documented root-cause integration nuances, published reproducible recipes in the Hardware Hub, and staged local issue draft `docs/issues/20-intermediate-telegraf-modbus-app-compat.md`.
- **README Redesign (`README.md`):** Streamlined `README.md` (`264` -> `97` lines, `-63.3%`) into a concise landing page pointing to the live Documentation Portal and Hardware Hub.
- **Post-Release `v0.6.0` Audits, SEO Improvements & Organic Adoption Strategy (`docs/audits/RELEASE_VERIFICATION_V0_6_0.md`, `docs/audits/SEARCH_DISCOVERABILITY_REPORT.md`, `docs/research/ORGANIC_ADOPTION_STRATEGY.md`):** Added unique page-specific `<meta name="description">` tags across all `73` canonical documentation portal pages (automatically generated from `catalog.json` for all `44` Hardware Hub pages and enforced in `scripts/verify_docs_site.py`), synchronized portal installation/recipes/CI guides to stable `v0.6.0`, documented manual Google Search Console setup, and drafted 5 community-specific technical guides.

## [0.6.0] - 2026-12-08 (Stable Release)

Backward-compatible stable minor release consolidating Milestones 9–13 with zero new runtime dependencies.

### Added
- **VirtRig Hardware Hub & Live Public Documentation Portal (`https://wikkiwk.github.io/VirtRig/`, `zensical.toml`, `docs/portal/`, `scripts/generate_hardware_hub.py`, `scripts/verify_docs_site.py`, `.github/workflows/docs.yml`):** Adopted Zensical (`[dependency-groups] docs`, zero runtime dependency changes, `ADR-0006`) and deployed the verified static portal publicly to GitHub Pages via official least-privilege Actions (`actions/configure-pages@v6`, `actions/upload-pages-artifact@v5`, `actions/deploy-pages@v5`), featuring automatically generated Hardware Hub category/provider pages (`35` providers across `8` categories) from `src/virtrig/hardware/catalog.json`, client-side multi-facet catalog filtering, verified Device Recipes, Stable vs. Pre-Release documentation separation, and an industrial ERP/MES integration blueprint (`docs/research/INDUSTRIAL_ERP_MES_INTEGRATION_PLAN.md`).
- **Configuration Validation & CLI Error Diagnostic Tests (`tests/test_config_validation.py`):** Added 17 parametrized CLI and strict schema validation regression tests covering explicit `null` serial/SocketCAN endpoints, malformed transport options, CAN filter uint32 bounds, fault probability/hex boundaries, and invalid `virtrig hardware list` arguments (contributed by [@Tarun160706](https://github.com/Tarun160706) in [#22](https://github.com/WIKKIwk/VirtRig/pull/22), closing [#12](https://github.com/WIKKIwk/VirtRig/issues/12)), plus 21 runtime/SDK and `virtrig run` parity regression tests.
- **Virtual Hardware Ecosystem, External Serial & Linux SocketCAN Transports (`virtrig hardware`, `transport.type: serial`, `transport.type: socketcan`):** Consolidated all features from `v0.6.0-rc.1` (35-provider schema `2.0` catalog, 6-state `virtrig hardware doctor`, stdlib `SerialPortTransport` and `SocketCanTransport`, 7-language transparent serial and Linux `vcan0` interoperability, 3 verified tutorials, and [@qorud02](https://github.com/qorud02)'s Modbus V1.1b3 conformance tests in [#9](https://github.com/WIKKIwk/VirtRig/pull/9)).

### Fixed
- **Runtime, SDK & CLI Transport Option Validation Parity (`src/virtrig/registry.py`, `src/virtrig/transport/serial_port.py`, `src/virtrig/transport/socketcan.py`, `src/virtrig/transport/pty.py`, `src/virtrig/cli.py`):** Enforced strict type and non-empty validation for `serial`, `socketcan`, and `pty` transport options inside the transport constructors and `ComponentRegistry` factories (preventing `null` -> `"None"` string coercion, `bool`-as-`int` confusion, and raw `TypeError` tracebacks across `SimulationEngine`, `SimulationHarness`, `SyncSimulationHarness`, `virtrig run`, `virtrig scenario`, and `virtrig validate`; builds on [@Tarun160706](https://github.com/Tarun160706)'s CLI diagnostics in [#22](https://github.com/WIKKIwk/VirtRig/pull/22)).
- **Windows Type-Checking Onboarding Guide (`CONTRIBUTING.md`):** Documented `uv run mypy --platform linux src tests` for Windows contributors to match Ubuntu CI without globally overriding `mypy`'s target platform in `pyproject.toml`.

## [0.6.0-rc.1] - 2026-12-07 (Public Release Candidate)

Published on [PyPI (`virtrig==0.6.0rc1`)](https://pypi.org/project/virtrig/0.6.0rc1/) and [GitHub Pre-Release (`v0.6.0-rc.1`)](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0-rc.1) via OIDC Trusted Publishing while preserving `v0.5.0` as the stable release. Consolidates Milestones 9–11: Virtual Hardware Ecosystem knowledge base & schema 2.0 catalog (`35` providers), 6-state `virtrig hardware doctor`, stdlib `SerialPortTransport` (`transport.type: serial`) and `SocketCanTransport` (`transport.type: socketcan`), 7-language transparent serial and Linux `vcan0` interoperability, 3 verified technical tutorials, and community onboarding improvements.

### Added
- **Community Growth, Discovery Research & Verified Practical Tutorials (`docs/tutorials/`, `examples/tutorials/`, `docs/issues/08`–`19`, `docs/research/`, `docs/submissions/`):** Added 3 independently verified technical tutorials (Modbus TCP without a physical PLC, serial MT-SICS weighing scale over POSIX PTY, and Linux SocketCAN `vcan0` integration testing with `tests/test_tutorials.py`), 12 reviewed multi-language contributor issues published on GitHub (`#10`–`#21`), an Up For Grabs submission (`up-for-grabs/up-for-grabs.net#6604`), developer demand & discovery platform audits, an explicit 5-tier Capability Maturity Matrix in `README.md`, zero-core-edit contributor tracks in `CONTRIBUTING.md`, and `.github/ISSUE_TEMPLATE/hardware_catalog_entry.yml`.
- **Transparent Port Virtualization, External Serial & Linux SocketCAN Transports (`src/virtrig/transport/socketcan.py`, `src/virtrig/transport/serial_port.py`, `src/virtrig/hardware/catalog.json` v2.0):** Added stdlib-only `SocketCanTransport` (`transport.type: socketcan`, verified live on Linux `vcan0` with `can-utils` and `python-can 4.6.1`) and `SerialPortTransport` (`transport.type: serial`), upgraded the hardware catalog to schema `2.0` (`35` providers, `--level L1|L2|L3`) and 6-state `virtrig hardware doctor`, and verified 7-language transparent virtual serial interoperability across Python, C11, Rust, Go, Node.js, C#, and Java.
- **Modbus V1.1b3 Quantity & Bit-Packing Boundary Conformance Tests (`tests/test_modbus_tcp.py`, `tests/test_modbus_rtu_and_pty.py`):** Added real loopback MBAP and RTU-over-TCP conformance tests verifying exact maximum quantities (`2000` coils/discrete inputs, `1968` write coils, `125` read registers, `123` write registers), over-limit `+1` `ExcCodes.ILLEGAL_VALUE` (`0x03`) responses, and LSB-first bit ordering across `8`/`9`/`16`/`17`-bit boundaries (contributed by [@qorud02](https://github.com/qorud02) in [#9](https://github.com/WIKKIwk/VirtRig/pull/9), closing [#1](https://github.com/WIKKIwk/VirtRig/issues/1)).
- **Virtual Hardware Knowledge Base & Machine-Readable Catalog (`docs/hardware/`, `src/virtrig/hardware/catalog.json`):** Added an evidence-audited catalog of 35 virtual hardware solutions across Serial, USB, Network, Bluetooth, HID, CAN, GPIO/I2C/SPI, and Industrial categories, along with `COMPATIBILITY_MATRIX.md`, `SOLUTION_REGISTRY.md`, `SECURITY_AND_PRIVILEGES.md`, and `docs/decisions/ADR-0005-virtual-hardware-provider-architecture.md`.
- **Read-Only Hardware Capability Diagnostics CLI & SDK (`virtrig hardware list|doctor|show`, `virtrig.hardware`):** Zero-dependency read-only catalog inspection and 6-state OS capability detection reporting built-in and optional external provider readiness with explicit least-privilege hints (no privilege escalation or binary downloads).
- **Independent Transparent Virtual Serial Verification (`scripts/interop/c_posix_serial/termios_client.c`, `scripts/interop/serial/`, `tests/test_transparent_serial.py`):** Verified VirtRig's `PosixPtyTransport` across 7 languages (`pyserial`, C11 `termios`, Rust `serialport-rs`, Go `go.bug.st/serial`, Node.js `serialport`, C# `.NET System.IO.Ports`, Java `jSerialComm`), and documented the Level 1 vs. Level 2/3 OS enumeration boundary honestly.

### Fixed
- **Windows 64-bit `SerialPortTransport` Handle Prototypes & `CancelIoEx` Teardown (`V06-1`, `V06-2` in `src/virtrig/transport/serial_port.py`):** Configured explicit 64-bit-safe `ctypes` `argtypes`/`restype = ctypes.c_void_p` prototypes on Win32 `kernel32` functions so `INVALID_HANDLE_VALUE` detection and 64-bit `HANDLE` values are never truncated to 32-bit `c_int`, and added `CancelIoEx(handle, None)` prior to thread join and `CloseHandle` in `stop()` to prevent stalled or locked Windows serial handles.
- **`PosixPtyTransport` Symlink Ownership Safety & Atomic FD Rollback (`src/virtrig/transport/pty.py`):** Refused to unlink existing non-symlink files/device paths (`FileExistsError`) and rolled back `master_fd`/`slave_fd` cleanly if symlink creation fails (`PermissionError`/`FileExistsError`), preventing FD leaks and accidental deletion of user-owned paths.

## [0.5.0] - 2026-12-07 (First Stable Release)

First non-prerelease version on PyPI (`pip install virtrig`). Consolidates everything from `v0.5.0-rc.1` plus external contributor testing, cross-platform reliability verification, and strict configuration/CLI hardening.

### Added
- **MT-SICS Edge-Case Wire Formatting Tests (`tests/test_mt_sics.py`):** Added real loopback wire-byte tests covering `precision: 0` (`mg`), `precision: 4` (`kg`), negative net weights after taring, overload (`S +`), underload (`S -`), and exact `CRLF` termination (contributed by [@suirindo](https://github.com/suirindo) in [#8](https://github.com/WIKKIwk/VirtRig/pull/8), closing [#2](https://github.com/WIKKIwk/VirtRig/issues/2)).
- **Cross-Platform Reliability & Interoperability Evidence (`docs/audits/CROSS_PLATFORM_RELIABILITY.md`, `docs/audits/INDEPENDENT_INTEROPERABILITY.md`, `docs/audits/STABLE_RELEASE_READINESS.md`):** Executed 60-minute continuous multi-device soaks on Linux, Windows, and macOS, isolated Linux `--no-tracemalloc` `VmRSS` and Windows 64-bit Working Set / kernel handle verification, and verified real-TCP interoperability with 5 independent non-Python clients (C `libmodbus 3.1.11`, Node.js `modbus-serial 8.0.25`, Go `simonvetter/modbus v1.6.4`, Rust `tokio-modbus 0.17.0`, and C11 POSIX).
- **Troubleshooting & Contributor Documentation (`README.md`, `CONTRIBUTING.md`, `docs/releases/v0.5.0.md`):** Added practical README troubleshooting guidance, single-test reproduction tips, and `v0.5.0` release notes.
- **`SyncSimulationHarness` Parity (`src/virtrig/testing/sync_harness.py`):** Added `disconnect_clients()` and `assert_event_occurred()` methods matching `SimulationHarness`.

### Changed
- **Strict Configuration Schema Validation (`extra="forbid"`):** Enabled `ConfigDict(extra="forbid")` on VirtRig's declarative configuration and built-in protocol option models (`EngineConfig`, `DeviceConfig`, `TransportConfig`, `FramingConfig`, `FaultRuleConfig`, `Scenario*`, `ModbusTcpOptions`, `MtSicsOptions`, `GenericTcpOptions`, `ReplayOptions`, `RedactionRule`).
  - **Backward-compatibility note for pre-release users (`0.3.0rc1`–`0.5.0rc1`):** Unrecognized or misspelled keys (e.g., `protocol_config` instead of `protocol_options`, or `unit_id` instead of `unit_ids`) were previously silently ignored and now raise a `ValidationError`. Open extension maps (`DeviceConfig.protocol_options`, `DeviceConfig.initial_state`, `TransportConfig.options`, `FaultRuleConfig.state_updates`) remain unrestricted for plugins and custom device state. Run `virtrig validate <profile.yaml>` to check existing profiles before upgrading.

### Fixed
- **Deep `virtrig validate` & Config Parsing Diagnostics (`REL-1`):** Wrapped `yaml.YAMLError` in `EngineConfig.from_file()`, added `greeting_hex`/`default_response_hex`/regex validation to `GenericTcpOptions`/`GenericTcpRule`, upgraded `virtrig validate` to verify protocol/framer/transport registration and `protocol_options`, and formatted PTY endpoints cleanly (`transport=pty (auto)`).
- **Piped Subprocess `READY` Flushing (`REL-2`):** Flushed `READY`, `SCENARIO COMPLETED`, and `RECORDED` output lines in `virtrig.cli` so non-Python harnesses reading stdout pipes receive readiness signals immediately.
- **Clean CLI Error Handling (`REL-3`, `REL-4`):** Wrapped invalid `RedactionRule` regex errors into `ValueError` for Pydantic, rejected negative `--duration`, and handled `ScenarioAssertionError`, `TimeoutError`, and `RuntimeError` cleanly with exit code `1` instead of raw tracebacks.
- **`SyncSimulationHarness` Thread Safety (`REL-5`):** Routed active `get_state()`, `events()`, and assertion reads onto the background asyncio loop to prevent cross-thread container mutation races.

## [0.5.0-rc.1] - 2026-12-07 (Public Release Candidate)

Published on [PyPI (`virtrig==0.5.0rc1`)](https://pypi.org/project/virtrig/0.5.0rc1/) and [GitHub Pre-Release (`v0.5.0-rc.1`)](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.5.0-rc.1).

### Added
- **Extended Stress & 60-Minute Soak Benchmark Suite (`scripts/soak_benchmark.py`, `docs/audits/EXTENDED_STABILITY_REPORT.md`):** Verified 50/100/250/500 concurrent real TCP clients, 30× multi-device start/stop cycles, 50 mid-frame RSTs, 10 stalled non-reading SIR streams, task cancellation, 1,000-stream framer fuzzing, concurrent recording/replay, 10-device state isolation, and a continuous 60-minute soak (`3,286,620` ops, `0` errors, `fd_delta=0`).
- **Stability & Stress Regression Suite (`tests/test_stability_and_stress.py`, `docs/audits/STABILITY_REPORT.md`):** Automated regression coverage for all confirmed stability defects (`STAB-1`–`STAB-4`) plus concurrency, soak, backpressure, RST, and fuzzing checks.
- **Real-World Issue Research & Feasibility Studies:** Added `docs/research/REAL_WORLD_ISSUES.md` (23 verified GitHub issues across 7 hardware/protocol ecosystems) and `docs/research/VERIFIED_SOLUTIONS.md` (including RFC 2217 and physical-device capture feasibility evaluations).
- **Real-World Regression Scenario Library:** Added 8 declarative YAML scenarios under `examples/regression_scenarios/`, `docs/REGRESSION_SCENARIOS.md`, and independent-client suite `tests/test_real_world_regressions.py`.
- **Authorized `tshark -T json` Capture Importer (`import_tshark_json` / `virtrig import-trace`):** Zero-dependency stdlib converter turning authorized external `tshark -T json` TCP captures into VirtRig JSONL traces with resource caps and configurable redaction.
- **Independent Manufacturing Integration Example (`examples/manufacturing_batcher/`, `tests/test_manufacturing_batcher.py`):** Decoupled batching/dosing controller (zero VirtRig imports) demonstrating weighing, PLC state transitions, retry/recovery, two-layer duplicate prevention, and 6 business invariant assertions.
- **Language-Independent Control API Proposal (`docs/CONTROL_API_PROPOSAL.md`, `docs/decisions/ADR-0004-control-api-architecture.md`):** Evidence-based architecture proposal for optional `virtrig[api]` (`starlette` + `uvicorn`, localhost-only defaults, OpenAPI 3.1, bounded SSE).
- **Community Contribution Readiness (`docs/CONTRIBUTION_OPPORTUNITIES.md`, `docs/issues/`):** Removed obsolete tasks and added 7 ready-to-review local GitHub issue drafts.
- **Release Readiness Report:** Added `docs/releases/v0.5.0-rc.1.md` and `docs/audits/RELEASE_READINESS_V0_5_0_RC1.md`.

### Fixed
- **Modbus & MT-SICS `DeviceStateStore.reset()` re-initialization (`STAB-1`, `STAB-2`):** Re-initializing configured register tables and initial scale weights after `state.reset()` instead of returning empty tables / `0x02` `ILLEGAL_ADDRESS`.
- **Oversized delimiterless frame rejection (`STAB-3`):** Aligned `AsyncioTcpTransport` and `PosixPtyTransport` `StreamReader` limits with `framer.max_frame_bytes` so small `max_frame_bytes` caps reject oversized delimiterless streams promptly.
- **`ScenarioEngine` hex matching past byte 64 (`STAB-4`):** Updated `RequestTriggerConfig(match_hex=...)`, `wait_for_event`, and `assert_event_count` to inspect full `payload_hex` before falling back to truncated 64-byte `hex`.

## [0.4.0-rc.1] - 2026-12-05 (Public Release Candidate)

### Added
- **CLI Ergonomics:** Added `virtrig --version` (`-V`) and `virtrig init <generic_tcp|modbus_tcp|mt_sics>` starter profile scaffolding so PyPI users can run their first virtual device without cloning the repository.
- **Typed Modbus Registers & Endianness (`ABCD`/`CDAB`/`BADC`/`DCBA`):** Added `TypedModbusRegister`, `typed_holding_registers`, `typed_input_registers`, `encode_modbus_registers`, and `decode_modbus_registers` reusing `pymodbus.client.mixin.ModbusClientMixin` codecs with full-span read-only write protection.
- **Modbus RTU Adapter (`modbus_rtu`) & Framer (`ModbusRtuFramer`):** Added Modbus RTU support delegating CRC-16 computation/verification and PDU framing to `pymodbus.framer.FramerRTU` while inheriting all register, typed-register, unit-ID, and exception logic from `ModbusTcpAdapter`. Works cross-platform over TCP (RTU-over-TCP) and over POSIX PTYs.
- **POSIX PTY Transport (`pty` / `PosixPtyTransport`):** Added zero-dependency Python stdlib (`pty.openpty()`, `tty.setraw()`, `asyncio`) pseudo-terminal transport with optional deterministic symlinks, multi-client persistence, and zero-leak FD cleanup (Linux/macOS only; raises a clear `RuntimeError` on Windows explaining WHQL driver constraints).
- **JSONL Simulated-Device Traffic Recording, Redaction & Bounded Replay (`virtrig.recording`):** Added `TrafficRecorder` (bounded simulated-device recording via `EventBus` with `max_records`, `max_file_bytes`, and `max_frame_bytes` caps), `RedactionRule` (configurable regex and binary hex masking across recorded frame payloads and event string metadata, with documented limitations), `ReplayProtocolAdapter` (`protocol: replay`, supporting `exact_hex`, `sequential`, `cursor_scope: global|per_connection`, trace size/pair caps, and optional Modbus TCP `modbus_mbap_echo_tid`), and CLI `--record` / `--redact` / `--record-max-records` / `--record-max-bytes` flags.
- **Evidence & Audit Documentation:** Added `docs/audits/PYPI_ACCEPTANCE_REPORT.md`, `docs/research/DEVELOPER_PAIN_POINTS_V2.md`, `docs/research/PROVEN_SOLUTIONS.md`, `docs/research/DEPENDENCY_EVALUATION.md`, `docs/research/SOLUTION_EVIDENCE_MATRIX.md`, `docs/research/UNSOLVED_PROBLEMS.md`, `docs/decisions/MILESTONE_4_DECISIONS.md`, `docs/protocols/MODBUS_RTU_AND_SERIAL.md`, `docs/TRAFFIC_RECORDING_AND_REPLAY.md`, and `docs/releases/v0.4.0-rc.1.md`.

### Fixed
- **`pytest-asyncio` `Mode.STRICT` external-user compatibility:** Wrapped async fixtures in `virtrig.testing.pytest_plugin` with `pytest_asyncio.fixture` when `pytest-asyncio` is installed (while preserving plain sync `pytest` compatibility for `virtrig_sync`), fixing the defect discovered during isolated PyPI `0.3.0rc1` acceptance testing.
- **`PosixPtyTransport` shutdown race:** Removed the `asyncio` reader callback from `master_fd` before feeding EOF/closing the active connection and guarded `_on_master_readable` against closed sessions, preventing `AssertionError: feed_data after feed_eof` when bytes arrive concurrently with `stop()`.
- **Windows cross-drive `pytest` subprocess test isolation:** Scoped the `Mode.STRICT` subprocess regression test to an isolated `pytest.ini` and `cwd=tmp_path` (`--rootdir`) to prevent Windows runners with `D:` workspaces and `C:` temp directories from scanning restricted `C:\Documents and Settings` junctions.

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
