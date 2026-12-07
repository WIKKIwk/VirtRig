# Stable Release Readiness Audit (`v0.5.0`)

**Audit Date:** 2026-12-07  
**Repository:** <https://github.com/WIKKIwk/VirtRig>  
**Published PyPI Baseline Audited:** `virtrig==0.5.0rc1` (`v0.5.0-rc.1`)  
**Audited `main` Commits:** `f6d7e7b`, `ba06d3f`  
**Verification Runs:**
- 13-job Cross-Platform CI Matrix (`ba06d3f`): Run [`#47792086908`](https://github.com/WIKKIwk/VirtRig/actions/runs/47792086908) — **`13 / 13` SUCCESS** (`93 / 93` pytest tests)
- Cross-Platform Linux (`--no-tracemalloc`) & Windows (64-bit `ctypes`) Reliability Verification (`f6d7e7b`): Run [`#47791616532`](https://github.com/WIKKIwk/VirtRig/actions/runs/47791616532) — **`2 / 2` SUCCESS**
- 60-Minute Continuous Soaks (Linux, Windows, macOS): Run [`#47773916633`](https://github.com/WIKKIwk/VirtRig/actions/runs/47773916633) + local macOS baseline (`docs/audits/CROSS_PLATFORM_RELIABILITY.md`)
- Independent Cross-Language Interoperability (C, Node.js, Go, Rust, C11 POSIX): Run [`#47775004243`](https://github.com/WIKKIwk/VirtRig/actions/runs/47775004243) (`docs/audits/INDEPENDENT_INTEROPERABILITY.md`)

---

## 1. Executive Summary & Release Recommendation

- **Technical Readiness Verdict:** **READY for stable pre-1.0 release `v0.5.0`** (PEP 440 `0.5.0`) once maintainer approval is granted.
- **Confirmed Technical Blockers Remaining:** **`0`**. All 5 usability/validation/thread-safety defects uncovered during the unfamiliar-developer PyPI `0.5.0rc1` audit were fixed with regression tests (`ba06d3f`), and both open Milestone 7 cross-platform reliability questions (Linux `glibc 2.43` `VmRSS` drift under `tracemalloc` and Windows 64-bit `ctypes` RSS/handle measurement) were conclusively verified on real `ubuntu-latest` and `windows-latest` runners (`#47791616532`).
- **Recommended Stable Version:** **`v0.5.0`** (not `v1.0.0`).
  - **Why `v0.5.0`:** Graduates the verified `v0.5.0-rc.1` feature set (plus external contributor `@suirindo`'s PR `#8` and Milestone 8 CLI/schema/thread-safety hardening) to a stable PyPI release so developers can install via plain `pip install virtrig` without `--pre`.
  - **Why not `v1.0.0` yet:** Under SemVer 2.0.0, `1.0.0` commits to long-term public API stability backed by multi-organization external production usage. As recorded honestly in [`docs/research/ADOPTION_BASELINE.md`](../research/ADOPTION_BASELINE.md), VirtRig currently has 1 confirmed external contributor (`@suirindo`) and `0` confirmed external production deployments, and planned optional extensions such as `virtrig[api]` (`ADR-0004`, Issue `#5`) remain open for community implementation.

---

## 2. Release Readiness Matrix

| Audit Dimension | Status | Verified Evidence |
| :--- | :---: | :--- |
| **Public API Consistency & Backward Compatibility** | **PASS** | All exports in `virtrig.__all__` (`50` symbols), `virtrig.plugins`, and `virtrig.testing` pass strict `mypy` (`71` files) and `93 / 93` pytest tests. `SyncSimulationHarness` now exposes `disconnect_clients()` and `assert_event_occurred()` matching `SimulationHarness` and routes state/event reads through the harness event loop for thread safety (`ba06d3f`). |
| **Configuration Schema Stability** | **PASS (with RC migration note)** | Pydantic v2 schemas (`EngineConfig`, `DeviceConfig`, `TransportConfig`, `FramingConfig`, `FaultRuleConfig`, `Scenario*`, `ModbusTcpOptions`, `MtSicsOptions`, `GenericTcpOptions`, `ReplayOptions`, `RedactionRule`) enforce `ConfigDict(extra="forbid")` to reject YAML key typos before runtime while preserving open `protocol_options`, `initial_state`, `transport.options`, and `state_updates` extension dicts. All 15 example YAML profiles validate cleanly. **Upgrade note:** Users upgrading from `0.3.0rc1`–`0.5.0rc1` who had unrecognized top-level/device/option keys that were previously ignored will now receive an explicit `ValidationError`; run `virtrig validate <file>` before deploying. |
| **Dependency Compatibility & Security** | **PASS** | Minimal core footprint: 3 direct runtime dependencies (`pydantic>=2.7,<3`, `PyYAML>=6.0,<7`, `pymodbus>=3.7,<4`), 6 total permissive runtime packages (`MIT`, `PSF-2.0`, `BSD`), `0` OSV vulnerabilities, `0` leaked paths/secrets. Verified cleanly against latest PyPI releases (`pydantic 2.14.4`, `PyYAML 6.0.4`, `pymodbus 3.16.3`). |
| **Error Messages & CLI Diagnostics** | **PASS** | `virtrig validate` now checks YAML syntax, unknown keys, registered protocols/transports/framers, and `protocol_options` models, and formats PTY transports cleanly (`transport=pty (auto)`). `virtrig run` / `virtrig scenario` flush `READY` immediately on piped stdout and emit clean stderr diagnostics (exit code `1`) for YAML syntax errors, invalid `--redact` regexes, negative `--duration`, `RuntimeError`, `TimeoutError`, and `ScenarioAssertionError` (`ba06d3f`). |
| **Cancellation Safety & Resource Cleanup** | **PASS** | Active connection/delay/SIR-stream task cancellation exits in `< 1 ms` (`0.19–0.38 ms` across Linux/Windows/macOS). Repeated 30×5 start/stop cycles leak `0` FDs/handles and `0` asyncio tasks on all 3 OSes. |
| **Installation & Upgrade Behavior** | **PASS** | Fresh PyPI `virtrig==0.5.0rc1` install completes in `3.06 s` (8 packages including transitive deps); `init` -> `validate` -> `run` reaches first working virtual device in `0.64 s`. Sequential in-place upgrades (`0.3.0rc1` → `0.4.0rc1` → `0.5.0rc1`) succeed cleanly in an isolated virtual environment. |
| **Recording & Replay Correctness** | **PASS** | Bounded `.jsonl` recording (`max_records`, `max_file_bytes`, `max_frame_bytes`), regex/hex redaction (with `re.error` now wrapped as `ValidationError`), per-connection replay cursors, Modbus TCP Transaction ID echoing, and authorized `tshark -T json` import verified. Proxy and redaction limits explicitly documented in `docs/TRAFFIC_RECORDING_AND_REPLAY.md`. |
| **Cross-Platform Behavior & Long-Horizon Stability** | **PASS (finite-soak scope)** | `13 / 13` CI matrix (Ubuntu/macOS/Windows × Python 3.11/3.12/3.13 + Docker). Genuine 60-minute continuous soaks passed with `0` errors on Linux (`3.23M` ops), Windows (`11.37M` ops), and macOS (`3.29M` ops). Follow-up Run `#47791616532` observed flat Linux `VmRSS` (`+4 KiB` net across min 4–10 without `tracemalloc`) and flat Windows Working Set (`33.1–34.2 MiB`) with `handle_delta = 0` on stress ramps and `-1` post-soak (`2.44M` ops). *(Finite soak tests provide strong empirical confidence for these workloads, not a mathematical proof that no memory leak can ever occur under unseen long-running workloads.)* |
| **Independent Interoperability** | **PASS** | Verified over real loopback TCP with 5 independent non-Python clients: C `libmodbus 3.1.11`, Node.js `modbus-serial 8.0.25`, Go `simonvetter/modbus v1.6.4`, Rust `tokio-modbus 0.17.0`, and C11 POSIX (`#47775004243`). C# (`NModbus`) and Java (`digitalpetri/modbus`) remain honestly labeled as evaluated-only, not executed. |
| **Documentation & Contributor Onboarding** | **PASS** | `README.md` badges, version pins (`0.5.0rc1`), supported protocol tables, and platform boundaries match PyPI. Added practical **Troubleshooting** section to `README.md` and single-test reproduction commands to `CONTRIBUTING.md`. All open community issues (`#1`, `#3`–`#7`) remain preserved untouched for external contributors. |

---

## 3. Confirmed Defects Found & Fixed in Milestone 8

Every defect below was independently reproduced against the published `virtrig==0.5.0rc1` PyPI package inside a clean temporary virtual environment outside the repository before implementing a fix:

| ID | Reproducible Defect on `0.5.0rc1` | Root Cause | Fix & Regression Coverage (`ba06d3f`) |
| :--- | :--- | :--- | :--- |
| **REL-1** | **`virtrig validate` missed invalid protocols, transports, `protocol_options`, and YAML typos, and crashed with a raw traceback on bad YAML syntax** (`protocol: modbus`, `precision: 99`, `protocol_config:`, and `greeting_hex: "ZZZZ"` all returned exit code `0`, while malformed YAML printed a raw `yaml.ParserError` traceback; PTY configs printed fake `pty://127.0.0.1:0`). | `EngineConfig.from_file()` did not wrap `yaml.YAMLError`; `_cmd_validate()` skipped `ComponentRegistry` protocol/framer/transport instantiation; Pydantic models used default `extra="ignore"`; `GenericTcpOptions` did not validate hex/regex fields. | Wrapped `yaml.YAMLError` -> `ValueError` in `EngineConfig.from_file()`; enabled `ConfigDict(extra="forbid")` on config/options models; added hex & regex validation to `GenericTcpOptions`/`GenericTcpRule`; upgraded `_cmd_validate()` to validate protocols, framers, and transports with clean PTY display (`test_cli_validate_deep_checks_and_pty_formatting`). |
| **REL-2** | **Subprocess `READY` line buffered until process exit when stdout is piped** (piped `virtrig run sensor.yaml --duration 2.0` did not emit `READY ...` for `2.093 s`, deadlocking non-Python test harnesses that wait for `READY` without `--duration`). | `print(f"READY ...")` in `src/virtrig/cli.py` lacked `flush=True`. | Added `flush=True` to `READY`, `SCENARIO COMPLETED`, and `RECORDED` output lines (`test_cli_ready_flushes_immediately_and_handles_errors_cleanly`). |
| **REL-3** | **Unhandled `re.error` traceback on invalid `--redact` pattern** (`virtrig run --record ... --redact "["` dumped a raw Python traceback). | `RedactionRule._validate_rule` called `re.compile()` without catching `re.error` and converting to `ValueError` for Pydantic. | Wrapped `re.error` and `bytes.fromhex` errors into `ValueError` in `RedactionRule._validate_rule` (`test_cli_ready_flushes_immediately_and_handles_errors_cleanly`). |
| **REL-4** | **Unhandled tracebacks on `virtrig scenario` assertion failure, `wait_for_event` timeout, or Windows PTY `RuntimeError`**. | `cli.py` `run`/`scenario` `except` clauses omitted `ScenarioAssertionError`, `TimeoutError`, and `RuntimeError`, and accepted negative `--duration`. | Handled `ScenarioAssertionError`, `TimeoutError`, and `RuntimeError` cleanly with exit code `1` and rejected `--duration < 0` (`test_cli_ready_flushes_immediately_and_handles_errors_cleanly`). |
| **REL-5** | **Potential cross-thread dict/deque race in `SyncSimulationHarness.get_state()` / `events()`**. | `SyncSimulationHarness` read `DeviceStateStore._state` (`deepcopy`) and `EventBus._history` directly from the caller thread while the background asyncio thread mutated them. | Dispatched `get_state()`, `events()`, `assert_fault_triggered()`, `assert_event_occurred()`, and `disconnect_clients()` onto the harness event loop via `_run_coro(...)` when active (`test_sync_harness_thread_safe_state_events_and_disconnect`). |

---

## 4. External First-Time Developer Workflow Evaluation (`virtrig==0.5.0rc1`)

Executed in an isolated temporary directory outside the repository (`/tmp/virtrig-newdev-*`, Python `3.12.13`):

1. **Install (`uv pip install --no-cache virtrig==0.5.0rc1`):** `3.06 s` (8 packages total; zero build tools or C compilers required).
2. **Time to First Working Virtual Device (`init` -> `validate` -> `run`):** `0.64 s` end-to-end.
3. **Protocol Discoverability:** `virtrig plugins` clearly lists all 5 protocols (`generic_tcp`, `modbus_rtu`, `modbus_tcp`, `mt_sics`, `replay`), 6 framers, and 2 transports (`pty`, `tcp`).
4. **Friction Points Identified & Removed:**
   - Added a concise **Troubleshooting** section to `README.md` covering `--pre` installation, ephemeral `port: 0`, strict YAML typo errors, Windows PTY boundaries, `pytest-asyncio` `Mode.STRICT`, and Node.js `modbus-serial` `connectTelnet` for RTU-over-TCP.
   - Added single-test / failure-reproduction `pytest` commands to `CONTRIBUTING.md`.
   - Fixed all 5 CLI/validation/piped-stdout/thread-safety defects above (`REL-1`–`REL-5`).

---

## 5. Remaining Non-Blocking Items & Explicit Boundaries

There are **zero technical blockers** preventing a stable `v0.5.0` release. The following items remain intentionally open or out of scope and are documented transparently:

1. **Early External Adoption (Non-Technical):** 1 confirmed external contributor (`@suirindo`, PR `#8` closing Issue `#2`) and 1 external fork (`suirindo/VirtRig`), with `0` confirmed external production deployments so far.
2. **Preserved Community Contributor Issues (`#1`, `#3`–`#7`):** Intentionally untouched so external contributors have concrete, well-scoped tasks (Modbus V1.1b3 boundary tests, `virtrig init modbus_rtu`, energy meter profile, optional `virtrig[api]` per `ADR-0004`, `socat` capture importer, SCPI adapter).
3. **Additional Non-Python Client Coverage:** C# (`NModbus`) and Java (`digitalpetri/modbus`) remain evaluated-only; compatibility is claimed only for the 5 executed non-Python client stacks (`libmodbus`, `modbus-serial`, `simonvetter/modbus`, `tokio-modbus`, C11 POSIX) plus Python `pymodbus`.
4. **Permanent Platform Boundaries:** Windows virtual `COMx` PTY ports (WHQL kernel driver signing) and electrical RS-232/RS-485 physics remain explicitly out of scope.
5. **Release-Cut Checklist (Requires Explicit Maintainer Approval):**
   - Bump version from `0.5.0rc1` to `0.5.0` in `pyproject.toml` and `src/virtrig/__init__.py`.
   - Update `README.md` install snippet from `pip install --pre virtrig` to `pip install virtrig` and badge from `?include_prereleases` to standard PyPI badge.
   - Move `[Unreleased]` entries in `CHANGELOG.md` into `[0.5.0]`, create annotated tag `v0.5.0`, publish GitHub Release (non-prerelease), and run `.github/workflows/release.yml` with `publish_to_pypi: true`.
