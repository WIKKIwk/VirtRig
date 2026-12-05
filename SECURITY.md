# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `0.3.x` (Release Candidate / `main`) | Yes |
| `< 0.3.0` | No (upgrade to latest) |

## Threat Model & Safe Deployment

VirtRig is a **local development and CI testing simulator**. It binds local loopback sockets (`127.0.0.1` by default) and is **not designed to be exposed on untrusted public networks or production OT/industrial control networks**.

- Bind to `127.0.0.1` unless running inside an isolated container or dedicated test network.
- VirtRig parses YAML strictly with `yaml.safe_load` and never executes arbitrary Python code from YAML profiles or scenarios.
- Third-party entry-point plugins execute Python code in-process; install only reviewed, trusted plugin packages.

## Dependency & Vulnerability Hygiene

Runtime dependencies are minimal and audited for both license compatibility (`scripts/audit_licenses.py`) and known vulnerabilities (OSV database):
- `pydantic` (MIT)
- `PyYAML` (MIT)
- `pymodbus` (BSD-3-Clause)

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, submit a private report via GitHub Security Advisories:
- https://github.com/WIKKIwk/VirtRig/security/advisories/new

Include:
1. A clear description of the vulnerability and affected component.
2. Minimal steps to reproduce.
3. Potential impact and any suggested remediation.

We aim to acknowledge security reports within **72 hours** and coordinate a fix before public disclosure.
