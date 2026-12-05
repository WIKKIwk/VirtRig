# Validated Developer Pain Points

> This document validates the problem statement against real evidence from public issue trackers, documentation, and engineering literature. Unverified claims are explicitly excluded.

## 1. Summary of Validated Pain Points

| # | Pain Point | Validation Status | Concrete Evidence |
| :--- | :--- | :--- | :--- |
| P1 | **Hardware scarcity & physical CI bottlenecks ("n+1 board problem")** | Validated | Embedded/HIL CI analyses (Antmicro/Renode, Bitshift Dynamics, Jama Software) document that physical test benches cap parallel CI jobs to the number of connected boards/instruments and suffer from wiring, USB, and power-cycle flakiness. |
| P2 | **Unexpected disconnections & broken reconnection logic** | Validated | `pymodbus-dev/pymodbus` issues [#2326](https://github.com/pymodbus-dev/pymodbus/issues/2326) (serial unplug/reconnect not auto-resuming), [#1654](https://github.com/pymodbus-dev/pymodbus/issues/1654) (read timeouts closing async client connections), and inactivity disconnects demonstrate how fragile client recovery logic is without reproducible disconnect testing. |
| P3 | **TCP stream fragmentation, framing mismatches, and partial reads** | Validated | Both `sinstruments` documentation (fixed-size/delimiter `MessageProtocol` buffering warnings) and `Mountebank` TCP imposter documentation (`endOfRequestResolver` needed because default 1-packet = 1-request breaks on fragmented TCP streams) confirm stream framing bugs are a top failure source. |
| P4 | **Lack of protocol-aware fault injection** | Validated | `Shopify/toxiproxy` [Issue #50 ("Protocol aware toxics")](https://github.com/Shopify/toxiproxy/issues/50) records recurring developer demand to inject application/protocol-specific faults (malformed responses, command-targeted drops) that Layer-4 proxies intentionally cannot perform. |
| P5 | **Non-deterministic, irreproducible failure tests in CI** | Validated | `Shopify/toxiproxy` [PR #610](https://github.com/Shopify/toxiproxy/pull/610) added explicit PRNG seed support specifically because unseeded probabilistic chaos faults produce flaky, non-reproducible CI failures. |
| P6 | **Mock-vs-reality protocol drift** | Validated | `PyVISA-sim` documentation notes static YAML query maps lack realistic timing, noise, and complex state transitions; HIL engineering literature documents that pure in-process mocks hide framing errors, timeouts, and partial packets until deployment on real hardware. |
| P7 | **Licensing, platform, and CI automation barriers** | Validated | Commercial desktop simulators (Witte Modbus Slave trial timeouts, Prosys OPC UA Pro requirement for headless Docker/custom models) and un-licensed or copyleft OSS repos (`jami/ics-mockery` lacking a LICENSE; `sinstruments` under GPL-3.0) block clean adoption in commercial/CI pipelines. |
| P8 | **Difficulty testing multiple heterogeneous devices simultaneously** | Validated | Real applications often talk to multiple instruments concurrently (e.g., a PLC over Modbus TCP + a scale over MT-SICS + a custom TCP controller). Single-protocol tools (`mt-sics-emulator`, `pymodbus`, `diagslave`) force teams to maintain ad-hoc shell scripts and disparate config formats per device. |

---

## 2. Detailed Evidence Analysis

### P1. Hardware Scarcity and Flaky Physical Benches in CI
- **Source evidence:** Antmicro's Renode documentation (`https://renode.io`, `https://github.com/renode/renode`) and HIL CI analyses (`bitshift-dynamics.com`, `jamasoftware.com`) highlight that physical hardware test benches cannot scale horizontally with pull-request volume, suffer from persistent state bleeding across runs (un-reset device state), and fail intermittently due to physical cabling or USB enumeration glitches.
- **Architectural implication for VirtRig:** Every virtual device must start cleanly from a declarative configuration, bind ephemeral local ports (`port: 0`) for parallel test isolation, and tear down deterministically with zero leaked sockets or background tasks.

### P2. Connection Instability, Timeouts, and Reconnection Bugs
- **Source evidence:**
  - `pymodbus` [#1654](https://github.com/pymodbus-dev/pymodbus/issues/1654): Unresponsive slave timeouts can trigger unexpected async client socket closure if retry/recovery logic is untested.
  - `pymodbus` [#2326](https://github.com/pymodbus-dev/pymodbus/issues/2326): Physical/link disconnect events require explicit recovery testing; bugs stay hidden during happy-path development.
- **Architectural implication for VirtRig:** First-class faults must include `delay`, `timeout` (silent hang), `drop_response`, `disconnect` (abrupt TCP close/reset), `unavailable` (refusing/closing connections during a downtime window), and explicit **recovery** steps in scenarios so teams can test reconnect loops automatically.

### P3. Stream Framing and Partial/Malformed Payloads
- **Source evidence:**
  - `sinstruments` README (`https://github.com/tiagocoutinho/sinstruments`): Explicitly warns that TCP is a byte stream and naive `read()` calls break on fragmented or coalesced messages, requiring stateful framing buffers.
  - `Mountebank` TCP docs (`https://www.mbtest.org/docs/protocols/tcp`): Highlights the need for custom `endOfRequestResolver` scripts because TCP does not preserve message boundaries.
  - `Toxiproxy` `slicer` toxic (`https://github.com/Shopify/toxiproxy`): Exists specifically to expose client bugs in stream reassembly.
- **Architectural implication for VirtRig:** Framing must be a first-class configurable layer (delimiter-based such as `\r\n`/`\n`, length-prefixed binary frames, fixed-length frames, or raw chunks), and fault injection must support **partial responses** (chunked/truncated writes with inter-chunk delays) and **malformed payloads** (corrupted bytes or invalid protocol responses).

### P4 & P5. Protocol-Aware & Reproducible Fault Injection
- **Source evidence:**
  - `Shopify/toxiproxy` [#50](https://github.com/Shopify/toxiproxy/issues/50): Users want faults scoped to specific logical requests/messages, not blind TCP stream destruction.
  - `Shopify/toxiproxy` [PR #610](https://github.com/Shopify/toxiproxy/pull/610): Deterministic seeding is essential so a CI failure on Tuesday can be replayed identically on a developer's laptop.
- **Architectural implication for VirtRig:** Fault rules must support deterministic matchers (by device ID, request index/count, command pattern, probability governed by an explicit `random.Random(seed)` instance) and declarative time- or step-driven scenario scripts with an injectable clock.

### P6, P7 & P8. Multi-Device Ergonomics, Statefulness, and Permissive Open Source
- **Source evidence:**
  - `mdcurt/mt-sics-emulator` demonstrates how valuable realistic stateful behavior (settling weights, tare/zero state) is for scale integrations, yet only covers one protocol.
  - `pymodbus` simulator issues around shared vs. non-shared register blocks and sync/async mixing highlight the importance of clean, isolated device state management and pure `asyncio` boundaries.
  - `jami/ics-mockery` (no license) and commercial Modbus/OPC UA tools show why a transparent, permissive OSI license and zero-cost headless CI execution are decisive adoption factors.

---

## 3. Pain Points Explicitly Deferred Beyond Milestone 1

To prevent over-engineering and honor incremental delivery, the following validated pain points are recognized in our architecture and roadmap (`docs/ROADMAP.md`), **not** prematurely implemented in Milestone 1:
- Cross-platform OS virtual serial port (PTY / COM port) fragility — scheduled for a dedicated Serial/PTY transport milestone after TCP core hardening.
- Modbus TCP and MT-SICS virtual scale adapters — specifications documented in `docs/research/PROTOCOL_SOURCES.md`; scheduled for Milestone 2 immediately following Milestone 1 verification.
- Visual browser UI (Postman-like workbench in TypeScript/React) — decoupled from the headless core; scheduled after core API & event stream stabilization.
