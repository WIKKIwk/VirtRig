# VirtRig Language-Independent Control API — Architecture Proposal

**Status:** Proposed (Pre-Implementation Design)  
**Date:** 2026-12-07  
**Companion ADR:** [`docs/decisions/ADR-0004-control-api-architecture.md`](decisions/ADR-0004-control-api-architecture.md)

---

## 1. Motivation & Polyglot Problem Statement

VirtRig virtual devices already bind real OS TCP sockets (`127.0.0.1:<port>`) and POSIX PTYs (`/dev/pts/N`, `/dev/ttysNNN`), allowing unmodified client applications written in **Rust, Go, Java, C#, JavaScript/TypeScript, C++, PHP, or Python** to talk to virtual PLCs and scales directly.

However, test suites written in non-Python languages currently lack a lightweight, language-independent way to:
1. Discover dynamically assigned ephemeral ports (`port: 0`) and PTY paths.
2. Mutate virtual device state (`set_state`, `reset`) mid-test.
3. Inject, inspect, and clear transport/protocol faults dynamically (`connection_refused`, `delay`, `protocol_error`, `drop_response`).
4. Trigger scenarios and assert recorded `EventBus` events without embedding Python.

---

## 2. Comparative Architecture Research

We evaluated three established test-infrastructure control planes:

| Reference Tool | Control Plane Pattern | Strengths to Adopt | Pitfalls to Avoid |
| :--- | :--- | :--- | :--- |
| **Shopify Toxiproxy** | Local HTTP/JSON API on `127.0.0.1:8474` (`/proxies`, `/proxies/{name}/toxics`, `POST /reset`), optional `TOXIPROXY_AUTH_TOKEN` | Minimal, predictable REST resources; single `POST /reset` to restore clean state between tests; language-agnostic `curl`-friendly JSON | Unauthenticated by default if misbound to `0.0.0.0`; sidecar management friction (`Shopify/toxiproxy#254`) when forced into a separate container |
| **WireMock** | Admin REST API (`/__admin/mappings`, `/__admin/requests`, `/__admin/scenarios`, `/__admin/reset`) + native **OpenAPI 3.x** spec (`/__admin/docs/`) | Versioned, self-describing OpenAPI spec enabling typed SDK generation in Go/Rust/Java/C#/TS; explicit reset and request-journal queries | Heavy JVM runtime; HTTP-only domain model |
| **Mountebank** | HTTP/JSON imposter API (`POST /imposters`, `DELETE /imposters`) | Declarative JSON startup & teardown per test | Arbitrary JavaScript injection predicates create RCE risks if exposed |

**Design synthesis for VirtRig:**
- Adopt **Toxiproxy's** crisp, minimal REST lifecycle & `POST /v1/reset` semantics.
- Adopt **WireMock's** native **OpenAPI 3.1** specification (`GET /v1/openapi.json`) generated directly from VirtRig's existing **Pydantic v2** schemas.
- **Reject** arbitrary code execution / script injection over HTTP (strictly declarative Pydantic-validated payloads only).
- **Keep optional & embedded:** runs on the **same `asyncio` event loop** as `SimulationEngine` when explicitly enabled (`virtrig run profile.yaml --control-port 8475`), requiring zero extra containers and zero new mandatory core dependencies.

---

## 3. Optional Dependency Evaluation (Live PyPI & OSV Audit, 2026-12-07)

Core `virtrig` MUST retain its minimal runtime dependency set (`pydantic`, `PyYAML`, `pymodbus`). The Control API will live behind an optional extra: `pip install "virtrig[api]"`.

| Candidate Stack | Latest PyPI Version (Date) | License | Transitive/Declared Reqs | OSV Vulns | Assessment |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **`starlette` + `uvicorn`** | `1.10.0` (2026-10-24) / `0.55.0` (2026-11-28) | `BSD-3-Clause` / `BSD-3-Clause` | 9 / 8 | `0` / `0` | **Recommended (`virtrig[api]`):** Minimal, actively maintained ASGI 3.0, native SSE streaming (`StreamingResponse`), zero overlap with existing Pydantic v2 models, Apache-2.0 compatible. |
| `fastapi` + `uvicorn` | `0.165.2` (2026-12-05) / `0.55.0` | `MIT` / `BSD-3-Clause` | 45 / 8 | `0` / `0` | Viable alternative; auto-wires Swagger UI, but brings larger optional dependency surface than needed for a small local control plane. |
| `aiohttp` | `3.14.5` (2026-10-11) | `Apache-2.0 AND MIT` | 13 | `0` | Solid async HTTP server, but lacks native ASGI / OpenAPI conventions. |
| Python stdlib `http.server` / raw `asyncio` HTTP | Stdlib | `PSF-2.0` | 0 | `0` | **Rejected:** Writing a custom HTTP/1.1 parser + chunked/SSE encoder violates VirtRig's "reuse proven libraries" principle and invites HTTP smuggling/parsing bugs. |

---

## 4. Proposed REST & Event Streaming API (`/v1`)

All endpoints accept and return `application/json` (except SSE streaming) and validate inputs using VirtRig's existing Pydantic v2 models (`FaultRuleConfig`, `ScenarioConfig`, etc.).

### 4.1 Endpoints

