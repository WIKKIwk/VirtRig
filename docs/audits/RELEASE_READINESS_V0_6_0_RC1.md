# Release Readiness Audit — VirtRig `v0.6.0-rc.1` (`virtrig==0.6.0rc1`)

**Date:** 2026-12-07 (UTC)  
**Target Version:** `0.6.0rc1` (Git tag `v0.6.0-rc.1` — **NOT yet tagged or published; awaiting explicit maintainer approval**)  
**Published Stable Baseline:** `v0.5.0` (`virtrig==0.5.0`)

---

## 1. Release Scope (Milestones 9–11)

`v0.6.0rc1` packages verified capabilities added on `main` since `v0.5.0` with **zero new required runtime dependencies**:
- **Virtual Hardware Knowledge Base & Machine-Readable Catalog (`schema 2.0`, `35` providers):** Bundled `virtrig/hardware/catalog.json` accessible via `virtrig hardware list|doctor|show` and `virtrig.hardware`.
- **6-State Host Hardware Diagnostics (`virtrig hardware doctor`):** Read-only detection (`verified_in_environment`, `available`, `installed`, `missing_prerequisite`, `documented`, `unsupported`) with zero privilege escalation.
- **External Serial Port Attachment (`transport.type: serial`, `SerialPortTransport`):** Stdlib-only attachment to user-provisioned POSIX (`/dev/ttyGS*`, `/dev/tnt*`) and Windows (`\\.\COMx`) serial endpoints.
- **Linux SocketCAN Transport (`transport.type: socketcan`, `SocketCanTransport`):** Stdlib-only `AF_CAN`/`CAN_RAW` transport supporting Classical CAN (`16`-byte), CAN FD (`72`-byte), and `CAN_RAW_FILTER`, with physical-interface refusal by default (`allow_physical: false`).
- **POSIX PTY Ownership Hardening & 7-Language Transparent Serial Interop:** Non-symlink overwrite protection, atomic FD rollback, and verified zero-VirtRig-import clients across Python, C11, Rust, Go, Node.js, C#, and Java.
- **Three Verified Practical Tutorials (`docs/tutorials/`, `examples/tutorials/`, `tests/test_tutorials.py`):** Modbus TCP without a physical PLC, serial MT-SICS weighing scale over POSIX PTY, and Linux SocketCAN `vcan0` integration testing.
- **External Contributor Conformance Tests:** Modbus V1.1b3 quantity and LSB-first bit-packing tests contributed by [@qorud02](https://github.com/qorud02) ([PR #9](https://github.com/WIKKIwk/VirtRig/pull/9), closing [#1](https://github.com/WIKKIwk/VirtRig/issues/1)).

---

## 2. Pre-Release Technical Audit Findings & Fixes

| Audit Area | Result | Evidence / Fix Applied |
| :--- | :---: | :--- |
| **Windows Serial Handle Lifecycle (`src/virtrig/transport/serial_port.py`)** | **2 Defects Found & Fixed (`V06-1`, `V06-2`)** | **V06-1:** Added `_configure_kernel32_prototypes(kernel32)` setting explicit `argtypes` and `CreateFileW.restype = ctypes.c_void_p` so 64-bit Windows `INVALID_HANDLE_VALUE` detection and handles > 2³¹ are never truncated to 32-bit `c_int`. **V06-2:** Added `CancelIoEx(handle, None)` in `stop()` prior to thread join and `CloseHandle` to unblock stalled/unplugged virtual COM I/O cleanly. Regression test added in `tests/test_serial_port_transport.py`. |
| **POSIX Serial Endpoint Ownership (`src/virtrig/transport/pty.py`)** | **Verified Clean** | Tracks `_created_symlink`, refuses to unlink non-symlink user files (`FileExistsError`), rolls back `master_fd`/`slave_fd` atomically on startup failure, removes event loop reader before `feed_eof()`/`os.close()`. |
| **SocketCAN Classical & CAN FD Boundaries (`src/virtrig/transport/socketcan.py`)** | **Verified Clean** | Enforces Linux `AF_CAN`, verifies `/sys/class/net` `ARPHRD_CAN=280`, refuses non-virtual physical CAN (`can0`) with `PermissionError` unless `allow_physical=True`, verifies `IFF_UP` and `MTU >= 72` for `can_fd=True`, validates exact frame sizes `(16,)` vs `(16, 72)`, never runs `modprobe`/`ip link`. |
| **Unsupported Provider Behavior (`src/virtrig/hardware/doctor.py`, `catalog.json`)** | **Verified Clean** | `win-com0com` and `macos-driverkit-usb` marked `UNSUPPORTED`; `win-vigembus` marked `NOT APPLICABLE` (archived); `PosixPtyTransport` raises clear `RuntimeError` on Windows; `SocketCanTransport` raises clear `RuntimeError` on macOS/Windows. |
| **Backward Compatibility & Config Schema** | **Verified Clean** | Additive-only changes relative to `v0.5.0`; all `v0.5.0` profiles, strict `extra="forbid"` rules, `pytest11` fixtures, and CLI commands remain unchanged. |
| **Package Inclusion of `catalog.json`** | **Verified Clean** | Confirmed `virtrig/hardware/catalog.json` bundled inside built `.whl` (`51` files) and `src/virtrig/hardware/catalog.json` inside `.tar.gz` (`224` files); `importlib.resources` loader succeeds from isolated install outside the repo checkout. |
| **Documentation & Installation Accuracy** | **Verified Clean** | `README.md` explicitly distinguishes current PyPI stable `v0.5.0` from `v0.6.0rc1`/`main` capabilities (`virtrig hardware`, `serial`, `socketcan`) and never claims unverified native Windows COM support. |

---

## 3. Built Artifact Metadata & SHA-256 Checksums (Local Build Verification)

Built cleanly via `uv build` from the `v0.6.0rc1` working tree (prior to publication; final published artifacts will be built reproducibly by `.github/workflows/release.yml` via PyPI Trusted Publishing once approved):

| Artifact | Size (bytes) | Files | `catalog.json` Verified | SHA-256 |
| :--- | :---: | :---: | :---: | :--- |
| `virtrig-0.6.0rc1-py3-none-any.whl` | `125,087` | `51` | Yes (`virtrig/hardware/catalog.json`) | `ef7cbef60d20cc35f75ef3761328c9abde160130644824cbb0a267725c05a44c` |
| `virtrig-0.6.0rc1.tar.gz` | `396,121` | `225` | Yes (`src/virtrig/hardware/catalog.json`) | `2446038dd8f2808bcb35873c2091ded13dbab50ab4b521e48d83e7d01f0455bc` |

### Independent Packaging & Upgrade Verification (Isolated Venvs Outside Repo)
1. **Clean Wheel Install (`venv_whl`, Python 3.12):** `virtrig 0.6.0rc1`, `transports: pty, serial, socketcan, tcp`, `virtrig hardware list --json` (`35` solutions), `virtrig hardware doctor --json` (`macos`, `13` provider diagnostics), `virtrig hardware show virtrig-socketcan` (`latest_version: 0.6.0rc1`), `virtrig init modbus_tcp` + `virtrig validate` → **PASSED**.
2. **Clean Sdist Build & Install (`venv_sdist`, Python 3.12):** Built from `virtrig-0.6.0rc1.tar.gz` cleanly, `virtrig --version` (`0.6.0rc1`), `35` catalog solutions loaded → **PASSED**.
3. **Upgrade Test (`venv_upg`: PyPI `virtrig==0.5.0` → local `0.6.0rc1` wheel):** `BEFORE_UPGRADE: virtrig 0.5.0` → `AFTER_UPGRADE: virtrig 0.6.0rc1`, `35` catalog solutions loaded cleanly with zero dependency conflicts → **PASSED**.

---

## 4. Remaining Limitations (Disclosed Honestly)

- **Windows 11 Secure Boot + HVCI live COM-pair verification:** Deferred to external community bench ([Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19)). Win32 `ctypes` prototypes and `CancelIoEx` lifecycle are verified via unit tests and Windows CI; live third-party signed driver execution is not claimed.
- **Linux `dummy_hcd` Level 3 USB CDC ACM live hotplug:** Deferred to local Linux host verification ([Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20)) because cloud Azure CI kernels omit `dummy_hcd.ko`.
- **Live 64-byte CAN FD & `vxcan` interop:** Classical CAN on `vcan0` is live-verified in CI; 64-byte CAN FD and `vxcan` namespace verification are tracked in [Issue #14](https://github.com/WIKKIwk/VirtRig/issues/14).

---

## 5. Publication Readiness Decision

**Status: READY FOR MAINTAINER APPROVAL TO PUBLISH `v0.6.0-rc.1`.**  
No Git tag (`v0.6.0-rc.1`) has been created and no package has been uploaded to PyPI. Once approved by the maintainer, push tag `v0.6.0-rc.1` to trigger `.github/workflows/release.yml` (PyPI Trusted Publishing OIDC + GitHub Pre-Release).
