# [Intermediate] Implement Optional Localhost HTTP/JSON Control API (`virtrig[api]`)

- **Difficulty:** Intermediate
- **Suggested Labels:** `enhancement`, `architecture`, `help wanted`

## Problem Statement
Non-Python test suites (Rust, Go, Java, C#, JavaScript/TypeScript) can connect to VirtRig's real TCP/PTY endpoints, but currently cannot dynamically query bound ephemeral ports, mutate device state, inject/remove faults, or stream events over HTTP during a test run.

## Verified Source References
- `docs/CONTROL_API_PROPOSAL.md` and `docs/decisions/ADR-0004-control-api-architecture.md`.
- [`Shopify/toxiproxy#254`](https://github.com/Shopify/toxiproxy/issues/254) (lightweight control plane vs. heavy sidecars).

## Relevant Source Files
- `src/virtrig/control_api.py` (new)
- `src/virtrig/cli.py` (`--control-host`, `--control-port`, `--control-token`)
- `pyproject.toml` (optional extra `api`)
- `tests/test_control_api.py` (new)

## Implementation Constraints
- **Must remain strictly optional:** zero new mandatory core runtime dependencies.
- Must bind to `127.0.0.1` by default; refuse `0.0.0.0` binding unless an explicit `--allow-remote-control` flag AND `--control-token` bearer token are provided.
- Enforce request body size limits (`<= 1 MiB`) and bounded SSE/NDJSON subscriber queues so slow event consumers cannot exhaust memory.
- Provide an OpenAPI 3.1 schema matching `docs/CONTROL_API_PROPOSAL.md`.

## Acceptance Criteria
- Endpoints for `GET /v1/health`, `GET /v1/devices`, `POST /v1/devices/{id}/start|stop|restart`, `GET/PATCH /v1/devices/{id}/state`, `GET/POST/DELETE /v1/faults`, `POST /v1/scenarios/{name}/run`, and `GET /v1/events/stream` (SSE).
- Clean shutdown cancels all active SSE streams with zero leaked tasks/sockets.

## Required Tests
- Real HTTP integration tests driving a live `SimulationEngine` alongside an independent TCP/Modbus client (fault injection + state mutation + SSE event observation).
- Cross-platform CI passing on Linux, macOS, and Windows.
