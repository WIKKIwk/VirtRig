# Manufacturing Batching & Dosing Integration Example

This example demonstrates an **independent manufacturing controller** (`batcher_app.py`, **zero VirtRig imports**) executing synthetic industrial batch work orders across three virtual hardware devices over real OS TCP connections:

1. **MT-SICS Weighing Scale (`batch-scale`)** — tare (`T`), stable weight reading (`S`), and transmission error (`ET`) recovery.
2. **Modbus TCP Hopper/Valve PLC (`hopper-plc`)** — atomic multi-register batch commit (FC `0x10`), word-swapped `CDAB` `FLOAT32` dispensed weight, safety valve coil (`0`), and a PLC-side monotonic sequence fence (`LAST_COMMITTED_SEQ`).
3. **Modbus RTU-over-TCP Mixer Controller (`mixer-rtu`)** — RPM setpoint + batch sequence synchronization with `FramerType.RTU` CRC-16.

## Real-World Failures & Invariants Verified

- **Scale transmission error (`ET`)** during Batch 1 -> controller retries cleanly.
- **Response dropped AFTER PLC atomic commit (`FC 0x10`)** during Batch 2 -> controller retries, reads `LAST_COMMITTED_SEQ` from the PLC, detects that Batch 2 already committed on hardware, closes the valve, and reconciles the ledger **without double-dispensing or double-counting**.
- **Temporary PLC outage (`connection_refused`) + Mixer `Server Device Busy (0x06)`** during Batch 3 -> automatic reconnection and retry recovery.
- **Duplicate work-order submission (`WO-2026-002` re-sent)** -> deduplicated without mutating PLC counters.
- **6 automated business invariants** asserted by `verify_business_invariants(...)`.

## Run

```bash
uv run python -m examples.manufacturing_batcher.run_demo
uv run pytest -v tests/test_manufacturing_batcher.py
```
