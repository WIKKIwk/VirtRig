# ADR-0002: Python 3.11+ with `asyncio` and Pydantic v2 for the Headless Core

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

VirtRig must simulate multiple concurrent hardware devices over real network connections while remaining accessible to junior and intermediate contributors who want to write device adapters, profiles, and `pytest` integration tests.

## Decision

Build the core simulation engine in **Python 3.11+** using:
- Standard-library **`asyncio`** for concurrent networking and timers.
- **Pydantic v2** for declarative YAML/JSON configuration validation and typed models.
- **PyYAML** for human-friendly device profiles and scenario files.
- **Pytest** (with `pytest-asyncio`) as the primary testing framework.

Defer any Rust or native C extensions until real profiling benchmarks demonstrate a concrete performance bottleneck.

## Alternatives Considered

1. **Python + `gevent` (as used by `sinstruments`):**
   - *Rejected:* Monkey-patching standard library sockets creates subtle compatibility hazards with modern async libraries (`pymodbus` 3.x uses native `asyncio`), complicates debugging, and raises the contributor learning curve.
2. **Go (as used by `toxiproxy` and `ics-mockery`):**
   - *Rejected for core engine:* Excellent concurrency and static binaries, but raises the barrier for Python-centric QA/automation/scientific engineers writing custom protocol plugins and `pytest` fixtures.
3. **Rust:**
   - *Rejected for Milestone 1:* Hardware integration tests typically handle tens to thousands of messages per second per virtual device, well within Python `asyncio` throughput. Rust would significantly slow community adapter contributions without solving a proven bottleneck.

## Consequences

- **Positive:** Native interoperability with `pymodbus` (async), `pytest`, and the broader scientific/automation Python ecosystem; clear typing; minimal runtime dependencies.
- **Trade-off:** Not suitable for microsecond-accurate real-time hardware bus timing or multi-gigabit packet flooding (explicitly documented as out of scope).
