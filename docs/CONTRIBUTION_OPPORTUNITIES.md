# Contribution Opportunities

Below is a focused list of genuine, well-scoped areas where community contributions are welcome. Every item aligns with VirtRig's headless-first architecture and roadmap ([`docs/ROADMAP.md`](ROADMAP.md)).

---

## Good First Contributions

1. **Declarative Device Profiles (`examples/profiles/`):**
   - Add validated YAML profiles + real-TCP tests for common devices using `generic_tcp` or `modbus_tcp` (e.g., ASCII barcode scanner, ZPL-subset label printer status responder, Modbus energy meter register map).
   - *Skills needed:* YAML, basic Python `pytest`. No core engine changes.
2. **Additional Protocol Conformance Edge-Case Tests:**
   - Expand `tests/test_modbus_tcp.py` with boundary tests (e.g., max 125 holding registers, max 123 write-multiple registers, bit-packing boundaries for 9/16/17 coils).
   - Expand `tests/test_mt_sics.py` with negative weights, zero precision (`precision: 0`), and `mg`/`kg` unit tests.
3. **CLI Usability Improvements:**
   - Add `virtrig init <protocol>` command scaffolding a starter YAML profile from `examples/profiles/`.

---

## Intermediate Contributions

4. **JSONL Traffic Trace Export (`virtrig run --trace-out trace.jsonl`):**
   - Subscribe to `EventBus` and write timestamped JSON Lines of `frame.received`, `frame.sent`, `fault.triggered`, and `state.changed` events for offline debugging of CI failures.
5. **Local HTTP/JSON Control API (`virtrig[api]`):**
   - Optional lightweight HTTP API allowing non-Python test runners (Go, C#, Java, Node.js) to query bound ports, inspect device state, and inject/remove faults at runtime.
6. **Virtual Serial / PTY Transport Plugin:**
   - Implement a `Transport` subclass exposing Linux/macOS PTY pairs (with symlink support and clean teardown tests) so existing protocol adapters can run over virtual serial lines.

---

## Protocol Adapter Proposals

Interested in adding a new protocol family (e.g., SCPI, Modbus RTU over PTY, etc.)? Open an issue using the **Protocol Adapter Proposal** template first so we can agree on primary specification sources, supported subset boundaries, and independent client verification before implementation.
