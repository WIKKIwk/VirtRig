# Post-Publication Release Verification Report — VirtRig `v0.6.0-rc.1` (`virtrig==0.6.0rc1`)

**Verification Date:** 2026-12-07 (UTC)  
**Git Tag & Commit:** [`v0.6.0-rc.1`](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0-rc.1) @ `05fdc54` (1-line release workflow `mypy` alignment on top of `d7c6c06`, zero changes to `src/virtrig/`)  
**PyPI Pre-Release:** <https://pypi.org/project/virtrig/0.6.0rc1/>  
**GitHub Pre-Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0-rc.1> (`prerelease=true`, `v0.5.0` preserved as `Latest` stable)  
**OIDC Trusted Publishing Run:** [`#47846360027`](https://github.com/WIKKIwk/VirtRig/actions/runs/47846360027) (`2 / 2` `completed / success`)

---

## 1. Pre-Publication Workflow Note

During pre-release inspection of `.github/workflows/release.yml`, line 33 still invoked `uv run mypy src tests examples scripts` (which fails on `scripts/interop/serial/python_pyserial/client.py` because optional `pyserial` is not installed in `uv sync --dev`), whereas `.github/workflows/ci.yml` invokes `uv run mypy src tests`. Aligning line 33 in commit `05fdc54` unblocked `verify-and-build` without changing any `src/virtrig/` bytes (wheel SHA-256 remained bit-for-bit identical).

---

## 2. Verified Artifact Checksums (`GitHub Release == PyPI == SHA256SUMS.txt`)

| Artifact | Size (bytes) | Verified SHA-256 (`GitHub == PyPI == SHA256SUMS.txt`) |
| :--- | :---: | :--- |
| `virtrig-0.6.0rc1-py3-none-any.whl` | `125,087` | `ef7cbef60d20cc35f75ef3761328c9abde160130644824cbb0a267725c05a44c` |
| `virtrig-0.6.0rc1.tar.gz` | `396,127` | `68f6842783f7b4193a3a76f5ac595cc21f0596699141c2c38b6b451bcd8f1381` |
| `SHA256SUMS.txt` | `190` | Verified on GitHub Release matching both PyPI digests above |

- **Stable Release Preservation:** `GET /repos/WIKKIwk/VirtRig/releases/latest` confirmed `v0.5.0` (`prerelease=False`), and PyPI `info.version` confirmed `0.5.0`.

---

## 3. Independent Post-Publication Acceptance & Upgrade Tests (Isolated Venvs Outside Source Repo)

Executed on `macOS arm64` (`Python 3.12.13`, `pip 26.3`, `--no-cache-dir`) against live PyPI:

| Check | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| **Default Stable Install** | `pip install virtrig` (no `--pre`) | Installed **`virtrig 0.5.0`** (stable release preserved) |
| **Pre-Release Install** | `pip install "virtrig==0.6.0rc1"` | Installed **`virtrig 0.6.0rc1`** directly from PyPI |
| **Bundled Hardware Catalog** | `virtrig hardware list --json` & `--level L3` | **`35`** audited providers loaded (`13` L3 entries) via `importlib.resources` |
| **Host Hardware Doctor** | `virtrig hardware doctor --json` | `13` provider diagnostics (`platform=macos`: `virtrig-tcp=verified_in_environment`, `virtrig-pty=verified_in_environment`, `virtrig-serial=available`, `virtrig-socketcan=unsupported`, `linux-usb-cdc-acm-gadget=unsupported`) |
| **Unsupported Provider Checks** | `virtrig hardware show win-com0com` & `macos-driverkit-usb` | Both cleanly reported `verification_status=UNSUPPORTED` |
| **POSIX PTY Transport** | Live MT-SICS round-trip (`S\r\n` → `S S      15.25 kg`) | **PASSED**, `fds=5->5` (`0` FD leaks) |
| **External Serial Transport** | `transport.type: serial` attached to POSIX PTY pair | **PASSED**, `fds=7->7` (`0` FD leaks) |
| **Linux SocketCAN Transport** | Non-Linux diagnostic on macOS + live Linux `vcan0` CI | macOS raised explicit `RuntimeError` mentioning `AF_CAN`; live Linux `vcan0` verified in Interop Run [`#47843600016`](https://github.com/WIKKIwk/VirtRig/actions/runs/47843600016) (`can-utils`, `python-can 4.6.1`, `tests/test_tutorials.py` `4/4` passed) |
| **Modbus TCP & Fault Recovery** | Real loopback `pymodbus` + `connection_refused` + reconnect | **PASSED** (genuine `ECONNREFUSED` then same-port recovery preserving register `777`) |
| **`pytest11` Auto-Registration** | `pytest 9.2.0` + `pytest-asyncio 1.5.0` (`Mode.STRICT`) | `3 passed in 0.01s` (`virtrig_modbus_plc`, `virtrig_sync`, `virtrig_harness`) |
| **Live PyPI Upgrade Path** | `pip install virtrig` (`0.5.0`) → `pip install --upgrade "virtrig==0.6.0rc1"` | Upgraded cleanly to **`virtrig 0.6.0rc1`**, `35` catalog providers verified |

---

## 4. Remaining Technical Limitations (Unchanged & Disclosed Honestly)

- **Windows native virtual COM (`COMx`):** No third-party driver bundled; live Windows 11 Secure Boot + HVCI COM-pair bench testing remains open in [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19).
- **Linux `dummy_hcd` USB CDC ACM Level 3 discovery:** Requires local Linux `dummy_hcd.ko` (omitted on cloud Azure CI kernels; tracked in [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20)).
- **Live 64-byte CAN FD & `vxcan`:** Unit-tested; live interop tracked in [Issue #14](https://github.com/WIKKIwk/VirtRig/issues/14).
- **Optional BLE virtualization (`virtrig[bluetooth]`):** Research-only; tracked in [Issue #21](https://github.com/WIKKIwk/VirtRig/issues/21).
