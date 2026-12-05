# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, independent audits, CI verification results, and published releases.
>
> **Last updated:** 2026-12-05

---

## 1. Current Published Pre-Release: `v0.4.0-rc.1` (`virtrig==0.4.0rc1`) — Live on GitHub & PyPI

| # | Deliverable | Status | Reference |
| :--- | :--- | :--- | :--- |
| 1 | Git tag `v0.4.0-rc.1` (commit `29a5d7f`) | **Published** | `https://github.com/WIKKIwk/VirtRig/releases/tag/v0.4.0-rc.1` |
| 2 | GitHub Pre-Release `v0.4.0-rc.1` + verified artifacts (`wheel`, `sdist`, `SHA256SUMS.txt`) | **Published** | Release ID `470243034` |
| 3 | PyPI Trusted Publishing OIDC (`virtrig==0.4.0rc1`) | **Published** | `https://pypi.org/project/virtrig/0.4.0rc1/` (Workflow Run `47511818287`) |
| 4 | Final Cross-Platform CI Matrix (`29a5d7f`) | **13 / 13 Passing** | GitHub Actions Run `47509413753` |
| 5 | Artifact SHA-256 Checksum Verification (PyPI == GitHub Release == Local Build) | **Verified (100% match)** | Wheel `2cb2d254...` / Sdist `b080ea7b...` |
| 6 | Independent Isolated PyPI `0.4.0rc1` Acceptance Suite (wheel `Mode.STRICT` + sdist plain `pytest`) | **Passed (5/5 + 1/1)** | Verified outside repository (`--no-cache-dir`) |

---

## 2. Published Artifact Checksums (`v0.4.0-rc.1` / `0.4.0rc1`)

Byte-for-byte identical across PyPI (`https://pypi.org/project/virtrig/0.4.0rc1/`), GitHub Pre-Release (`https://github.com/WIKKIwk/VirtRig/releases/tag/v0.4.0-rc.1`), and local reproducible builds:

| Artifact | Size (bytes) | SHA-256 |
| :--- | :---: | :--- |
| `virtrig-0.4.0rc1-py3-none-any.whl` | `83,262` | `2cb2d254865ac903d8e159d2baaa56f845a3c03fd25843d1d65d3838b8cbe3e6` |
| `virtrig-0.4.0rc1.tar.gz` | `150,971` | `b080ea7b3315fe1a80af421ce78d104e5f83b3e3aa744c99707dd694ad987b47` |

---

## 3. Verified Cross-Platform CI & Independent Acceptance Results

- **GitHub Actions CI Run `47509413753` (`29a5d7f`) — 13/13 jobs passing:**
  - `Lint & Typecheck` (`ruff check`, `ruff format --check`, `mypy`): **success**
  - `Dependency & License Audit` (`audit_licenses.py`, `audit_security.py` OSV scan): **success** (`0` new runtime deps, 6 permissive packages, `0` OSV vulnerabilities, `0` private paths/credentials)
  - `Build & Clean Install Check`: **success**
  - `Docker Build & Container Smoke Test`: **success**
  - `Test (ubuntu-latest / Python 3.11, 3.12, 3.13)`: **success** (including Linux kernel POSIX PTY interoperability)
  - `Test (macos-latest / Python 3.11, 3.12, 3.13)`: **success** (including macOS kernel POSIX PTY interoperability)
  - `Test (windows-latest / Python 3.11, 3.12, 3.13)`: **success** (clean Windows imports, POSIX PTY cleanly skipped, explicit Windows `RuntimeError` verified, Modbus TCP/RTU-over-TCP, typed registers, JSONL recording/replay, and isolated `Mode.STRICT` pytest all passing)
- **PyPI Trusted Publishing Run `47511818287` (`v0.4.0-rc.1`):** `Verify, Build & Test Clean Wheel` (**success**) -> `Publish to PyPI (OIDC Trusted Publisher)` (**success**).
- **Independent Clean-Environment PyPI `0.4.0rc1` Acceptance Suite (outside repository, `--no-cache-dir`):**
  - Wheel venv (`pytest 9.2.0` + `pytest-asyncio 1.5.0`, `asyncio_mode = strict`): **5/5 passed** (`0.13s`) — CLI `--version`/`plugins`/`init`/`validate`, `virtrig_sync`/`virtrig_harness`/`virtrig_modbus_plc`/`virtrig_mt_sics_scale` under `Mode.STRICT`, Modbus TCP typed `CDAB`/`BADC` + `read_only` + `connection_refused` recovery, Modbus RTU-over-TCP CRC discard + fragmentation, POSIX PTY MT-SICS + Modbus RTU multi-session + zero FD leaks, JSONL recording + frame/state redaction + `max_records` limit + dynamic-TID Modbus TCP replay, and TCP port release cleanup.
  - Sdist venv (`--no-binary virtrig`, plain `pytest 9.2.0` without `pytest-asyncio`): **1/1 passed** (`0.01s`).

---

## 4. Explicit Platform & Protocol Boundaries

- **Windows Virtual COM (`COMx`):** Explicitly unsupported (`UNSOLVED` without WHQL-signed kernel drivers). `PosixPtyTransport` raises a clear `RuntimeError` on `win32` directing users to `tcp` (Modbus RTU-over-TCP) or Linux/WSL containers.
- **Electrical RS-232/RS-485 Physics:** POSIX PTYs do not emulate baud-rate bit timing, parity framing errors, hardware control lines, bus collisions, or Modbus RTU `t3.5` silence intervals.
- **Simulated-Device Recording vs. Physical-Device TCP Proxy:** `TrafficRecorder` records traffic observed on VirtRig virtual devices via `EventBus`; it is not a transparent MITM TCP proxy for physical hardware.
- **Redaction Boundaries:** Configured `RedactionRule` patterns apply to recorded frame payloads (`hex` and `preview`) and string fields inside event `data` payloads; they are best-effort for configured patterns and cannot guarantee leak-free sanitization for split-frame, compressed/encoded/encrypted, or unconfigured secrets.
- **Bounded Replay & Protocol Subsets:** Modbus adapters support verified FCs `0x01`–`0x06`, `0x0F`, `0x10` (excluding file records, FIFO, MEI, and Modbus ASCII); `protocol: replay` does not replace stateful protocol adapters for dynamic auth nonces, TLS sessions, or arbitrary write-then-read state machines.
