---
description: "Verified solutions for common VirtRig issues: upgrading to v0.6.0, strict YAML schema validation, EADDRINUSE, Windows PTY boundaries, Linux vcan modules, and Node.js RTU framing."
---
# Troubleshooting

Common issues encountered when installing, validating, or running VirtRig—and their verified fixes.

---

## 1. `virtrig hardware` or `transport.type: socketcan` / `serial` Not Found
- **Cause:** You have an older `virtrig==0.5.0` environment installed. Those capabilities were released in stable **`v0.6.0`**.
- **Fix:** Check `virtrig --version` and upgrade to stable `v0.6.0`:
  ```bash
  pip install --upgrade virtrig
  ```

## 2. `ValidationError: Extra inputs are not permitted`
- **Cause:** Since `v0.5.0`, VirtRig enforces strict Pydantic schema validation (`extra="forbid"`) so YAML key typos fail fast instead of being silently ignored (for example, `unit_id: 1` instead of `unit_ids: [1]`, `stable: true` instead of `initial_stable: true`, or `malformed_hex` instead of `malformed_payload_hex`).
- **Fix:** Run `virtrig validate <profile.yaml>` to pinpoint the exact offending key. Open extension maps (`protocol_options` for custom plugins, `initial_state`, `transport.options`, `state_updates`) remain unrestricted.

## 3. `OSError: Address already in use` (`EADDRINUSE`) in Tests or CI
- **Cause:** A static TCP port is already bound by another process or parallel test worker.
- **Fix:** Set `port: 0` in YAML or pass `ephemeral_ports=True` to `SyncSimulationHarness` / `SimulationHarness` (default in `virtrig_sync`), then read the OS-assigned port via `host, port = sim.get_address("<device_id>")`.

## 4. `PosixPtyTransport` Fails on Windows (`RuntimeError`)
- **Cause:** POSIX PTYs (`pty.openpty()`) exist only on Linux and macOS; Windows virtual `COMx` ports require Microsoft-signed kernel drivers.
- **Fix:** Use `transport.type: tcp` (`protocol: modbus_rtu` for RTU-over-TCP, or `mt_sics` over TCP) on Windows CI, run PTY suites under WSL2/Linux containers, or attach `transport.type: serial` (`v0.6.0+`) to a user-installed Microsoft-signed virtual COM pair.

## 5. `pyserial.tools.list_ports.comports()` Does Not List VirtRig PTYs
- **Cause:** Expected OS behavior (**Level 1** endpoint). POSIX PTYs (`/dev/pts/N`, `/dev/ttysNNN`) do not create `/sys/class/tty/*/device` bus parents on Linux or `IOSerialBSDClient` entries on macOS.
- **Fix:** Pass the PTY path (or `transport.options.symlink`) directly to your serial client, or attach `transport.type: serial` to an OS-enumerated Level 2/3 provider (such as Linux `dummy_hcd` USB CDC ACM `/dev/ttyGS0` ↔ `/dev/ttyACM0`).

## 6. `modprobe: FATAL: Module vcan not found` on Linux Cloud VMs
- **Cause:** Minimal cloud kernels (such as Azure `ubuntu-latest`) ship `vcan.ko` inside the extra modules package.
- **Fix:** Install matching kernel extras before provisioning `vcan0`:
  ```bash
  sudo apt-get update && sudo apt-get install -y "linux-modules-extra-$(uname -r)"
  sudo modprobe vcan
  sudo ip link add dev vcan0 type vcan
  sudo ip link set up vcan0
  ```

## 7. `PermissionError: Refusing to attach to non-virtual physical CAN interface`
- **Cause:** By safety design, `SocketCanTransport` refuses physical CAN adapters (such as `can0`) to prevent accidental frame injection onto live vehicles or machinery.
- **Fix:** Use a virtual interface (`vcan0` / `vxcan0`). Only set `transport.options.allow_physical: true` on explicitly isolated, authorized hardware test benches.

## 8. `mypy` Reports ~55 POSIX Errors When Run Natively on Windows
- **Cause:** On Windows, `mypy` defaults to `--platform win32`, flagging POSIX-only stdlib attributes (`pty`, `termios`, `tty`, `os.O_NOCTTY`).
- **Fix:** Match Ubuntu CI using `uv run mypy --platform linux src tests` (documented in [Contributor Guide](../contributing/index.md)).

## 9. Node.js `modbus-serial` RTU-over-TCP Timeouts
- **Cause:** In `modbus-serial`, `connectTcpRTUBuffered()` expects 6-byte Modbus TCP MBAP headers, not raw CRC-16 RTU frames.
- **Fix:** Use `connectTelnet(host, port)` to speak raw Modbus RTU-over-TCP against `protocol: modbus_rtu`.
