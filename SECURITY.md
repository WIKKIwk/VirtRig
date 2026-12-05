# Security Policy

## Supported Versions

VirtRig is currently at pre-1.0 (`v0.2.0`, Milestone 2). Security fixes are applied to the `main` branch.

## Deployment Guidance

VirtRig is a **development and integration testing simulator**. It binds local network sockets (`127.0.0.1` by default) and is **not intended to be exposed on untrusted public networks or production industrial OT networks**.

- Bind to `127.0.0.1` unless operating inside an isolated container or dedicated test VLAN.
- VirtRig loads YAML via `yaml.safe_load` exclusively and never executes arbitrary Python code from YAML device profiles or scenarios.
- Third-party entry-point plugins execute Python code in-process; only install trusted plugin packages.

## Runtime Dependencies

Runtime dependencies are intentionally minimal and audited in CI via [`scripts/audit_licenses.py`](scripts/audit_licenses.py):
- `pydantic` (MIT)
- `PyYAML` (MIT)
- `pymodbus` (BSD-3-Clause)

## Reporting a Vulnerability

Please **do not** report security vulnerabilities in public GitHub issues.

Use GitHub's private Security Advisory reporting mechanism once hosted, including reproduction steps, affected versions, and potential impact. We aim to acknowledge reports within 72 hours.
