# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, published releases, cross-platform reliability benchmarks, interoperability evidence, and honest adoption metrics.
>
> **Last updated:** 2026-12-07

---

## 1. Current State: Milestone 7 Completed — `v0.5.0-rc.1` Published on PyPI & GitHub

- **Published Release Candidate:** `v0.5.0-rc.1` (`virtrig==0.5.0rc1`)
  - **PyPI:** <https://pypi.org/project/virtrig/0.5.0rc1/>
  - **GitHub Pre-Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.5.0-rc.1>
  - **OIDC Publishing Run:** [`#47772364025`](https://github.com/WIKKIwk/VirtRig/actions/runs/47772364025) (`success`)
  - **Verified SHA-256 Checksums:**
    - `virtrig-0.5.0rc1-py3-none-any.whl` (`85,118` B): `046f8de0d399bda33b6a76052f3c6f3a24696f1b9354b66b40cbc145f7acb1e1`
    - `virtrig-0.5.0rc1.tar.gz` (`210,782` B): `fe5e0e1a2a92c8d1b74ecd3b3067668666243a6c1e4ccc8c837028aa4f434c8e`
    - **Post-Publish Verification:** [`docs/audits/RELEASE_VERIFICATION_V0_5_0_RC1.md`](docs/audits/RELEASE_VERIFICATION_V0_5_0_RC1.md)
- **Community Milestone:** First external contributor PR merged — [@suirindo](https://github.com/suirindo), [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2) (MT-SICS wire-format edge-case tests; test suite now `90 / 90` on `main`).

| # | Milestone 7 Deliverable | Status | Reference |
| :--- | :--- | :--- | :--- |
| 1 | Published `v0.5.0-rc.1` via PyPI Trusted Publishing + GitHub Pre-Release + isolated PyPI acceptance suite (`Mode.STRICT` 3.12 & plain 3.11) | **Completed & Verified** | `docs/audits/RELEASE_VERIFICATION_V0_5_0_RC1.md` |
| 2 | Reviewed & published 7 genuine contributor GitHub issues (`#1`–`#7`, reserved for external contributors — not self-implemented) | **Published** | `docs/issues/README.md`, <https://github.com/WIKKIwk/VirtRig/issues> |
| 3 | External first-time contributor onboarding dry run & documentation fixes (`uv` + `pip --group dev`, `audit_security.py`, ruff-clean tutorials) | **Completed & Verified** | `CONTRIBUTING.md`, `docs/TUTORIAL_FIRST_ADAPTER.md`, `docs/CONTRIBUTING_PROFILES.md`, `docs/PLUGIN_DEVELOPMENT.md` |
| 4 | Real cross-platform reliability: 50/100/250/500 concurrent clients + **genuine 60-minute continuous soak on Linux (`ubuntu-latest`) & Windows (`windows-latest`)** | **Completed & Audited** | `docs/audits/CROSS_PLATFORM_RELIABILITY.md`, Run [`#47773916633`](https://github.com/WIKKIwk/VirtRig/actions/runs/47773916633) |
| 5 | Independent cross-language interoperability over real TCP (C `libmodbus 3.1.11`, Node.js `modbus-serial 8.0.25`, Go `simonvetter/modbus v1.6.4`, Rust `tokio-modbus 0.17.0`, C11 POSIX) | **Executed & Passed** | `docs/audits/INDEPENDENT_INTEROPERABILITY.md`, `scripts/interop/`, Run [`#47775004243`](https://github.com/WIKKIwk/VirtRig/actions/runs/47775004243) |
| 6 | Developer discoverability research, maintainer-reviewable response drafts (none posted automatically), README & example improvements | **Completed** | `docs/research/ADOPTION_OPPORTUNITIES.md`, `README.md`, `examples/manufacturing_batcher/README.md`, `docs/REGRESSION_SCENARIOS.md` |
| 7 | Honest public adoption baseline (GitHub API + `pypistats.org` separating mirrors/CI/bots from external users) | **Completed** | `docs/research/ADOPTION_BASELINE.md` |

---

## 2. Verified Cross-Platform Reliability Summary

- **60-Minute Continuous Multi-Device Soak (`3,600 s` per OS, `0` unexpected errors on all 3 platforms):**
  - **Linux (`ubuntu-latest`, Xeon 8573C, 4 vCPU):** `3,232,995` ops (`898.0 ops/s`), `14,100` fault cycles, `p99=5.34 ms`, flat Python heap (`8.84 -> 8.90 MiB`), `fd_delta=0`, `0` lingering tasks. *(Open investigation: Linux `glibc 2.43` `VmRSS` rose `69.9 -> 238.1 MiB` under `tracemalloc` while Python heap remained flat — documented in `docs/audits/CROSS_PLATFORM_RELIABILITY.md`.)*
  - **Windows (`windows-latest`, Windows Server 2025, 4 vCPU):** `11,370,134` ops (`3,158.3 ops/s`), `14,386` fault cycles, `p99=5.57 ms`, flat Python heap (`12.65 -> 12.95 MiB`), `0` lingering tasks. *(Windows `ctypes` 64-bit `HANDLE` telemetry bug in `scripts/soak_benchmark.py` fixed post-run with cross-platform CI test coverage.)*
  - **macOS (`Apple M4`, 10-core arm64):** `3,286,620` ops (`912.9 ops/s`), `14,140` fault cycles, `p99=5.32 ms`, flat RSS (`43.1 MiB`), flat Python heap (`8.66 -> 9.02 MiB`), `fd_delta=0`.
- **50 / 100 / 250 / 500 Concurrent TCP Clients:** `0` errors across all 4 concurrency tiers on Linux, Windows, and macOS.
- **Dependencies & Security:** `0` new runtime dependencies (6 permissive packages); `0` OSV vulnerabilities; `0` private paths/credentials.

---

## 3. Explicit Platform & Operational Boundaries

- **Windows Virtual COM (`COMx`):** Explicitly unsupported (WHQL kernel driver signing constraint); use `modbus_rtu` over `tcp` or Linux/WSL.
- **Electrical RS-232/RS-485 & USB Hotplug:** Not emulated by POSIX PTYs.
- **Non-Python Interop Coverage:** Executed and verified with Rust (`tokio-modbus 0.17.0`), Go (`simonvetter/modbus v1.6.4`), Node.js (`modbus-serial 8.0.25`), C (`libmodbus 3.1.11`), and C11 POSIX. C# (`NModbus`) and Java (`digitalpetri/modbus`) were evaluated for licensing/maintenance but have not yet been executed.
- **Control API (`virtrig[api]`):** Proposed in `ADR-0004` and opened for community contribution in [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5); not yet implemented.
- **External Adoption:** Honest baseline as of `2026-12-07` records **1 confirmed external contributor** ([@suirindo](https://github.com/suirindo), [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) closing [#2](https://github.com/WIKKIwk/VirtRig/issues/2)) and `0` confirmed external production integrations (`docs/research/ADOPTION_BASELINE.md`).
