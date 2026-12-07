## Summary

Briefly describe what this PR changes, why it helps, and link any related issue (e.g., `Closes #3`).

## Contribution Type

- [ ] Device profile / Hardware catalog entry / Documentation / Compatibility evidence *(no core engine changes)*
- [ ] Tests / Independent client example
- [ ] Bug fix / Feature / Protocol adapter

## Lightweight Checklist

*(Check only the items that apply to your change.)*

- [ ] Local verification passed (`uv run pytest -v`, `uv run ruff check .`, `uv run ruff format --check .`).
- [ ] Type checks pass (`uv run mypy src tests`) — *if editing Python code*.
- [ ] Real OS endpoint tests included (loopback TCP, POSIX PTY, or Linux `vcan0`) — *if changing transport, framing, protocol, or faults*.
- [ ] Documentation & explicit unsupported boundaries updated honestly.
- [ ] No elevated privileges, disabled OS security (Secure Boot/HVCI/SIP), or incompatible dependencies introduced.
