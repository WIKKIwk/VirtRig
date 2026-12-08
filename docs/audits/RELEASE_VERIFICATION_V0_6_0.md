# VirtRig `v0.6.0` Post-Publication Verification Audit

**Verification Date:** 2026-12-08 (UTC)  
**Release Tag & Commit:** `v0.6.0` → [`fa1409d96efcd6ce72bef789f31b92d0e68e149f`](https://github.com/WIKKIwk/VirtRig/commit/fa1409d96efcd6ce72bef789f31b92d0e68e149f)  
**PyPI Stable Release:** <https://pypi.org/project/virtrig/0.6.0/> (`pip install virtrig`, no `--pre` required)  
**GitHub Stable Release (`Latest`):** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0>  
**Documentation Portal:** <https://wikkiwk.github.io/VirtRig/> (linked in PyPI `Documentation` project URL)

---

## 1. Pre-Release Audit & Confirmed Defect Fixed Prior to Tagging

During pre-release review of Milestones 9–13 and external PR [#22](https://github.com/WIKKIwk/VirtRig/pull/22) ([@Tarun160706](https://github.com/Tarun160706)), an audit of runtime and Python SDK code paths identified a validation parity gap:

- **Defect:** PR `#22` protected `virtrig validate` against `null` `serial.port` / `socketcan.interface` and malformed transport options, but `ComponentRegistry.with_defaults()` in `src/virtrig/registry.py` still coerced `port=str(cfg.options.get("port", ""))` and `interface=str(cfg.options.get("interface", ""))` (`None` → `"None"`) and called raw `int(...)` / `pack_can_filters(...)` without rejecting `bool` or non-sequence values. As a result, `SimulationEngine`, `SimulationHarness`, `SyncSimulationHarness`, and `virtrig run` could still accept `"None"` or raise uncaught `TypeError` tracebacks.
- **Minimal Fix (`f72e111`):** Enforced strict validation inside `SerialPortTransport.__init__`, `SocketCanTransport.__init__`, `pack_can_filters`, `PosixPtyTransport.__init__`, and `ComponentRegistry.with_defaults()` so CLI (`validate`, `run`, `scenario`), runtime, and SDK callers share a single validation boundary. Added **21** runtime/SDK and `virtrig run` parity regression tests in `tests/test_config_validation.py` while preserving all **17** tests contributed by `@Tarun160706` (`150 passed, 2 skipped` total).

---

## 2. Pre-Tag Verification Matrix (Exact Release Commit `fa1409d`)

| Verification Check | Target / Run | Result |
| :--- | :--- | :--- |
| Cross-Platform CI Matrix (`ubuntu`/`macos`/`windows` × Python `3.11`/`3.12`/`3.13`, Lint/Mypy, License/Security Audit, Build/Clean Install, Docker Smoke) | GitHub Actions Run [`#47973499059`](https://github.com/WIKKIwk/VirtRig/actions/runs/47973499059) | **13 / 13 PASSED** |
| Independent Cross-Language Interoperability (5-language TCP, 7-language POSIX PTY serial, live Linux `vcan0` `can-utils` + `python-can 4.6.1`, Tutorial 3) | GitHub Actions Run [`#47973498863`](https://github.com/WIKKIwk/VirtRig/actions/runs/47973498863) | **2 / 2 PASSED** |
| Documentation Portal Verification & GitHub Pages Deployment | GitHub Actions Run [`#47973499044`](https://github.com/WIKKIwk/VirtRig/actions/runs/47973499044) | **2 / 2 PASSED** |
| Local Lint, Typecheck & Full Test Suite | `ruff check`, `ruff format --check`, `mypy src tests` (`66` files), `mypy scripts/...` (`2` files), `pytest -q` | **PASS (`150 passed, 2 skipped`)** |
| License & OSV Vulnerability Audit | `scripts/audit_licenses.py`, `scripts/audit_security.py` | **PASS (`6` permissive runtime pkgs, `0` CVEs, `0` leaks)** |
| Runtime Dependency Isolation | Wheel `METADATA` inspection | **PASS** (`pydantic`, `pymodbus`, `pyyaml` only; `zensical` absent) |

---

## 3. Publication & Artifact Integrity (`GitHub == PyPI == SHA256SUMS.txt`)

- **PyPI Trusted Publishing (OIDC):** GitHub Actions Run [`#47973850066`](https://github.com/WIKKIwk/VirtRig/actions/runs/47973850066) (`2 / 2` `completed/success` on tag `v0.6.0`).
- **GitHub Stable Release:** [`v0.6.0`](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0) (`prerelease: false`, marked `Latest`).
- **PyPI Metadata Check:** `https://pypi.org/pypi/virtrig/json` reports `version: "0.6.0"` and `Documentation: "https://wikkiwk.github.io/VirtRig/"`.

| Artifact | Size (Bytes) | Verified SHA-256 (`OIDC == PyPI == GitHub == SHA256SUMS.txt`) |
| :--- | ---: | :--- |
| `virtrig-0.6.0-py3-none-any.whl` | `125,824` | `bd4a82f21c1cdaf41dc39b3c94416acf0cc9c3edc188538f22f0870f353fa0a1` |
| `virtrig-0.6.0.tar.gz` | `477,639` | `653a79a069c7dc7061fa5bb432e380a0a15c040e30ba976d347fc9c1928d0b16` |
| `SHA256SUMS.txt` | `184` | Verified on GitHub Release |

---

## 4. Independent Isolated Post-Publication Acceptance Tests

All post-publication checks were executed from a clean working directory completely outside the source repository using newly created Python 3.12 virtual environments and live PyPI (`--no-cache-dir`):

| Test Scenario | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| **Fresh Stable Install (no `--pre`)** | `pip install --no-cache-dir virtrig` | Installed **`virtrig 0.6.0`** (`virtrig.__file__` confirmed inside isolated venv) |
| **CLI & Catalog Integrity** | `virtrig --version`, `virtrig plugins --json`, `virtrig init`, `virtrig validate`, `load_hardware_catalog()`, `diagnose_host_hardware()` | `virtrig 0.6.0`; 4 transports (`pty`, `serial`, `socketcan`, `tcp`), 5 protocols, 6 framers; `35` schema `2.0` providers (built-ins at `0.6.0`) |
| **Runtime/SDK Validation Parity** | `SimulationEngine` with `port=None`, `interface=None`, `filters=7` | All rejected cleanly with `ValueError` |
| **Live Real-Endpoint Round-Trips** | Modbus TCP (`pymodbus` client), MT-SICS over POSIX PTY (`os.open`/`termios`), External `SerialPortTransport` over PTY pair | **PASS** (`PYPI_060_SDK_AND_TRANSPORTS_OK`) |
| **`pytest11` Plugin (`Mode.STRICT`)** | `pytest -q -o asyncio_mode=strict` (`virtrig_sync` + `virtrig_harness`) | **2 passed in `0.01s`** |
| **Upgrade `v0.5.0` → `v0.6.0`** | `pip install "virtrig==0.5.0"` → `pip install --upgrade virtrig` | Upgraded cleanly `0.5.0` → **`0.6.0`** |
| **Upgrade `v0.6.0-rc.1` → `v0.6.0`** | `pip install --pre "virtrig==0.6.0rc1"` → `pip install --upgrade virtrig` | Upgraded cleanly `0.6.0rc1` → **`0.6.0`** |

---

## 5. Preserved Platform & Capability Boundaries

`v0.6.0` makes no unverified claims regarding Windows native virtual COM drivers (`com0com` remains `UNSUPPORTED` under Windows 11 Secure Boot/HVCI; live signed third-party Windows VSP testing is tracked in Issue `#19`), local Linux `dummy_hcd` USB CDC ACM Level 3 discovery (Issue `#20`), live 64-byte CAN FD / `vxcan` round-trips (Issue `#14`), or native BLE/USB/HID virtualization (`google/bumble` tracked in Issue `#21`).
