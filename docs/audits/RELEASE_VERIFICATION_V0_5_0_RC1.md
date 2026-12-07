# VirtRig `v0.5.0-rc.1` Post-Publish Release Verification Report

**Verified:** 2026-12-07 (UTC)  
**Git Tag:** `v0.5.0-rc.1` -> commit [`95c584e36d737e303a494f8427a014904a1bdf6d`](https://github.com/WIKKIwk/VirtRig/commit/95c584e36d737e303a494f8427a014904a1bdf6d)  
**GitHub Pre-Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.5.0-rc.1>  
**PyPI Release:** <https://pypi.org/project/virtrig/0.5.0rc1/>  
**Publishing Workflow (OIDC Trusted Publishing):** GitHub Actions Run [`#47772364025`](https://github.com/WIKKIwk/VirtRig/actions/runs/47772364025) (`Verify, Build & Test Clean Wheel`: `success`; `Publish to PyPI`: `success`)  
**Pre-Tag CI Matrix:** GitHub Actions Run [`#47760389519`](https://github.com/WIKKIwk/VirtRig/actions/runs/47760389519) (`13 / 13` passing across Ubuntu/macOS/Windows × Python 3.11/3.12/3.13 + Docker + Lint/Typecheck + License/Security Audit + Clean Build)

---

## 1. Verified Published Artifact Checksums (PyPI == GitHub Release)

| Artifact | Size (bytes) | Verified SHA-256 Digest |
| :--- | :---: | :--- |
| `virtrig-0.5.0rc1-py3-none-any.whl` | `85,118` | `046f8de0d399bda33b6a76052f3c6f3a24696f1b9354b66b40cbc145f7acb1e1` |
| `virtrig-0.5.0rc1.tar.gz` | `210,782` | `fe5e0e1a2a92c8d1b74ecd3b3067668666243a6c1e4ccc8c837028aa4f434c8e` |
| `SHA256SUMS.txt` | `190` | Attached to GitHub Pre-Release `v0.5.0-rc.1` |

Both artifacts downloaded from PyPI matched PyPI JSON API `digests.sha256` exactly, and the wheel digest matched the pre-tag local build bit-for-bit.

---

## 2. Independent Post-Publish PyPI Acceptance Tests (Outside Repository)

Executed in completely clean temporary virtual environments outside the repository using `uv pip install --no-cache "virtrig==0.5.0rc1"`:

1. **CLI Verification (Python 3.12.13):**
   - `virtrig --version` -> `virtrig 0.5.0rc1`
   - `virtrig plugins --json` -> `protocols: [generic_tcp, modbus_rtu, modbus_tcp, mt_sics, replay]`, `framers: [delimiter, fixed_length, length_prefix, modbus_mbap, modbus_rtu, raw]`, `transports: [pty, tcp]`
   - `virtrig init modbus_tcp -o starter.yaml` & `virtrig validate starter.yaml` -> `Valid VirtRig config: 1 device(s)...`
2. **`pytest-asyncio` `Mode.STRICT` Full Feature & Cleanup Verification (`pytest 9.2.0`, `pytest-asyncio 1.5.0`, Python 3.12.13):**
   - **`3 / 3` PASSED (`0.18 s`):**
     - `virtrig_harness` fixture under `asyncio_mode = strict`.
     - Modbus TCP (`AsyncModbusTcpClient`) read + `STAB-1` `state.reset()` retention check.
     - Modbus RTU-over-TCP (`FramerType.RTU`) read check.
     - POSIX PTY (`mt_sics`) real `os.open`/`os.write`/`os.read` + `STAB-2` `state.reset()` check.
     - `TrafficRecorder` with binary hex redaction (`002a -> 0000`) + `ReplayProtocolAdapter` dynamic TID rewrite check.
     - `import_tshark_json(...)` conversion check (`2` records written).
     - Clean FD teardown check (`fds_after == fds_before` across TCP + PTY devices).
3. **Plain `pytest` Without `pytest-asyncio` (Python 3.11.15, `pytest 9.2.0`):**
   - Installed cleanly (`13` packages) and executed without import or plugin registration errors (`1 / 1` passed).
