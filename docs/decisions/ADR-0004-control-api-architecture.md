# ADR-0004: Optional Localhost HTTP/JSON Control API (`virtrig[api]`)

- **Status:** Proposed (Awaiting Maintainer Review before Implementation)
- **Date:** 2026-12-07
- **Context:** Milestone 6 — Language-Independent Control API Research

## Context
VirtRig's core simulation engine runs natively on Python `asyncio` and exposes real OS TCP sockets and POSIX PTYs usable from any programming language. Non-Python integration test suites (Rust, Go, Java, C#, JavaScript/TypeScript, PHP) need a lightweight, standard way to query ephemeral endpoints, mutate virtual device state, inject/clear faults, and inspect events at runtime without embedding Python.

## Decision
1. Keep the core `virtrig` package **free of any HTTP/web framework dependencies** (preserving `pydantic`, `PyYAML`, `pymodbus` only).
2. Provide an **optional** Control API under the package extra `virtrig[api]` built on **`starlette` (`BSD-3-Clause`) + `uvicorn` (`BSD-3-Clause`)**, reusing VirtRig's existing **Pydantic v2** schemas for request validation and **OpenAPI 3.1** spec generation (`GET /v1/openapi.json`).
3. Bind strictly to `127.0.0.1` by default, disabled unless explicitly opted in (`--control-port`), and require both `--allow-remote-control` and a bearer token (`VIRTRIG_CONTROL_TOKEN`) for any non-loopback bind.
4. Enforce strict resource bounds (`1 MiB` max request body, max `16` concurrent SSE subscribers, `256`-event per-subscriber queue) and never expose arbitrary filesystem or code-execution endpoints.

## Alternatives Considered
- **Custom stdlib HTTP/1.1 parser on `asyncio`:** Rejected — violates reuse-proven-libraries discipline and risks HTTP parsing/chunking edge-case vulnerabilities.
- **Mandatory `fastapi` runtime dependency:** Rejected — bloats core install footprint for Python-only users and Docker images.
- **gRPC / Protobuf control plane:** Rejected — higher tooling friction (`protoc`, generated stubs) compared to universal HTTP/JSON + OpenAPI 3.1 + SSE (`curl`, stdlib HTTP clients in every language).

## Consequences
- Zero impact on existing Python SDK / `pytest` / CLI users who do not install `virtrig[api]`.
- Enables clean polyglot test suites (Go, Rust, Java, C#, TypeScript) and future optional visual workbenches without coupling UI concerns into `SimulationEngine`.
- Implementation will proceed only after this ADR is accepted (tracked in local issue draft `docs/issues/05-intermediate-control-api-optional-extra.md`).
