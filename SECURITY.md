# Security Policy

## Release channels and security reports

Please report suspected vulnerabilities privately. Include the exact package
version, or the commit ID for a source checkout.

| Channel | Version at the December 2026 review | Where to reproduce |
| --- | --- | --- |
| Stable | [0.6.0](https://pypi.org/project/virtrig/0.6.0/) | Default PyPI installation |
| Pre-release | [0.7.0rc2](https://pypi.org/project/virtrig/0.7.0rc2/) | Explicit opt-in |
| Development | `main` | A checkout identified by its commit ID |

The earlier policy listed `0.3.x` as supported and versions below `0.3.0`
as unsupported. Those entries do not identify the current release candidate.
The release channels above describe available builds. A revised backport window
requires a separate maintainer decision. Reports for older versions should
include the result of retesting on a current build when possible.

## Threat Model & Safe Deployment

VirtRig is a **local development and CI testing simulator**. It binds local loopback sockets (`127.0.0.1` by default) and is **not designed to be exposed on untrusted public networks or production OT/industrial control networks**.

- Bind to `127.0.0.1` unless running inside an isolated container or dedicated test network.
- VirtRig parses YAML strictly with `yaml.safe_load` and never executes arbitrary Python code from YAML profiles or scenarios.
- Third-party entry-point plugins execute Python code in-process; install only reviewed, trusted plugin packages.

## Dependency & Vulnerability Hygiene

The three direct runtime requirements are `pydantic`, `PyYAML` and `pymodbus`.
The [supply-chain audit](docs/audits/SUPPLY_CHAIN_AUDIT.md) describes locked
transitive dependencies, optional printing and IPP packages, build and development
tools, Action pins, license notices and the separate third-party test environments.
Recheck the resolved versions for your own deployment.

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, submit a private report via GitHub Security Advisories:
- https://github.com/WIKKIwk/VirtRig/security/advisories/new

Include:
1. A clear description of the vulnerability and affected component.
2. Minimal steps to reproduce.
3. Potential impact and any suggested remediation.

We aim to acknowledge security reports within **72 hours** and coordinate a fix before public disclosure.
