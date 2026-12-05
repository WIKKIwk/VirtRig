# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, independent audits, verification results, and pending remote actions.
>
> **Last updated:** 2026-12-05

---

## 1. Current Milestone: Milestone 4 — Evidence-Driven Engineering & Proven Solution Integration (Completed Locally on `main`)

> **Remote Status:** All Milestone 4 changes are verified and committed **locally on `main`** (not pushed to GitHub and not published to PyPI pending explicit maintainer approval). Published PyPI pre-release remains `virtrig==0.3.0rc1`.

| # | Deliverable | Status | Reference |
| :--- | :--- | :--- | :--- |
| 1 | Independent isolated PyPI `0.3.0rc1` acceptance testing (wheel + sdist) | **Completed** | `docs/audits/PYPI_ACCEPTANCE_REPORT.md` |
| 2 | Solution archaeology, dependency audit (PyPI + OSV), evidence matrix, unsolved-problem boundaries & decisions | **Completed** | `docs/research/DEVELOPER_PAIN_POINTS_V2.md`, `PROVEN_SOLUTIONS.md`, `DEPENDENCY_EVALUATION.md`, `SOLUTION_EVIDENCE_MATRIX.md`, `UNSOLVED_PROBLEMS.md`, `docs/decisions/MILESTONE_4_DECISIONS.md` |
| 3 | Fix all 3 PyPI external-user defects (`pytest-asyncio` `Mode.STRICT`, `virtrig init`, `virtrig --version`, self-contained README) | **Completed & Tested** | `src/virtrig/testing/pytest_plugin.py`, `src/virtrig/templates.py`, `src/virtrig/cli.py`, `README.md` |
| 4 | Typed Modbus registers & `ABCD`/`CDAB`/`BADC`/`DCBA` byte/word orders (reusing `pymodbus` codecs) | **Completed & Tested** | `src/virtrig/protocols/modbus_tcp.py`, `docs/protocols/MODBUS_TCP.md`, `tests/test_modbus_tcp.py` |
| 5 | Modbus RTU (`modbus_rtu` reusing `pymodbus.framer.FramerRTU`) + zero-dependency POSIX PTY transport (`pty`) | **Completed & Tested** | `src/virtrig/protocols/modbus_rtu.py`, `src/virtrig/transport/pty.py`, `docs/protocols/MODBUS_RTU_AND_SERIAL.md`, `tests/test_modbus_rtu_and_pty.py` |
| 6 | Bounded JSONL simulated-device traffic recording (`--record`), configurable regex/hex redaction (`--redact`), and bounded replay (`replay`) | **Completed & Tested** | `src/virtrig/recording.py`, `src/virtrig/cli.py`, `docs/TRAFFIC_RECORDING_AND_REPLAY.md`, `tests/test_recording_and_replay.py` |

---

## 2. Verified Local Quality & Compatibility Results (Milestone 4)

- **Lint & Format:** `ruff check .` (`0` issues), `ruff format --check .` (`100` files clean).
- **Static Typing:** `mypy src tests examples scripts` (`0` issues across `63` source files).
- **Test Suite (Python 3.12.13, macOS arm64):** **68 / 68 passed** (including real `AsyncModbusTcpClient` TCP & RTU interoperability, fragmented/coalesced RTU TCP frames, real kernel POSIX PTYs with sequential multi-client sessions and zero FD leaks, `pytest -o asyncio_mode=strict` subprocess check, and bounded JSONL simulated-device recording, frame + state redaction, fragmented multi-session replay, and resource limits).
- **Test Suite (Python 3.11.15, isolated venv, macOS arm64):** **65 / 65 passed** in `2.62s`.
- **Runtime Dependencies:** **Zero new runtime dependencies added** (remains 6 transitive packages: `pydantic`, `pydantic-core`, `annotated-types`, `typing-extensions`, `PyYAML`, `pymodbus`).
- **License & Security Audit:** `scripts/audit_licenses.py` **PASSED** (all 6 permissive Apache-2.0-compatible); `scripts/audit_security.py` **PASSED** (`0` private paths/credentials, `0` known OSV vulnerabilities).
- **Last Remote CI Baseline (`v0.3.0-rc.1`, GitHub Actions Run `47501664674`):** 13/13 jobs passing across Ubuntu/macOS/Windows × Python 3.11/3.12/3.13 + Docker smoke test; GitHub License API verified `Apache-2.0`.

---

## 3. Explicit Platform & Protocol Boundaries

- **Windows Virtual COM (`COMx`):** Explicitly unsupported (`UNSOLVED` without WHQL-signed kernel drivers). `PosixPtyTransport` raises a clear `RuntimeError` on `win32` directing users to `tcp` (Modbus RTU-over-TCP) or Linux/WSL containers.
- **Electrical RS-232/RS-485 Physics:** POSIX PTYs do not emulate baud-rate bit timing, parity framing errors, hardware control lines, bus collisions, or Modbus RTU `t3.5` silence intervals.
- **Bounded Replay:** `protocol: replay` reproduces recorded request/response exchanges (with optional Modbus TCP MBAP Transaction ID echoing); it does not replace stateful protocol adapters for dynamic auth nonces, TLS sessions, rolling CRCs, or arbitrary write-then-read state machines.

---

## 4. Pending Remote Actions (Awaiting Maintainer Approval)

1. Review local Milestone 4 commits on `main` (`git log 2ce7a8e..HEAD`).
2. Approve `git push origin main` to trigger the full cross-platform GitHub Actions CI matrix (Ubuntu/macOS/Windows × Python 3.11/3.12/3.13 + Docker).
3. After CI passes, decide version bump (`v0.4.0` or `v0.3.0`) and approve tagging/PyPI publication.
