# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, independent audits, CI verification results, and release readiness.
>
> **Last updated:** 2026-12-05

---

## 1. Current Milestone: `v0.4.0-rc.1` Prepared & Verified on `main` (Pending Release Approval)

> **Publication Gate:** `v0.4.0-rc.1` (`0.4.0rc1`) is prepared and verified on `origin/main`, with **no Git tag, no GitHub release, and no PyPI publication** created pending explicit maintainer approval. Current live PyPI release remains `virtrig==0.3.0rc1`.

| # | Deliverable | Status | Reference |
| :--- | :--- | :--- | :--- |
| 1 | Independent isolated PyPI `0.3.0rc1` acceptance testing (wheel + sdist) | **Completed** | `docs/audits/PYPI_ACCEPTANCE_REPORT.md` |
| 2 | Solution archaeology, dependency audit (PyPI + OSV), evidence matrix, unsolved-problem boundaries & decisions | **Completed** | `docs/research/`, `docs/decisions/MILESTONE_4_DECISIONS.md` |
| 3 | Fix PyPI external-user defects (`pytest-asyncio` `Mode.STRICT`, `virtrig init`, `virtrig --version`, self-contained README) | **Completed & CI Verified** | `src/virtrig/testing/pytest_plugin.py`, `src/virtrig/templates.py`, `src/virtrig/cli.py`, `README.md` |
| 4 | Typed Modbus registers & `ABCD`/`CDAB`/`BADC`/`DCBA` byte/word orders (reusing `pymodbus` codecs) | **Completed & CI Verified** | `src/virtrig/protocols/modbus_tcp.py`, `docs/protocols/MODBUS_TCP.md`, `tests/test_modbus_tcp.py` |
| 5 | Modbus RTU (`modbus_rtu` reusing `pymodbus.framer.FramerRTU`) + zero-dependency POSIX PTY transport (`pty`, including shutdown race fix) | **Completed & CI Verified** | `src/virtrig/protocols/modbus_rtu.py`, `src/virtrig/transport/pty.py`, `docs/protocols/MODBUS_RTU_AND_SERIAL.md`, `tests/test_modbus_rtu_and_pty.py` |
| 6 | Bounded JSONL simulated-device traffic recording (`--record`), configurable regex/hex redaction (`--redact`), and bounded replay (`replay`) | **Completed & CI Verified** | `src/virtrig/recording.py`, `src/virtrig/cli.py`, `docs/TRAFFIC_RECORDING_AND_REPLAY.md`, `tests/test_recording_and_replay.py` |
| 7 | Clean-venv wheel & sdist verification + `v0.4.0-rc.1` release notes | **Prepared** | `docs/releases/v0.4.0-rc.1.md`, `CHANGELOG.md`, `pyproject.toml` |

---

## 2. Verified Cross-Platform CI & Local Quality Results

- **GitHub Actions CI Matrix (verified on `7efa752`, Run `47509192620` — 13/13 jobs passed):**
  - `Lint & Typecheck` (`ruff check`, `ruff format --check`, `mypy`): **success**
  - `Dependency & License Audit` (`audit_licenses.py`, `audit_security.py` OSV scan): **success**
  - `Build & Clean Install Check` (`uv build` + isolated wheel install + CLI checks): **success**
  - `Docker Build & Container Smoke Test`: **success**
  - `Test (ubuntu-latest / Python 3.11, 3.12, 3.13)`: **success** (including Linux kernel POSIX PTY tests)
  - `Test (macos-latest / Python 3.11, 3.12, 3.13)`: **success** (including macOS kernel POSIX PTY tests)
  - `Test (windows-latest / Python 3.11, 3.12, 3.13)`: **success** (Windows imports clean, PTY tests cleanly skipped, explicit Windows `RuntimeError` verified, RTU-over-TCP + typed Modbus + JSONL recording/replay + `Mode.STRICT` subprocess all passing)
- **Local Verification (`0.4.0rc1`):** `69 / 69` tests passed (Python 3.12 & 3.11), `ruff` clean (`0` issues), `mypy` clean (`63` source files), `0` new runtime dependencies (6 transitive permissive packages, `0` OSV vulnerabilities, `0` private paths/credentials).

---

## 3. Explicit Platform & Protocol Boundaries

- **Windows Virtual COM (`COMx`):** Explicitly unsupported (`UNSOLVED` without WHQL-signed kernel drivers). `PosixPtyTransport` raises a clear `RuntimeError` on `win32` directing users to `tcp` (Modbus RTU-over-TCP) or Linux/WSL containers.
- **Electrical RS-232/RS-485 Physics:** POSIX PTYs do not emulate baud-rate bit timing, parity framing errors, hardware control lines, bus collisions, or Modbus RTU `t3.5` silence intervals.
- **Simulated-Device Recording vs. Physical-Device TCP Proxy:** `TrafficRecorder` records traffic observed on VirtRig virtual devices via `EventBus`; it is not a transparent MITM TCP proxy for physical hardware.
- **Redaction Boundaries:** Configured `RedactionRule` patterns apply to recorded frame payloads (`hex` and `preview`) and string fields inside event `data` payloads; they are best-effort for configured patterns and cannot guarantee leak-free sanitization for split-frame, compressed/encoded/encrypted, or unconfigured secrets.
- **Bounded Replay & Protocol Subsets:** Modbus adapters support verified FCs `0x01`–`0x06`, `0x0F`, `0x10`; `protocol: replay` does not replace stateful protocol adapters for dynamic auth nonces, TLS sessions, or arbitrary write-then-read state machines.

---

## 4. Pending Manual Actions (Awaiting Maintainer Approval)

1. Confirm final `v0.4.0-rc.1` CI matrix run on `origin/main` is 13/13 green.
2. Upon explicit maintainer approval:
   - Create and push tag `v0.4.0-rc.1`.
   - Create GitHub Pre-Release `v0.4.0-rc.1` using `docs/releases/v0.4.0-rc.1.md` and attach verified wheel, sdist, and `SHA256SUMS.txt`.
   - Trigger PyPI Trusted Publishing workflow for `virtrig==0.4.0rc1`.
