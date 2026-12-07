# Verify Microsoft-signed Windows 11 virtual COM providers (`SerialLoom` / WHQL VSP) with Secure Boot + HVCI

**Difficulty:** Advanced  
**Target Expertise:** Windows Systems, C# (`.NET System.IO.Ports`), Python (`pyserial`), Node.js (`serialport`)  
**Recommended GitHub Labels:** `help wanted`, `testing`, `documentation`

---

## Actual Developer Problem
On modern Windows 11 machines with **Secure Boot** and **HVCI (Memory Integrity)** enabled, legacy open-source `com0com` fails to load with Device Manager Error Code 52 unless OS security is weakened via `TESTSIGNING ON`—which VirtRig explicitly forbids. Recent open-source architecture (`RahulP5/SerialLoom` using WHLK-signed `vadimgrn/usbip-win2` + Microsoft's inbox `usbser.sys`, as well as commercial WHQL-signed UMDF2 VSPs) offers a compliant path, and VirtRig's `SerialPortTransport` (`transport.type: serial`) is designed to attach to user-provisioned COM pairs. However, GitHub-hosted `windows-latest` runners do not pre-install third-party signed drivers, so real Windows 11 Secure Boot + HVCI end-to-end verification remains deferred.

## Evidence and Verified Source URLs
- [`docs/research/WINDOWS_VIRTUAL_COM_PROVIDERS.md`](../research/WINDOWS_VIRTUAL_COM_PROVIDERS.md) — Full Milestone 10 security, driver-signing, and licensing audit of `com0com` (`UNSUPPORTED`), `VirtualSerial2`, `usbip-win2`, `SerialLoom`, and commercial WHQL VSPs.
- [`RahulP5/SerialLoom`](https://github.com/RahulP5/SerialLoom) (`MIT`) & [`vadimgrn/usbip-win2`](https://github.com/vadimgrn/usbip-win2) (`BSD-2-Clause`, WHLK-signed via OSSign).
- [`pyserial/pyserial#895`](https://github.com/pyserial/pyserial/issues/895) & [`pymodbus-dev/pymodbus#3109`](https://github.com/pymodbus-dev/pymodbus/issues/3109) — Real Windows serial port close/unplug handle-locking defects (`Access is denied` when pending overlapped writes are not cancelled).
- [`src/virtrig/transport/serial_port.py`](../../src/virtrig/transport/serial_port.py) — Built-in `SerialPortTransport` (`transport.type: serial`).

## Why This Task Matters
Windows industrial and desktop developers urgently need verified, honest, Secure-Boot-compliant guidance proving which virtual COM providers actually work with VirtRig's `transport.type: serial`, whether `COM10+` (`\\.\COM20`) addressing works cleanly, and whether port close/teardown avoids handle locks.

## Current VirtRig Behavior
`SerialPortTransport` works via `pyserial` against any user-provisioned OS serial path (verified on POSIX PTY pairs), and `win-serialloom` is cataloged as `PARTIALLY VERIFIED` in `src/virtrig/hardware/catalog.json` because real Windows 11 Secure Boot + HVCI execution has not yet been performed.

## Relevant Files and Architecture
- `docs/audits/` — Add a concise, evidence-backed verification report (e.g., `WINDOWS_11_SIGNED_VCOM_VERIFICATION.md`) containing exact Windows build, Secure Boot / HVCI status (`Confirm-SecureBootUEFI`, `Get-CimInstance Win32_DeviceGuard`), provider version, and raw client test outputs.
- `src/virtrig/hardware/catalog.json` — Update `win-serialloom` (or verified WHQL provider) `independent_test_evidence` and `verification_status` strictly matching observed results.
- `docs/hardware/SERIAL.md` & `docs/hardware/COMPATIBILITY_MATRIX.md` — Update Windows verification notes accurately.
- `src/virtrig/transport/serial_port.py` — Optional targeted bug fix *only* if real Windows testing uncovers a concrete defect (e.g., `\\.\COM20` normalization or overlapped I/O cleanup).

## Suggested Proven Solution or Reference Implementation
On a personal or lab **Windows 11** host with **Secure Boot = Enabled** and **HVCI / Memory Integrity = Running** (never disable either):
1. Install a Microsoft-signed virtual COM provider (e.g., `SerialLoom` `v0.5.0+` with WHLK-signed `usbip-win2`, or an evaluation WHQL-signed UMDF2 VSP) and provision a linked pair (e.g., `COM20` ↔ `COM21`).
2. Attach VirtRig (`protocol: mt_sics` or `modbus_rtu`, `transport.type: serial`, `port: COM20`) and connect unmodified external clients to `COM21`:
   - Python `pyserial` (`serial.tools.list_ports.comports()` Level 2/3 enumeration + round-trip),
   - `.NET System.IO.Ports` (`SerialPort.GetPortNames()` + round-trip),
   - Node.js `serialport` (`SerialPort.list()` + round-trip).
3. Test rapid disconnect/reconnect and clean teardown (confirming no `Access is denied` lockup as reported in `pyserial#895`) and clean driver uninstall.
4. Submit a PR with reproducible commands, observed pass/fail evidence, and catalog/docs updates.

## Explicit Scope and Non-Goals
- **In scope:** Reproducible verification report, honest pass/fail telemetry (including any limitations or bugs encountered), and catalog/docs updates.
- **Non-goals:** Do **not** bundle any `.sys`/`.exe`/`.msi` driver binaries in VirtRig; do **not** disable Secure Boot, HVCI, or Driver Signature Enforcement; do **not** test unsigned `com0com`.

## Required Environment and Dependencies
- Physical or VM Windows 11 x64/ARM64 machine with Secure Boot and HVCI enabled.
- Python 3.11+ (`virtrig` + `pyserial`), plus `.NET 8 SDK` and/or `Node.js 20+` for cross-language verification.

## Measurable Acceptance Criteria
1. Verification report records exact Windows 11 OS build, Secure Boot = True, HVCI status, provider version, and signature verification (`Get-AuthenticodeSignature` / Driver Store status).
2. Records `list_ports` / `GetPortNames` / `SerialPort.list()` enumeration results (Level 2/3) and real protocol round-trip results (`mt_sics` or `modbus_rtu`) for at least 2 independent clients.
3. Documents teardown/reopen cleanliness and any `usbser.sys` timeout quirks observed.
4. `uv run pytest tests/test_hardware_catalog.py -v` passes if `catalog.json` is updated.

## Required Tests
- Real Windows 11 interactive/scripted test run with logged outputs attached in the audit markdown.
- Standard repo lint & catalog tests (`uv run pytest tests/test_hardware_catalog.py`, `uv run ruff check .`).

## Platform Limitations
- Windows 11 only; cannot be reproduced on GitHub-hosted `windows-latest` without third-party driver installation.

## Security and Privilege Restrictions
- **Mandatory:** Secure Boot and HVCI MUST remain enabled throughout testing. Any provider requiring `TESTSIGNING ON` or disabling Memory Integrity must be rejected as `UNSUPPORTED`.
- VirtRig itself must never invoke driver installers or elevate privileges.
