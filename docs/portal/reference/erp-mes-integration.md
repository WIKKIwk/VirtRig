---
description: "Synthetic industrial ERP and MES integration testing blueprint using VirtRig v0.6.0 virtual MT-SICS scales, Modbus PLCs, TCP peripherals, and failure invariants."
---
# Industrial ERP & MES Integration Blueprint

This practical guide shows how an industrial **ERP, WMS, or MES** engineering team can integrate VirtRig into local development and automated CI pipelines using synthetic shop-floor device stations—without physical PLCs, scales, or label printers.

## Reference Multi-Device Station

VirtRig ships two complete, zero-VirtRig-import reference controllers demonstrating realistic industrial workflows:
1. **[`examples/factory_station/`](https://github.com/WIKKIwk/VirtRig/tree/main/examples/factory_station):** Modbus TCP PLC + MT-SICS weighing scale + Generic TCP label printer.
2. **[`examples/manufacturing_batcher/`](https://github.com/WIKKIwk/VirtRig/tree/main/examples/manufacturing_batcher):** Dosing/batching controller combining MT-SICS scale + Modbus TCP PLC + Modbus RTU-over-TCP mixer with retry/recovery, two-layer duplicate-commit prevention, and 6 business invariant assertions.

## Recommended Three-Phase Adoption Workflow

### Phase 1: Synthetic Local Station Profile
Define a deterministic YAML station (`seed: 42`) with `127.0.0.1` loopback TCP ports (cross-platform) or POSIX PTYs (Linux/macOS):
- Virtual weighing scale (`protocol: mt_sics`, capacity limits, tare/zero state).
- Virtual PLC (`protocol: modbus_tcp`, synthetic holding/input registers, read-only safety interlocks).
- Virtual peripheral responder (`protocol: generic_tcp`, ready/paper-out/error states).

### Phase 2: Business-Invariant Failure Tests in CI
Run unmodified station client code against VirtRig inside `pytest` (or via `virtrig run station.yaml --record trace.jsonl` for non-Python services):
- **PLC outage (`connection_refused`):** Verify the ERP degrades gracefully, avoids hanging worker threads, and recovers automatically when the PLC rebinds.
- **Dropped commit reply (`drop_response`, `max_triggers=1`):** Verify idempotency keys prevent double stock deduction or duplicate batch postings on retry.
- **Scale overload / instability (`gross_weight > max_capacity` → `S +`, or `stable=False` → `S D`):** Verify the ERP refuses to record invalid weights in the ledger.
- **Read-only interlock write (`0x02` `Illegal Data Address`):** Verify safety exceptions surface cleanly to operators.

### Phase 3: Redacted Failure Diagnostics
Pass `--record ci_trace.jsonl --redact ...` during CI runs and archive the bounded JSONL trace on test failures so engineers can inspect exact wire bytes or replay the failing session locally with `protocol: replay`.

## Boundaries
- VirtRig tests **wire-protocol correctness, state transitions, and failure recovery**—it complements (never replaces) final physical Factory Acceptance Testing (FAT) on calibrated scales and physical PLC hardware.
- Full architectural blueprint: [`docs/research/INDUSTRIAL_ERP_MES_INTEGRATION_PLAN.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/research/INDUSTRIAL_ERP_MES_INTEGRATION_PLAN.md).
