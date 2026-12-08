# Contributing to VirtRig

Thank you for your interest in contributing to VirtRig! VirtRig is licensed under **Apache-2.0** and is built so developers across Python, Rust, C/C++, Go, JavaScript/TypeScript, C#, Java, Linux, Windows, embedded systems, QA, and technical writing can make meaningful contributions **without modifying the simulation core**.

---

## Contribute Without Touching Simulation Core

You do not need deep knowledge of VirtRig's internals to land a valuable PR:

| Contribution Track | Skills | Where to Start |
| :--- | :--- | :--- |
| **Declarative YAML Device Profiles** | YAML, Industrial/Lab protocols, QA | [`docs/CONTRIBUTING_PROFILES.md`](docs/CONTRIBUTING_PROFILES.md) & `examples/profiles/` |
| **Hardware Virtualization Catalog** | Hardware research, JSON, Tech Docs | [Hardware Catalog Instructions](#contributing-to-the-hardware-catalog) & `src/virtrig/hardware/catalog.json` |
| **Platform Compatibility Evidence** | Linux, Windows 11, macOS, Embedded | [`docs/hardware/COMPATIBILITY_MATRIX.md`](docs/hardware/COMPATIBILITY_MATRIX.md) & `docs/audits/` |
| **Independent Cross-Language Clients** | C/C++, Rust, Go, JS/TS, C#, Java | [`scripts/interop/`](scripts/interop/) & [`docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`](docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md) |
| **Protocol Adapter Plugins** | Python, Protocol specs | [`docs/TUTORIAL_FIRST_ADAPTER.md`](docs/TUTORIAL_FIRST_ADAPTER.md) & [`docs/PLUGIN_DEVELOPMENT.md`](docs/PLUGIN_DEVELOPMENT.md) |
| **Tests, CLI, Importers & Core** | Python 3.11+, `asyncio`, `pytest` | Live [`good first issue`](https://github.com/WIKKIwk/VirtRig/labels/good%20first%20issue) & [`help wanted`](https://github.com/WIKKIwk/VirtRig/labels/help%20wanted) issues |

Browse all curated tasks in [`docs/CONTRIBUTION_OPPORTUNITIES.md`](docs/CONTRIBUTION_OPPORTUNITIES.md) or directly on [GitHub Issues](https://github.com/WIKKIwk/VirtRig/issues).

---

## Local Development Setup

VirtRig requires **Python 3.11+** (verified on Python 3.11, 3.12, and 3.13 across Linux, macOS, and Windows).

### Option A: `uv` (recommended)

```bash
git clone https://github.com/WIKKIwk/VirtRig.git
cd VirtRig
uv sync --dev
```

### Option B: Standard `pip` (Python 3.11+ and `pip >= 25.1` for PEP 735 `--group`)

```bash
git clone https://github.com/WIKKIwk/VirtRig.git
cd VirtRig
python3.12 -m venv .venv
source .venv/bin/activate   # On Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e . --group dev
```

*(If your `pip` is older than 25.1, upgrade `pip` first or install `pytest pytest-asyncio ruff mypy types-PyYAML` manually after `pip install -e .`.)*

### Verification Commands (Matching GitHub Actions CI)

Run these before opening a pull request (drop `uv run` if using an activated `.venv`):

```bash
uv run pytest -v
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run python scripts/audit_licenses.py
uv run python scripts/audit_security.py
```

> **Windows Contributors (`mypy` platform target):** By default, `mypy` checks against the host OS (`win32` on Windows), which reports missing-attribute errors on POSIX-only stdlib APIs (`pty`, `termios`, `tty`, `os.O_NOCTTY`) used inside POSIX-guarded modules and tests. VirtRig intentionally does **not** force `platform = "linux"` globally in `pyproject.toml` so Windows-targeted checks remain available via `--platform win32`. On Windows, run mypy with its official [`--platform`](https://mypy.readthedocs.io/en/stable/command_line.html#cmdoption-mypy-platform) flag to match the Ubuntu CI `Lint & Typecheck` job:
>
> ```powershell
> uv run mypy --platform linux src tests
> ```
>
> When editing Windows-specific code paths (for example `src/virtrig/transport/serial_port.py`), you can additionally run `uv run mypy --platform win32 <file.py>` to type-check Win32 branches directly.

For fast iteration on a single test file or case:

```bash
uv run pytest tests/test_mt_sics.py -vv
uv run pytest tests/test_modbus_tcp.py -k "exception" -vv --tb=short
uv run pytest tests/test_hardware_catalog.py -v
```

---

## Contributing to the Hardware Catalog

VirtRig maintains a machine-readable catalog of audited virtual hardware solutions in `src/virtrig/hardware/catalog.json` (schema `2.0`), exposed via `virtrig hardware list|show|doctor`:

1. Verify upstream repository URL, SPDX license, latest version, privilege requirements, driver-signing status, and OS enumeration behavior directly from primary sources.
2. Add or update an entry in `src/virtrig/hardware/catalog.json` including all required schema `2.0` fields (`id`, `name`, `category`, `platforms`, `interfaces`, `source_url`, `latest_version`, `license`, `privileges`, `driver_signing`, `os_enumeration`, `verification_status`, `virtrig_integration`, `capabilities`, `limitations`, `test_procedure`, `last_verified`, `upstream_implementation`, `capability_levels`, `required_dependencies`, `redistribution_restrictions`, `install_instructions`, `detection_procedure`, `independent_test_evidence`).
3. Keep `verification_status` strictly honest: use `VERIFIED` only when live independent execution evidence is recorded; use `PARTIALLY VERIFIED` for source-audited tools not yet executed locally, and `UNSUPPORTED` for tools incompatible with default OS security (e.g., unsigned Windows kernel drivers requiring `TESTSIGNING ON`).
4. Mirror your addition in `docs/hardware/SOLUTION_REGISTRY.md` and the matching category doc under `docs/hardware/`, then verify:
   ```bash
   uv run virtrig hardware list --json
   uv run pytest tests/test_hardware_catalog.py -v
   ```

---

## Preparing a Pull Request & Maintainer Review Expectations

1. **No formal assignment required:** Leave a short comment on an open issue to let others know you are working on it, then fork and create a focused branch (`feat/...`, `fix/...`, `test/...`, `docs/...`).
2. **Keep PRs focused:** Use Conventional Commit prefixes (`feat:`, `fix:`, `test:`, `docs:`, `chore:`) and link the relevant issue (`Closes #...`).
3. **What to expect in review:**
   - Maintainers aim to provide an initial response or review within **48 hours**.
   - First-time external PR workflows require a one-click maintainer CI approval on GitHub Actions; maintainers will run CI after inspecting the diff.
   - Reviews distinguish **blocking issues** (test/lint/typecheck failures, protocol inaccuracies, security/license violations) from optional style suggestions.
   - Maintainers will not push uninvited rewrites to your branch and will preserve your commit authorship and attribution (`README.md`, `CHANGELOG.md`, `STATUS.md`).
   - Thoughtful contributions are welcome regardless of tooling or AI assistance, provided you understand, test, and verify your changes against real OS endpoints.

---

## Pull Request & Quality Standards

1. **Keep core boundaries clean:** Protocol adapters must not bind sockets or duplicate fault logic; extend `ProtocolAdapter` via `virtrig.plugins` ([`docs/TUTORIAL_FIRST_ADAPTER.md`](docs/TUTORIAL_FIRST_ADAPTER.md)).
2. **Real-endpoint tests required:** Transport, framing, protocol, or fault changes must include tests against real local TCP sockets (`127.0.0.1`, ephemeral `port: 0`), POSIX PTYs, or Linux `vcan0`—never mock-only interoperability claims.
3. **Pass the reusable adapter contract suite:** New protocol adapters must call `virtrig.testing.verify_adapter_contract(...)`.
4. **Honest documentation & boundaries:** Cite primary specifications and clearly list both supported features and explicit non-goals.
5. **Deterministic tests & zero resource leaks:** Seed randomized faults explicitly and verify sockets, FDs, and tasks close cleanly.
6. **Least privilege & license hygiene:** Never weaken OS security (Secure Boot, HVCI, SIP), never run `sudo`/`modprobe` inside `src/virtrig/`, and ensure any new dependency passes `scripts/audit_licenses.py` (Apache-2.0 compatible) and `scripts/audit_security.py`.

## Code of Conduct

All contributors and maintainers follow [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
