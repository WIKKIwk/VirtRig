# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, published releases, cross-platform reliability benchmarks, interoperability evidence, and honest adoption metrics.
>
> **Last updated:** 2026-12-07

---

## 1. Current State: `v0.5.0` First Stable Release Published on PyPI & GitHub

- **Published Stable Release:** `v0.5.0` (`virtrig==0.5.0`, first non-prerelease version — install via `pip install virtrig`)
  - **PyPI:** <https://pypi.org/project/virtrig/0.5.0/>
  - **GitHub Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.5.0>
  - **Release Commit:** `2e6d61c` (Pre-tag CI Run [`#47799617431`](https://github.com/WIKKIwk/VirtRig/actions/runs/47799617431), `13 / 13` success)
  - **OIDC Publishing Run:** [`#47800757620`](https://github.com/WIKKIwk/VirtRig/actions/runs/47800757620) (`success`)
  - **Verified SHA-256 Checksums (`GitHub == PyPI == SHA256SUMS.txt`):**
    - `virtrig-0.5.0-py3-none-any.whl` (`87,718` B): `4051d88d981fb8c59bb82de812e85a63b322eb060834dfb5e52f7cb19bf72d13`
    - `virtrig-0.5.0.tar.gz` (`250,640` B): `a2a207c50a2409a2539eb1d702f4b5ebc9fa9b5a4b9c029f227adab6f7b5edf5`
  - **Post-Publish Verification:** [`docs/audits/RELEASE_VERIFICATION_V0_5_0.md`](docs/audits/RELEASE_VERIFICATION_V0_5_0.md) (`pip install virtrig` without `--pre`, `Mode.STRICT` 3.12 `3/3`, plain sync 3.11 `1/1`, `0.4.0rc1`/`0.5.0rc1` → `0.5.0` upgrades)
- **Community Milestones:** **2 external contributor PRs merged** — [@suirindo](https://github.com/suirindo) ([PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2)) and [@qorud02](https://github.com/qorud02) ([PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) closing [Issue #1](https://github.com/WIKKIwk/VirtRig/issues/1)); 5 community issues (`#3`–`#7`) remain preserved open for external contributors.
- **Milestone 8 Stable Release Summary (`docs/audits/STABLE_RELEASE_READINESS.md`):**
  - Fixed 5 independently reproduced defects (`REL-1`–`REL-5`: deep `virtrig validate` & strict `extra="forbid"` with documented RC upgrade note, piped `READY` flushing, clean CLI diagnostics, and `SyncSimulationHarness` thread-safe reads/parity) with regression coverage (`93 / 93` pytest tests).
  - Closed both Milestone 7 cross-platform reliability open items in Run [`#47791616532`](https://github.com/WIKKIwk/VirtRig/actions/runs/47791616532): observed flat Linux `VmRSS` (`+4 KiB` net over min 4–10 without `tracemalloc`) and flat Windows Working Set (`33.1–34.2 MiB`) with `handle_delta = 0` on stress ramps and `-1` post-soak (`2.44M` ops). *(Finite soak tests do not prove the absolute absence of leaks under unseen multi-day workloads.)*

- **Milestone 9 Virtual Hardware Ecosystem (`docs/hardware/`, `ADR-0005`):**
  - Published the structured **Virtual Hardware Knowledge Base** (`docs/hardware/README.md`, `SERIAL.md`, `USB.md`, `NETWORK.md`, `BLUETOOTH.md`, `HID.md`, `CAN.md`, `GPIO_I2C_SPI.md`, `INDUSTRIAL.md`, `COMPATIBILITY_MATRIX.md`, `SECURITY_AND_PRIVILEGES.md`, `SOLUTION_REGISTRY.md`) plus bundled machine-readable `src/virtrig/hardware/catalog.json` (`30` audited solutions across 8 categories, zero new runtime dependencies).
  - Added read-only `virtrig hardware list`, `virtrig hardware doctor`, and `virtrig hardware show <id>` CLI/SDK diagnostics (`src/virtrig/hardware/`).
  - Completed the **transparent virtual serial audit** (`docs/hardware/SERIAL.md`) with unmodified `pyserial`, `pymodbus` `ModbusSerialClient`, compiled C11 POSIX `termios` (`scripts/interop/c_posix_serial/termios_client.c`), and Node.js `node:fs` clients; fixed two confirmed `PosixPtyTransport` ownership/FD-rollback defects with regression tests (`101 / 101` pytest tests on `main` after PR `#9`).
  - Preserved all 5 remaining open community issues (`#3`–`#7`) untouched for external contributors.

- **Milestone 10 Transparent Port Virtualization & Hardware Discovery (`docs/research/`, `docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`):**
  - Published three code-verified research reports: [`TRANSPARENT_PORT_DISCOVERY.md`](docs/research/TRANSPARENT_PORT_DISCOVERY.md) (Level 1/2/3 capability model & upstream source audit of `pyserial`, Node.js `@serialport/bindings-cpp`, Rust `serialport-rs`, `.NET System.IO.Ports`, and Java `jSerialComm`), [`WINDOWS_VIRTUAL_COM_PROVIDERS.md`](docs/research/WINDOWS_VIRTUAL_COM_PROVIDERS.md) (verifying `com0com` Secure Boot/HVCI blocks, Microsoft `VirtualSerial2`, WHLK-signed `vadimgrn/usbip-win2` `v.0.9.8.1`, `RahulP5/SerialLoom` `v0.5.0` MIT, and commercial VSPs), and [`SOCKETCAN_INTEGRATION.md`](docs/research/SOCKETCAN_INTEGRATION.md).
  - Upgraded `src/virtrig/hardware/catalog.json` to **schema `2.0`** (`35` audited providers with all 14 required metadata fields & `L1`/`L2`/`L3` levels) and upgraded `virtrig hardware doctor` to distinguish **6 explicit states** (`verified_in_environment`, `available`, `installed`, `missing_prerequisite`, `documented`, `unsupported`) plus `unsupported_capabilities`.
  - Implemented two minimal, zero-new-dependency built-in transports: **`SocketCanTransport`** (`transport.type: socketcan`, pure stdlib `socket.AF_CAN`, physical CAN refusal guardrail) and **`SerialPortTransport`** (`transport.type: serial`, attaching unprivileged to existing user-configured POSIX `/dev/ttyGS*`/`/dev/tnt*` or Windows `\\.\COMx` ports with `usbser.sys`-safe timeouts).
  - Executed **7-language transparent virtual serial interoperability** (Python `pyserial 3.5`, C11 `termios`, Rust `serialport 4.10.1`, Go `go.bug.st/serial v1.8.0`, Node.js `serialport 13.0.0`, C# `.NET System.IO.Ports 8.0.0`, Java `jSerialComm 2.11.0`) AND **live Linux SocketCAN `vcan0` verification** (`can-utils` `cansend`/`candump`, `python-can 4.6.1`, `virtrig hardware doctor` `verified_in_environment`, `6/6` `test_socketcan_transport.py`) in CI Run [`#47833091933`](https://github.com/WIKKIwk/VirtRig/actions/runs/47833091933) (plus local macOS `arm64`).
  - Staged 4 Milestone 10 contributor opportunity drafts (`D1`–`D4`) locally in `docs/CONTRIBUTION_OPPORTUNITIES.md` while preserving open GitHub Issues `#3`–`#7` untouched.

- **Milestone 11 Community Growth & Developer Adoption (`docs/research/`, `docs/issues/08`–`19`, `docs/tutorials/`):**
  - Published verified community strategy, developer demand, discovery platform audit, and refreshed adoption baseline (`docs/research/COMMUNITY_GROWTH_STRATEGY.md`, `DEVELOPER_DEMAND_RESEARCH.md`, `CONTRIBUTOR_DISCOVERY_PLATFORMS.md`, `ADOPTION_BASELINE.md`), plus a submission-ready Up For Grabs draft (`docs/submissions/up-for-grabs-virtrig.yml` & `UP_FOR_GRABS_PR_DRAFT.md`, not submitted externally).
  - Prepared **12 reviewed, primary-source-verified contribution issue drafts** (`docs/issues/08`–`19`: 4 Beginner, 5 Intermediate, 3 Advanced) spanning Python, C/C++, Rust, Go, JS/TS, C#, Java, Linux, Windows, Embedded, Industrial Automation, QA, and Tech Docs—preserving open GitHub Issues `#3`–`#7` untouched.
  - Authored and verified **3 practical technical tutorials** (`docs/tutorials/`, `examples/tutorials/`, `tests/test_tutorials.py`): Modbus TCP without a physical PLC, serial MT-SICS weighing scale over POSIX PTY, and Linux SocketCAN `vcan0` integration testing, plus concise community-ready summaries.
  - Improved `README.md` discoverability with an explicit 5-tier **Capability Maturity Matrix**, refreshed `pyproject.toml` keywords & `docs/GITHUB_METADATA.md` topic suggestions, upgraded `CONTRIBUTING.md` with zero-core-edit contribution tracks and `< 48h` review expectations, added `.github/ISSUE_TEMPLATE/hardware_catalog_entry.yml`, and streamlined `.github/PULL_REQUEST_TEMPLATE.md`.

| # | Milestone 7–11 Deliverable | Status | Reference |
| :--- | :--- | :--- | :--- |
| 0 | Milestone 11 Community Growth & Adoption: demand/platform/growth research, 12 reviewed multi-language issue drafts (`08`–`19`), Up For Grabs draft, 3 verified tutorials (`tests/test_tutorials.py`), README maturity matrix, and zero-core-edit onboarding | **Completed & Verified** | `docs/research/COMMUNITY_GROWTH_STRATEGY.md`, `docs/research/CONTRIBUTOR_DISCOVERY_PLATFORMS.md`, `docs/issues/README.md`, `docs/tutorials/README.md`, `docs/submissions/UP_FOR_GRABS_PR_DRAFT.md` |
| 1 | Published first stable `v0.5.0` via PyPI Trusted Publishing + GitHub Release (`Latest`) + isolated `pip install virtrig` (no `--pre`) acceptance & upgrade verification | **Completed & Verified** | `docs/audits/RELEASE_VERIFICATION_V0_5_0.md`, `docs/releases/v0.5.0.md` |
| 2 | Milestone 10 Transparent Port Virtualization: Level 1/2/3 discovery research, Windows COM archaeology, `catalog.json` v2 (35 providers), 6-state `hardware doctor`, `SocketCanTransport` (`vcan0` verified), `SerialPortTransport`, and 7-language serial interop | **Completed & Verified** | `docs/research/TRANSPARENT_PORT_DISCOVERY.md`, `docs/research/WINDOWS_VIRTUAL_COM_PROVIDERS.md`, `docs/research/SOCKETCAN_INTEGRATION.md`, `docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`, Run [`#47833091933`](https://github.com/WIKKIwk/VirtRig/actions/runs/47833091933) |
| 3 | Virtual Hardware Knowledge Base (`docs/hardware/`), `ADR-0005`, read-only `virtrig hardware` CLI, and `PosixPtyTransport` ownership/FD-rollback hardening | **Completed & Verified** | `docs/hardware/README.md`, `docs/decisions/ADR-0005-virtual-hardware-provider-architecture.md`, `tests/test_transparent_serial.py` |
| 4 | Reviewed & published 7 genuine contributor GitHub issues (`#1`–`#7`); merged external PRs `#8` (`@suirindo`, closing `#2`) and `#9` (`@qorud02`, closing `#1`); `#3`–`#7` preserved open | **Active** | `docs/issues/README.md`, <https://github.com/WIKKIwk/VirtRig/issues> |
| 5 | External contributor onboarding dry run + Troubleshooting & single-test reproduction documentation | **Completed & Verified** | `README.md`, `CONTRIBUTING.md`, `docs/TUTORIAL_FIRST_ADAPTER.md`, `docs/CONTRIBUTING_PROFILES.md` |
| 6 | Cross-platform reliability: 50/100/250/500 clients + 60m soaks + Linux `--no-tracemalloc` flat `VmRSS` & Windows 64-bit RSS/handle verification | **Completed & Closed** | `docs/audits/CROSS_PLATFORM_RELIABILITY.md`, Runs [`#47773916633`](https://github.com/WIKKIwk/VirtRig/actions/runs/47773916633), [`#47791616532`](https://github.com/WIKKIwk/VirtRig/actions/runs/47791616532) |
| 7 | Independent cross-language interoperability over real TCP & Serial/SocketCAN (Python, C, Rust, Go, Node.js, C#, Java, `can-utils`, `python-can`) | **Executed & Passed** | `docs/audits/INDEPENDENT_INTEROPERABILITY.md`, `docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`, Runs [`#47775004243`](https://github.com/WIKKIwk/VirtRig/actions/runs/47775004243), [`#47833091933`](https://github.com/WIKKIwk/VirtRig/actions/runs/47833091933) |
| 8 | Stable release readiness audit, 5 verified usability/schema/CLI/thread-safety fixes (`REL-1`–`REL-5`), and updated adoption baseline | **Completed & Verified** | `docs/audits/STABLE_RELEASE_READINESS.md`, `docs/research/ADOPTION_BASELINE.md`, `docs/research/ADOPTION_OPPORTUNITIES.md` |

---

## 2. Verified Cross-Platform Reliability Summary

- **60-Minute Continuous Multi-Device Soak (`3,600 s` per OS, `0` unexpected errors on all 3 platforms, Run `#47773916633`) + Isolated RSS/Handle Verification (Run `#47791616532`):**
  - **Linux (`ubuntu-latest`, Xeon 8573C, 4 vCPU):** `3,232,995` ops (`60m`, `0` errors, flat Python heap `8.84 -> 8.90 MiB`, `fd_delta=0`); isolated `--no-tracemalloc` 10m soak (`613,491` ops, `1,022.4 ops/s`, `p99=2.25 ms`, `0` errors) confirmed completely flat OS `VmRSS` (`64,160 -> 64,164 KiB`, `+4 KiB` net across min 4–10) and `fd_delta=0`.
  - **Windows (`windows-latest`, Windows Server 2025, 4 vCPU):** `11,370,134` ops (`60m`, `0` errors, flat Python heap `12.65 -> 12.95 MiB`); follow-up stress + 10m soak (`2,439,929` ops, `4,065.2 ops/s`, `0` errors) with fixed 64-bit `ctypes` telemetry confirmed flat Working Set (`33.1–34.2 MiB`) and `0` leaked kernel handles (`handle_delta=0` on 50/100/250/500 ramp and `-1` post-soak).
  - **macOS (`Apple M4`, 10-core arm64):** `3,286,620` ops (`60m`, `912.9 ops/s`, `p99=5.32 ms`, `0` errors), flat RSS (`43.1 MiB`), flat Python heap (`8.66 -> 9.02 MiB`), `fd_delta=0`.
- **50 / 100 / 250 / 500 Concurrent TCP Clients:** `0` errors and `fd_delta = 0` across all 4 concurrency tiers on Linux, Windows, and macOS.
- **Dependencies & Security:** `0` new runtime dependencies (6 permissive packages); `0` OSV vulnerabilities; `0` private paths/credentials.

---

## 3. Explicit Platform & Operational Boundaries

- **Windows Virtual COM (`COMx`):** VirtRig does **not** bundle or install kernel drivers (`com0com` fails Windows 11 Secure Boot/HVCI Code 52). Users with an already-installed Microsoft-signed provider (e.g., `RahulP5/SerialLoom` via WHLK-signed `usbip-win2` + `usbser.sys`, or commercial WHQL-signed VSPs) can attach VirtRig via `transport.type: serial` or bridge via `tcp`; live Windows 11 Secure Boot COM-pair verification remains open (`D1`).
- **POSIX PTY Enumeration & Physics:** POSIX PTYs (`transport.type: pty`) are verified **Level 1** across all 7 languages (`0/7` auto-enumerated); Level 3 Linux USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) requires `dummy_hcd.ko` (omitted in cloud CI kernels, tracked in `D2`). Electrical RS-232/RS-485 timing and physical CAN bus electrical voltages/bus-off silicon are not emulated.
- **Non-Python Interop Coverage:** Verified over real TCP (C `libmodbus`, Node.js `modbus-serial`, Go `simonvetter/modbus`, Rust `tokio-modbus`, C11 POSIX), over real POSIX PTY serial across **all 7 languages** (Python `pyserial`, C11 `termios`, Rust `serialport`, Go `go.bug.st/serial`, Node.js `serialport`, C# `.NET System.IO.Ports`, Java `jSerialComm`), and over real Linux `vcan0` (`can-utils`, `python-can`).
- **Control API (`virtrig[api]`):** Proposed in `ADR-0004` and opened for community contribution in [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5); not yet implemented.
- **External Adoption:** Honest baseline as of `2026-12-07` records **2 confirmed external contributors** ([@suirindo](https://github.com/suirindo), [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) closing [#2](https://github.com/WIKKIwk/VirtRig/issues/2); [@qorud02](https://github.com/qorud02), [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) closing [#1](https://github.com/WIKKIwk/VirtRig/issues/1)), `2` external forks, and `0` confirmed external production integrations (`docs/research/ADOPTION_BASELINE.md`).
