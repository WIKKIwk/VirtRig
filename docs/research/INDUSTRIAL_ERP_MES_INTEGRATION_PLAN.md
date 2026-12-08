# Practical Integration Plan: Industrial ERP / MES Hardware Testing with VirtRig

**Date:** 2026-12-08 (UTC)  
**Scope:** Vendor-neutral, synthetic-data architectural blueprint for integrating VirtRig into automated CI and local developer workflows for an industrial ERP, WMS, or MES system. *(Contains strictly synthetic schemas and public examples; does not reference or access any private repository or production environment.)*

---

## 1. Real-World Industrial Testing Bottleneck

Industrial ERP and Manufacturing Execution Systems (MES) typically depend on shop-floor hardware stations combining:
1. **Bench / floor weighing scales** (MT-SICS or ASCII over RS-232 / TCP-to-serial gateways) for batching, receiving, and shipping weight verification.
2. **PLCs and dosing controllers** (Modbus TCP or Modbus RTU-over-TCP) for conveyor interlocks, valve states, batch counters, and alarm coils.
3. **Label printers and serial peripherals** (TCP port `9100` status responders or serial barcode readers) for lot labeling and traceability.

Without virtual hardware, engineering teams face three chronic failure modes:
- **Unreproducible production incidents:** Scale overload (`S +`), unstable readings (`S D`), PLC connection refusals (`ECONNREFUSED`), mid-frame TCP resets, or duplicate batch commits when an acknowledgement is dropped.
- **Blocked CI pipelines:** Physical test rigs cannot be shared across concurrent pull requests.
- **False confidence from in-process mocks:** Mocking `ModbusClient.read_holding_registers()` skips real MBAP/CRC framing, `FLOAT32` word-swapping (`CDAB` vs `ABCD`), and socket timeout/reconnect state machines.

---

## 2. Target Reference Topology (Synthetic Shop-Floor Station)

```text
┌─────────────────────────────────────────────────────────────────────────┐
│               ERP / MES Station Service (Unmodified Client)             │
│   Zero VirtRig imports — talks to real 127.0.0.1 ports & POSIX PTYs     │
└──────────────┬────────────────────────┬────────────────────────┬────────┘
               │ TCP (127.0.0.1:<p1>)   │ POSIX PTY / TCP (<p2>) │ TCP (<p3>)
               ▼                        ▼                        ▼
      ┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐
      │ Virtual PLC     │      │ Virtual Scale   │      │ Virtual Printer │
      │ modbus_tcp      │      │ mt_sics         │      │ generic_tcp     │
      │ (Coils/Regs)    │      │ (Gross/Tare/S+) │      │ (Status/Jobs)   │
      └─────────────────┘      └─────────────────┘      └─────────────────┘
               └────────────────────────┴────────────────────────┘
                      VirtRig Engine (Seeded Faults + JSONL Trace)
```

*Working public reference implementations already verified in VirtRig:*
- [`examples/factory_station/`](../../examples/factory_station/) — Modbus TCP PLC + MT-SICS scale + Generic TCP label printer.
- [`examples/manufacturing_batcher/`](../../examples/manufacturing_batcher/) — Decoupled dosing controller (zero VirtRig imports) enforcing 6 business invariants across Modbus TCP, Modbus RTU-over-TCP, and MT-SICS scale failures.

---

## 3. Phased Integration Plan

### Phase 1: Local Developer Station (Zero Hardware Required, 1 Day)
- Add a synthetic station profile (`tests/fixtures/erp_station.yaml`) defining:
  - `scale-receiving` (`protocol: mt_sics`, `transport: tcp` on Windows/CI or `pty` on Linux/macOS),
  - `plc-line-1` (`protocol: modbus_tcp`, synthetic holding/input registers and read-only interlocks),
  - `printer-station-1` (`protocol: generic_tcp`, synthetic ready/paper-out status rules).
- Run locally with `virtrig run tests/fixtures/erp_station.yaml --record station.jsonl` so backend and UI engineers can develop weighing, batching, and posting flows without a physical test bench.

### Phase 2: Deterministic Failure & Business-Invariant Suite in `pytest` (2–3 Days)
Use VirtRig's auto-registered `pytest11` plugin (`virtrig_sync` / `virtrig_harness`) with `ephemeral_ports=True` (zero port collisions in parallel CI) to test the highest-cost ERP/MES failure modes:

| Failure Mode | VirtRig Injection Mechanism | ERP / MES Invariant to Assert |
| :--- | :--- | :--- |
| **PLC network outage & restart** | `FaultRuleConfig(kind="connection_refused")` → `remove_fault(...)` | ERP marks station degraded, avoids silent hangs, and reconnects cleanly on the same port without duplicating in-flight commands. |
| **Dropped commit acknowledgement** | `FaultRuleConfig(kind="drop_response", max_triggers=1)` on write command | Idempotency key prevents double inventory deduction or duplicate batch posting on retry. |
| **Truncated / corrupted wire frame** | `FaultRuleConfig(kind="partial_response")` / `malformed_payload` | Parser rejects corrupt payload cleanly, logs diagnostic, and retries safely. |
| **Scale overload / unstable reading** | `sim.set_state("scale", {"gross_weight": 60.0})` (`S +`) or `{"stable": False}` (`S D`) | ERP refuses to post weight to stock ledger until a valid stable reading returns. |
| **Read-only PLC safety register write** | `read_only_holding_registers: [...]` (Modbus exception `0x02`) | Application surfaces explicit interlock/permission error instead of assuming write succeeded. |

### Phase 3: Cross-Language & CI Pipeline Rollout (1–2 Days)
- **Python ERP/MES services:** Run `pytest` directly with `virtrig_sync` / `virtrig_harness`.
- **Non-Python ERP/MES services (Go, C#, Java, Node.js, Rust):** Launch `virtrig run station.yaml --record trace.jsonl` as a CI step (waiting on flushed `READY` stdout line), point the application's existing TCP/serial config at the bound localhost endpoints, and upload redacted `.jsonl` traces as CI artifacts on failure.
- **Redaction hygiene:** Always pass `--redact` rules for any synthetic auth/lot patterns if capturing traces, and never import real customer/production PII into test fixtures.

---

## 4. Honest Boundaries & Prerequisites

- **Windows CI runners:** Use `transport.type: tcp` (`modbus_tcp`, `modbus_rtu` over TCP, `mt_sics` over TCP) on Windows CI; POSIX PTYs (`transport.type: pty`) run on Linux and macOS only. Native Windows virtual `COMx` testing requires a user-installed Microsoft-signed provider (`transport.type: serial`, currently verified on POSIX and open for Windows 11 bench validation in [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19)).
- **Not a physical PLC runtime:** VirtRig validates wire protocols, state transitions, and communication fault recovery—it does not replace final Factory Acceptance Testing (FAT) against real PLC ladder logic, electrical RS-485 bus termination, or calibrated load cells.
- **Version selection:** Use stable **`virtrig==0.5.0`** (`pip install virtrig`) for `tcp` and `pty` workflows; use **`virtrig==0.6.0rc1`** (`pip install --pre "virtrig==0.6.0rc1"`) when requiring `transport.type: serial`, Linux `socketcan`, or `virtrig hardware` diagnostics.
