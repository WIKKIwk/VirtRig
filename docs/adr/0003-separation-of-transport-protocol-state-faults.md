# ADR-0003: Separation of Transport, Framing, Protocol, State, and Fault Injection

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

Ecosystem research showed two recurring architectural failures:
1. Protocol-blind proxies (`Toxiproxy`) cannot correlate faults with protocol commands or device state.
2. Monolithic single-protocol simulators hardcode socket loops, byte parsing, and device state together, making fault injection, custom transports, and unit testing difficult.

## Decision

Decompose every `VirtualDevice` into five strictly separated collaborators:
1. **`Transport`** — Manages OS sockets/streams, connection lifecycle, and availability gating.
2. **`FrameCodec`** — Extracts discrete frames from continuous byte streams (`delimiter`, `length_prefix`, `fixed_length`, `raw`).
3. **`ProtocolAdapter`** — Translates a complete incoming frame + `DeviceStateStore` into a `ProtocolResponse`. Contains zero socket or fault-injection code.
4. **`DeviceStateStore`** — Isolated, observable device state container accessible to protocol adapters, faults, scenarios, and test assertions.
5. **`FaultInjectionEngine`** — Deterministic rule evaluator (seeded `random.Random` + injectable `Clock`) invoked around frame handling and delivery.

## Consequences

- **Positive:**
  - Protocol adapters are tiny, pure, and trivially unit-testable without sockets.
  - Every fault model (`delay`, `timeout`, `drop_response`, `disconnect`, `malformed_payload`, `partial_response`, `state_change`, `unavailable`) works automatically across **every** protocol adapter (Generic TCP today, Modbus TCP and MT-SICS in Milestone 2, and all community plugins).
  - Adding a new transport (e.g., Serial/PTY or TLS) requires zero changes to existing protocol adapters.
- **Trade-off:** Protocols with variable, protocol-specific framing (such as Modbus TCP's MBAP length header) supply or configure a matching `FrameCodec` alongside their `ProtocolAdapter`.
