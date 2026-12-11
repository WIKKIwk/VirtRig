---
description: "Headless asyncio architecture of VirtRig: transports, framing codecs, seeded fault injection, protocol adapters, DeviceStateStore, EventBus, and ADRs 0001-0008."
---
# Architecture & Decision Records

VirtRig uses a clean, headless `asyncio` pipeline separating OS transport, wire framing, deterministic fault injection, stateful protocol adapters, and observability:

```text
Unmodified Client App (Python / Rust / Go / Node.js / C / C# / Java)
         │  Real OS endpoint (127.0.0.1:<port>, /dev/pts/N, /dev/ttyGS*, vcan0)
         ▼
   Transport (tcp / pty / serial / socketcan)
         │
         ▼
   FrameCodec (delimiter / length_prefix / fixed_length / modbus_mbap / modbus_rtu / raw)
         │
         ▼
   FaultInjectionEngine (seeded RNG + Clock)
         │
         ▼
   ProtocolAdapter (generic_tcp / modbus_tcp / modbus_rtu / mt_sics / replay / plugin)
         │
         ▼
   DeviceStateStore ──► EventBus ──► TrafficRecorder (.jsonl) & ScenarioEngine
```

## Two-Layer Virtual Hardware Ecosystem (`ADR-0005`)

1. **Core Simulation Engine (`src/virtrig/`):** Minimal, Apache-2.0, strictly unprivileged Python core with only 3 direct runtime dependencies (`pydantic`, `PyYAML`, `pymodbus`). Never bundles kernel drivers or runs `sudo`/`modprobe`.
2. **Virtual Hardware Provider Catalog & Diagnostics (`src/virtrig/hardware/`):** Machine-readable schema `2.0` catalog (`catalog.json`) + read-only `virtrig hardware doctor` guiding users to proven OS/external providers when Level 2/3 OS enumeration or specialized buses (CAN, USB, BLE, HID) are needed.

## Architecture Decision Records (ADRs)

- [`ADR-0001`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0001-licensing-and-governance.md) — Apache-2.0 licensing and governance
- [`ADR-0002`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0002-headless-modular-asyncio-architecture.md) — Headless modular `asyncio` architecture
- [`ADR-0003`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0003-deterministic-fault-and-clock-model.md) — Deterministic fault and clock model
- [`ADR-0004`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0004-control-api-architecture.md) — Optional localhost HTTP/JSON Control API proposal ([Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5))
- [`ADR-0005`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0005-virtual-hardware-provider-architecture.md) — Virtual Hardware Provider architecture
- [`ADR-0006`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0006-documentation-portal-architecture.md) — Documentation portal & Hardware Hub architecture (Zensical + `catalog.json` generator)
- [`ADR-0007`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0007-virtual-printing-lab-architecture.md) — Virtual Printing Lab architecture (`virtrig[printing]` ZPL II & Epson ESC/POS)
- [`ADR-0008`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/decisions/ADR-0008-driverless-ipp-virtual-printing.md) — Driverless Virtual Network Printing via upstream CUPS `ippeveprinter` and process-isolated PDFium rendering (`virtrig[printing-ipp]`)
