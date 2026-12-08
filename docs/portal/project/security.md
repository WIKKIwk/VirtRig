---
description: "VirtRig security and least-privilege policy: zero driver installs, loopback defaults, physical CAN refusal guardrails, bounded recording, and OSV dependency audits."
---
# Security & Least-Privilege Policy

VirtRig is engineered for safe local development and CI execution with strict security boundaries:

## Core Security Guardrails

1. **Loopback-only defaults:** TCP devices bind `127.0.0.1` by default (never `0.0.0.0`).
2. **Zero privilege escalation:** VirtRig never executes `sudo`, `modprobe`, `ip link`, driver installers, or elevated shell commands from library or CLI code.
3. **Never weaken OS security:** VirtRig explicitly rejects any workflow requiring users to disable **Windows Secure Boot**, **HVCI (Memory Integrity)**, Driver Signature Enforcement (`TESTSIGNING ON`), or **macOS SIP**.
4. **Physical hardware safety guardrails:**
   - `SocketCanTransport` refuses non-virtual physical CAN interfaces (e.g., `can0`) with `PermissionError` unless `allow_physical: true` is explicitly configured.
   - `SerialPortTransport` requires an explicit `port` path and never auto-probes physical serial ports or unlinks external device nodes.
   - `PosixPtyTransport` refuses to overwrite or unlink existing non-symlink user files (`FileExistsError`).
5. **Bounded resources & trace redaction:** `TrafficRecorder` and `import_tshark_json` enforce `max_records`, `max_file_bytes`, and `max_frame_bytes` caps and support regex/hex `RedactionRule` masking.
6. **Automated license & vulnerability hygiene:** Every CI run executes `scripts/audit_licenses.py` (Apache-2.0-compatible runtime dependencies only) and `scripts/audit_security.py` (secret/local-path scanning + live OSV vulnerability checks).

## Reporting a Security Vulnerability

Report security issues privately via [GitHub Security Advisories](https://github.com/WIKKIwk/VirtRig/security/advisories/new) (see [`SECURITY.md`](https://github.com/WIKKIwk/VirtRig/blob/main/SECURITY.md)).
