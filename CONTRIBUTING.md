# Contributing to VirtRig

Thank you for your interest in contributing to VirtRig! VirtRig is licensed under **Apache-2.0** and is designed so developers and hardware engineers can add device profiles, protocol adapters, and fault models cleanly without modifying the simulation core.

---

## Quick Ways to Contribute

1. **Browse open contributor tasks:** Check live [`good first issue`](https://github.com/WIKKIwk/VirtRig/labels/good%20first%20issue) and [`help wanted`](https://github.com/WIKKIwk/VirtRig/labels/help%20wanted) issues or read [`docs/CONTRIBUTION_OPPORTUNITIES.md`](docs/CONTRIBUTION_OPPORTUNITIES.md).
2. **Add a YAML device profile** (no Python core changes required): see [`docs/CONTRIBUTING_PROFILES.md`](docs/CONTRIBUTING_PROFILES.md).
3. **Build a new protocol adapter**: follow the 10-minute walkthrough in [`docs/TUTORIAL_FIRST_ADAPTER.md`](docs/TUTORIAL_FIRST_ADAPTER.md) and reference [`docs/PLUGIN_DEVELOPMENT.md`](docs/PLUGIN_DEVELOPMENT.md).
4. **Report bugs or real-world hardware quirks**: open an issue using the GitHub issue templates.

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

Run the full local verification suite (matching GitHub Actions CI) before opening a pull request:

```bash
uv run pytest -v
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests examples scripts
uv run python scripts/audit_licenses.py
uv run python scripts/audit_security.py
```

*(When using Option B with an activated `.venv`, run the same commands without the `uv run` prefix.)*

To run a single test file or reproduce one failure quickly during development:

```bash
uv run pytest tests/test_mt_sics.py -vv
uv run pytest tests/test_modbus_tcp.py -k "exception" -vv --tb=short
```

---

## Preparing a Pull Request

1. Create a focused branch from `main`: `git checkout -b feat/your-topic` (or `fix/...`, `test/...`, `docs/...`).
2. Keep commits focused using Conventional Commit prefixes (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).
3. Run the verification commands above and confirm zero test, lint, type, license, or security failures.
4. Open a pull request referencing the relevant issue number (e.g., `Closes #1`) and summarizing what you tested.

---

## Pull Request & Quality Standards

1. **Keep core boundaries clean:** Protocol adapters must not bind sockets or duplicate fault logic; extend `ProtocolAdapter` via `virtrig.plugins`.
2. **Real-network tests required:** Every transport, framing, protocol, or fault change must include tests against real loopback TCP sockets (`127.0.0.1`, ephemeral `port: 0`). Never rely solely on mocked sockets to claim protocol interoperability.
3. **Pass the reusable adapter contract suite:** New protocol adapters must include a test calling `virtrig.testing.verify_adapter_contract(...)`.
4. **Honest protocol documentation:** Cite primary specifications and clearly list both supported commands/function codes and explicitly unsupported features in `docs/protocols/`.
5. **Deterministic tests & zero resource leaks:** Seed randomized faults explicitly and verify sockets/tasks close cleanly.
6. **License hygiene:** Any new runtime dependency must be actively maintained, free of known critical vulnerabilities, and compatible with Apache-2.0 (checked by `scripts/audit_licenses.py`).

## Code of Conduct

All contributors and maintainers follow [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
