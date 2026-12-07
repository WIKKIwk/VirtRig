# Post-Publish Release Verification Report — `v0.5.0`

**Verification Date:** 2026-12-07  
**Published Version:** `0.5.0` (Git Tag `v0.5.0`, Commit `2e6d61c29ca095cf2658d05bd3dd5d6f8d1372a6`)  
**PyPI Release URL:** <https://pypi.org/project/virtrig/0.5.0/>  
**GitHub Release URL:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.5.0> (`prerelease: false`, marked `Latest`)  
**Pre-Tag CI Matrix (`2e6d61c`):** Run [`#47799617431`](https://github.com/WIKKIwk/VirtRig/actions/runs/47799617431) — **`13 / 13` SUCCESS**  
**PyPI OIDC Trusted Publishing Run:** Run [`#47800757620`](https://github.com/WIKKIwk/VirtRig/actions/runs/47800757620) — **`2 / 2` SUCCESS** (`Verify, Build & Test Clean Wheel` + `Publish to PyPI (OIDC Trusted Publisher)`)

---

## 1. Distribution Artifact & Checksum Verification

Both distribution files downloaded directly from GitHub Release `v0.5.0` matched the CI-built `virtrig-dist` artifact, `SHA256SUMS.txt`, and live `https://pypi.org/pypi/virtrig/0.5.0/json` digests byte-for-byte:

| Artifact | Size (Bytes) | Verified SHA-256 (`GitHub == PyPI == SHA256SUMS.txt`) |
| :--- | :---: | :--- |
| `virtrig-0.5.0-py3-none-any.whl` | `87,718` | `4051d88d981fb8c59bb82de812e85a63b322eb060834dfb5e52f7cb19bf72d13` |
| `virtrig-0.5.0.tar.gz` | `250,640` | `a2a207c50a2409a2539eb1d702f4b5ebc9fa9b5a4b9c029f227adab6f7b5edf5` |

Live `https://pypi.org/pypi/virtrig/json` confirmed `info.version == "0.5.0"` and `https://pypi.org/simple/virtrig/` serves both distributions with PEP 740 provenance attestations.

---

## 2. Independent Clean-Environment Installation & Acceptance Verification

All checks ran inside fresh temporary virtual environments outside the repository using standard `python -m pip install --no-cache-dir virtrig` **without the `--pre` flag**:

| Check | Environment | Result | Notes |
| :--- | :--- | :---: | :--- |
| Standard `pip install virtrig` (no `--pre`) | Clean Python `3.12.13` venv | **PASS** | Resolved `virtrig 0.5.0` in `6.22 s`; `virtrig --version` printed `virtrig 0.5.0` |
| CLI `init`, `validate` (valid + `extra="forbid"` typo rejection) | Clean Python `3.12.13` venv | **PASS** | Rejected `protocol_config:` typo with `rc=1` and `Extra inputs are not permitted` |
| CLI piped subprocess `READY` flush | Clean Python `3.12.13` venv | **PASS** | Emitted `READY temp-sensor -> 127.0.0.1:<port>` in `0.086 s` while `--duration 4.0` active |
| `pytest-asyncio` `Mode.STRICT` acceptance (`virtrig_modbus_plc`, `virtrig_mt_sics_scale`, `virtrig_harness`: Modbus TCP, MT-SICS, Modbus RTU-over-TCP, POSIX PTY, JSONL recording/redaction, `tshark` import, dynamic-TID replay) | Clean Python `3.12.13` venv | **PASS (`3 / 3` in `0.08 s`)** | Clean socket/PTY teardown verified |
| Plain synchronous `pytest` without `pytest-asyncio` (`virtrig_sync`, `assert_event_occurred`, `disconnect_clients`) | Clean Python `3.11` venv | **PASS (`1 / 1` in `0.02 s`)** | Verified `virtrig.__version__ == "0.5.0"` |
| Upgrade `0.4.0rc1` → `pip install --upgrade virtrig` (no `--pre`) | Clean Python `3.12.13` venv | **PASS** | Upgraded cleanly to `0.5.0` |
| Upgrade `0.5.0rc1` → `pip install --upgrade virtrig` (no `--pre`) | Clean Python `3.12.13` venv | **PASS** | Upgraded cleanly to `0.5.0` |

---

## 3. Preserved Community Issues & Explicit Boundaries

- **Community Attribution:** [@suirindo](https://github.com/suirindo) ([PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2)) is credited in `CHANGELOG.md`, `README.md`, `STATUS.md`, and `docs/releases/v0.5.0.md`.
- **Open Community Issues Preserved:** Issues `#1`, `#3`, `#4`, `#5`, `#6`, and `#7` remain open and unassigned for external contributors.
- **Honest Boundaries:** Windows virtual `COMx` PTYs and electrical RS-232/RS-485 physics remain unsupported; C# (`NModbus`) and Java (`digitalpetri/modbus`) remain evaluated-only; finite 60-minute/10-minute soaks provide strong empirical stability evidence for tested workloads without claiming absolute proof against leaks under unseen multi-day workloads; `v0.5.0` enforces strict `extra="forbid"` config validation as documented in `CHANGELOG.md` and `docs/releases/v0.5.0.md`.
