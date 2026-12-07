# Manufacturing Batching & Dosing Integration Example

This example demonstrates an **independent manufacturing controller** (`batcher_app.py`, **zero VirtRig imports**, verified by AST test) executing synthetic industrial batch work orders across three virtual hardware devices over real OS TCP connections—**with zero physical hardware required**:

1. **MT-SICS Weighing Scale (`batch-scale`)** — tare (`T`), stable weight reading (`S`), and transmission error (`ET`) recovery.
2. **Modbus TCP Hopper/Valve PLC (`hopper-plc`)** — atomic multi-register batch commit (FC `0x10`), word-swapped `CDAB` `FLOAT32` dispensed weight, safety valve coil (`0`), and a PLC-side monotonic sequence fence (`LAST_COMMITTED_SEQ`).
3. **Modbus RTU-over-TCP Mixer Controller (`mixer-rtu`)** — RPM setpoint + batch sequence synchronization with `FramerType.RTU` CRC-16.

---

## Practical Use Cases Demonstrated

| Use Case | How It Is Exercised Here |
| :--- | :--- |
| **Testing without physical hardware** | `line_profile.yaml` binds all 3 devices on ephemeral `127.0.0.1:0` loopback ports; `batcher_app.py` connects using standard `asyncio` TCP and `pymodbus` clients. |
| **Modbus timeout & reconnect behavior** | Batch 2 drops the PLC's TCP response (`drop_response`); Batch 3 injects an OS-level `connection_refused` outage (`set_refusing_connections(True)` -> `False` on the exact same port) and verifies full reconnection. |
| **Reproducing corrupted responses & protocol errors** | Batch 1 injects an MT-SICS `ET` transmission error; Batch 3 injects Modbus Exception `0x06` (`Server Device Busy`) on the RTU mixer. For corrupted CRC-16 and truncated/mismatched frames, see [`docs/REGRESSION_SCENARIOS.md`](../../docs/REGRESSION_SCENARIOS.md). |
| **Validating duplicate-operation prevention** | Two layers: (1) PLC-side `LAST_COMMITTED_SEQ` reconciliation after the Batch 2 post-commit response drop prevents double-dispensing; (2) re-submitting `WO-2026-002` is deduplicated by `order_id` without incrementing PLC counters. |
| **Business invariant verification** | `verify_business_invariants(...)` asserts 6 invariants across PLC registers, safety valve state (closed after every batch), mixer sequence sync, and controller ledger totals. |

---

## Verified Commands

### 1. Validate the Line Profile & Run the Standalone Demo

```bash
uv run virtrig validate examples/manufacturing_batcher/line_profile.yaml
uv run python -m examples.manufacturing_batcher.run_demo
```

### 2. Run the Automated `pytest` Integration Suite

```bash
uv run pytest -v tests/test_manufacturing_batcher.py
```

### 3. Record a Simulated Session or Import an Authorized Capture

Record simulated-device traffic from a profile into bounded, redacted JSONL:

```bash
uv run virtrig run examples/manufacturing_batcher/line_profile.yaml \
  --record /tmp/batcher_trace.jsonl \
  --record-max-records 5000
```

Or convert an **authorized** lab `tshark -T json` TCP capture (never capture production traffic without explicit approval) into VirtRig's JSONL trace format for deterministic replay:

```bash
uv run virtrig import-trace authorized_plc.json \
  --device-port 5020 \
  --device-id hopper-plc \
  -o /tmp/imported_plc.jsonl
```

### 4. Run Hardware-Dependent Tests in CI (GitHub Actions Example)

```yaml
- name: Run hardware-free manufacturing integration tests
  run: |
    pip install --pre virtrig pytest pytest-asyncio
    pytest -v tests/test_manufacturing_batcher.py tests/test_real_world_regressions.py
```
