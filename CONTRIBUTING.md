# Contributing to VirtRig

Thank you for your interest in contributing to VirtRig! VirtRig is licensed under **Apache-2.0** and is designed so developers and hardware engineers can add device profiles, protocol adapters, and fault models cleanly without modifying the simulation core.

---

## Quick Ways to Contribute

1. **Add a YAML device profile** (no Python core changes required): see [`docs/CONTRIBUTING_PROFILES.md`](docs/CONTRIBUTING_PROFILES.md).
2. **Build a new protocol adapter**: follow the 10-minute walkthrough in [`docs/TUTORIAL_FIRST_ADAPTER.md`](docs/TUTORIAL_FIRST_ADAPTER.md) and reference [`docs/PLUGIN_DEVELOPMENT.md`](docs/PLUGIN_DEVELOPMENT.md).
3. **Pick a well-defined starter or intermediate task**: see [`docs/CONTRIBUTION_OPPORTUNITIES.md`](docs/CONTRIBUTION_OPPORTUNITIES.md).
4. **Report bugs or real-world hardware quirks**: open an issue using the GitHub issue templates.

---

## Local Development Setup

VirtRig targets **Python 3.11+** and uses [`uv`](https://docs.astral.sh/uv/) (recommended) or standard `pip`.

```bash
git clone https://github.com/WIKKIwk/VirtRig.git
cd VirtRig
uv sync --dev
```

Run the full local verification suite before opening a pull request:

```bash
uv run pytest -v
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests examples scripts
uv run python scripts/audit_licenses.py
```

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
