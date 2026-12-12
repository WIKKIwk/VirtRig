---
description: "Contribute to VirtRig without modifying core engine code: add YAML device profiles, Hardware Hub entries, cross-language examples, or protocol adapters."
---
# Contributor Guide

VirtRig is licensed under **Apache-2.0** and designed so engineers across Python, C/C++, Rust, Go, JavaScript/TypeScript, C#, Java, Linux, Windows, embedded systems, QA, and technical documentation can contribute meaningfully **without modifying the simulation core**.

## Ways to Contribute

| Track | Skills | Starting Point |
| :--- | :--- | :--- |
| **Hardware Hub & Compatibility Evidence** | Hardware research, Linux/Windows/macOS, JSON | [Contribute to Hardware Hub](hardware-hub.md) |
| **Declarative YAML Device Profiles** | YAML, Industrial/Lab protocols, QA | [`docs/CONTRIBUTING_PROFILES.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/CONTRIBUTING_PROFILES.md) |
| **Independent Cross-Language Clients** | C/C++, Rust, Go, JS/TS, C#, Java | [`scripts/interop/`](https://github.com/WIKKIwk/VirtRig/tree/main/scripts/interop) |
| **Protocol Adapter Plugins** | Python, Official specs | [`docs/TUTORIAL_FIRST_ADAPTER.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/TUTORIAL_FIRST_ADAPTER.md) |
| **Tests, CLI, Importers & Docs** | Python `3.11+`, `pytest`, Markdown | [Live GitHub Issues](https://github.com/WIKKIwk/VirtRig/issues) (`good first issue` / `help wanted`) |

## Local Development Setup & Verification

```bash
git clone https://github.com/WIKKIwk/VirtRig.git
cd VirtRig
uv sync --dev

# Run the exact local checks matching GitHub Actions CI
uv run pytest -v
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run python scripts/audit_licenses.py
uv run python scripts/audit_security.py
```

!!! tip "Windows Contributors (`mypy`)"
    On Windows, `mypy` defaults to `--platform win32`, which flags POSIX-only stdlib modules (`pty`, `termios`, `tty`). Run `uv run mypy --platform linux src tests` to match Ubuntu CI, and optionally `uv run mypy --platform win32 <file.py>` when editing Windows-specific files.

## Maintainer Review Expectations

- No formal issue assignment required—leave a short comment on an open issue to coordinate.
- Maintainers aim to provide initial review within **48 hours**, distinguish blocking CI/spec issues from optional style nits, never overwrite contributor branches uninvited, and preserve full authorship and attribution.
- Browse all 22 currently open community opportunities (including 6 `good first issue` tickets and Virtual Printing Lab tasks `#27`–`#32`) on [GitHub Issues](https://github.com/WIKKIwk/VirtRig/issues) and in [`CONTRIBUTING.md`](https://github.com/WIKKIwk/VirtRig/blob/main/CONTRIBUTING.md).

## External Contributors

Thank you to everyone helping build VirtRig:
- [@suirindo](https://github.com/suirindo) — MT-SICS formatting boundary tests ([PR #8](https://github.com/WIKKIwk/VirtRig/pull/8))
- [@qorud02](https://github.com/qorud02) — Modbus V1.1b3 quantity & bit-packing tests ([PR #9](https://github.com/WIKKIwk/VirtRig/pull/9))
- [@Tarun160706](https://github.com/Tarun160706) — CLI validation diagnostics & 17 regression tests ([PR #22](https://github.com/WIKKIwk/VirtRig/pull/22))