| Method | Path | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET` | `/v1/health` | Liveness, VirtRig version, running device count, uptime | `200` |
| `GET` | `/v1/openapi.json` | Machine-readable OpenAPI 3.1 schema (auto-generated from Pydantic v2) | `200` |
| `POST` | `/v1/reset` | Clear all faults, restore availability/listeners, and reset all device states to initial snapshots | `200` |
| `GET` | `/v1/devices` | List all registered devices, bound addresses (`host:port` or PTY path), protocol, availability, active connections | `200` |
| `GET` | `/v1/devices/{device_id}` | Inspect single device metadata & bound endpoint | `200`, `404` |
| `POST` | `/v1/devices/{device_id}/start` | Start stopped device | `200`, `404` |
| `POST` | `/v1/devices/{device_id}/stop` | Stop running device cleanly | `200`, `404` |
| `POST` | `/v1/devices/{device_id}/restart` | Stop and restart device | `200`, `404` |
| `PATCH` | `/v1/devices/{device_id}/transport` | Toggle `available` and/or `refusing_connections` (OS-level `ConnectionRefusedError`) | `200`, `404`, `422` |
| `POST` | `/v1/devices/{device_id}/disconnect` | Abruptly disconnect all active client connections (`abrupt: true|false`) | `200`, `404` |
| `GET` | `/v1/devices/{device_id}/state` | Read current `DeviceStateStore.snapshot()` | `200`, `404` |
| `PATCH` | `/v1/devices/{device_id}/state` | Atomically update device state keys (`source="api"`) | `200`, `404`, `422` |
| `POST` | `/v1/devices/{device_id}/state/reset` | Reset device state (re-initializing Modbus/MT-SICS tables via `STAB-1`/`STAB-2` fix) | `200`, `404` |
| `GET` | `/v1/faults` | List active fault rules and historical trigger counts | `200` |
| `POST` | `/v1/faults` | Inject/replace a validated `FaultRuleConfig` | `201`, `422` |
| `DELETE` | `/v1/faults/{fault_id}` | Remove fault rule and restore cleared lifecycle faults | `200`, `404` |
| `DELETE` | `/v1/faults` | Clear all fault rules (optional `?device_id=...`) | `200` |
| `GET` | `/v1/scenarios` | List configured scenario names | `200` |
| `POST` | `/v1/scenarios/{name}/run` | Execute a named scenario and return `ScenarioExecutionReport` JSON | `200`, `404`, `409` |
| `GET` | `/v1/events` | Query bounded `EventBus` history (`?kind=&device_id=&limit=100`, capped at `<= 1000`) | `200` |
| `GET` | `/v1/events/stream` | Live Server-Sent Events (`text/event-stream`) stream of `EventBus` events (`?kind=&device_id=`) | `200`, `503` (cap reached) |

### 4.2 Polyglot Client Example (`curl` / Go / Rust / TS / C# / Java)

```bash
# 1. Discover ephemeral Modbus TCP port from any language test runner
curl -s http://127.0.0.1:8475/v1/devices/plc-1

# 2. Inject OS-level connection refusal mid-test
curl -s -X POST http://127.0.0.1:8475/v1/faults \
  -H "Content-Type: application/json" \
  -d '{"id":"outage","device_id":"plc-1","kind":"connection_refused"}'

# 3. Reset all faults and device state cleanly between test cases
curl -s -X POST http://127.0.0.1:8475/v1/reset
```

---

## 5. Security Defaults, Authentication & Resource Limits

Because hardware test control APIs can disrupt devices or expose simulated traffic metadata, the Control API MUST enforce secure-by-default constraints:

1. **Disabled by default:** `virtrig run` starts **no** HTTP server unless `--control-port <port>` (or explicit Python SDK opt-in) is passed.
2. **Localhost-only binding by default:** `--control-host` defaults strictly to `127.0.0.1`. Binding to any non-loopback address (`0.0.0.0`, LAN IP) is **rejected at startup** unless the user passes BOTH `--allow-remote-control` AND a non-empty bearer token (`--control-token` / `VIRTRIG_CONTROL_TOKEN`).
3. **Optional Bearer Token Authentication:** When `VIRTRIG_CONTROL_TOKEN` (or `--control-token`) is set, every endpoint except `/v1/health` requires `Authorization: Bearer <token>`, verified via constant-time `hmac.compare_digest`.
4. **No TLS built-in (documented honestly):** Intended for local loopback (`127.0.0.1`) CI/developer use; remote access should use SSH port forwarding (`ssh -L 8475:127.0.0.1:8475 ...`) or a TLS-terminating reverse proxy.
5. **Resource limits:**
   - Maximum HTTP request body size: **`1 MiB`** (HTTP `413 Payload Too Large` otherwise).
   - Maximum concurrent SSE streams: **`16`** (HTTP `503 Service Unavailable` when full).
   - Per-SSE subscriber queue: bounded `asyncio.Queue(maxsize=256)`; slow consumers drop oldest events (emitting a `stream.overflow` notice) rather than exhausting server memory.
   - Zero arbitrary file-system read/write or shell execution endpoints.
6. **Cancellation & clean teardown:** Stopping `SimulationEngine` cleanly signals `uvicorn.Server.should_exit = True` and closes all active SSE streams with zero leaked asyncio tasks.
