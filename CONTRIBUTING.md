# Contributing to VirtRig

Thank you for your interest in contributing to VirtRig! VirtRig is licensed under **Apache-2.0** and welcomes new protocol adapters, device profiles, fault models, scenarios, and tests.

## Ways to Contribute

- **Protocol adapters** backed by verifiable primary specifications (no invented commands or undocumented vendor claims).
- **Declarative YAML/JSON device profiles and scenarios** modeling realistic hardware behavior.
- **Fault models, transport plugins, bug fixes, and documentation improvements.**

---

## Development Setup

VirtRig targets **Python 3.11+** and uses `uv` (recommended) or `pip`.

```bash
uv sync --dev
uv run pytest -v
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests examples scripts
uv run python scripts/audit_licenses.py
```

---

## Engineering & Review Standards

1. **No engine changes required for new adapters:** Implement `ProtocolAdapter` using `virtrig.plugins` and register via `ComponentRegistry` or Python entry points.
2. **Pass the reusable adapter contract suite:** Every contributed protocol adapter MUST include a test invoking `virtrig.testing.verify_adapter_contract(...)` over real loopback TCP sockets.
3. **Real network verification:** Protocol and transport features MUST include integration tests using independent clients over real local sockets (`127.0.0.1`, ephemeral `port: 0`). Never rely on mocks as the sole proof of interoperability.
4. **Honest protocol documentation:** Document the verified supported subset, primary specification sources, and explicitly unsupported features in `docs/protocols/`.
5. **Deterministic tests & clean teardown:** Seed randomized faults explicitly and verify zero leaked sockets or asyncio tasks.
6. **Dependency & license hygiene:** New runtime dependencies must be actively maintained and compatible with Apache-2.0 (verified by `scripts/audit_licenses.py`).

## Adapter Development Guide

See [`docs/PLUGIN_DEVELOPMENT.md`](docs/PLUGIN_DEVELOPMENT.md), [`src/virtrig/plugins/template.py`](src/virtrig/plugins/template.py), and [`examples/custom_plugin/sensor_plugin.py`](examples/custom_plugin/sensor_plugin.py).

## Code of Conduct

All contributors and maintainers follow [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
