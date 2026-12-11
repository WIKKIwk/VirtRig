---
description: "Python SDK reference for VirtRig v0.6.0 stable and v0.7.0-rc.1: SimulationEngine, SyncSimulationHarness, hardware catalog APIs, Serial/SocketCAN transports, and optional virtrig.printing."
---
# Python SDK Reference

VirtRig exposes a strictly typed (`py.typed`, `mypy --strict`) Python API from top-level `virtrig`.

## Primary Entry Points

| Symbol | Purpose | Min Version |
| :--- | :--- | :--- |
| `SyncSimulationHarness` | Synchronous context manager running VirtRig in a background asyncio thread (thread-safe `get_address`, `get_state`, `set_state`, `inject_fault`, `remove_fault`, `disconnect_clients`, `events`, `assert_event_occurred`) | `v0.5.0` |
| `SimulationHarness` | Native `async with` context manager for `asyncio` and `pytest-asyncio` tests | `v0.5.0` |
| `EngineConfig`, `DeviceConfig`, `TransportConfig`, `FramingConfig`, `FaultRuleConfig`, `ScenarioConfig` | Strict Pydantic v2 (`extra="forbid"`) declarative configuration models (`EngineConfig.from_file(path)`) | `v0.5.0` |
| `ProtocolAdapter`, `ProtocolResponse`, `ComponentRegistry`, `verify_adapter_contract` | Extension SDK for custom protocol adapters and contract verification | `v0.5.0` |
| `TrafficRecorder`, `RedactionRule`, `import_tshark_json`, `load_replay_pairs`, `ReplayProtocolAdapter` | Bounded JSONL traffic recording, redaction, capture import, and replay | `v0.5.0` |
| `load_hardware_catalog`, `diagnose_host_hardware`, `HardwareCatalog`, `HostHardwareReport` | Read-only schema `2.0` provider catalog & 6-state host capability inspection | `v0.6.0` |
| `SerialPortTransport`, `normalize_windows_com_port` | External OS serial port transport (`virtrig.transport.serial_port`) | `v0.6.0` |
| `SocketCanTransport`, `CanFrame`, `encode_can_frame`, `decode_can_frame`, `discover_socketcan_interfaces` | Linux SocketCAN transport & frame codecs (`virtrig.transport.socketcan`) | `v0.6.0` |
| `ZplPrinterAdapter`, `EscPosPrinterAdapter`, `MediaConfig`, `PrintJobStore`, `PrintAssertions`, `PrintJobInspectorServer` | Optional thermal Virtual Printing Lab (`virtrig.printing`, requires `virtrig[printing]`) | `v0.7.0-rc.1` |
| `VirtualIppPrinter`, `IppPrinterConfig`, `detect_ippeveprinter`, `render_document_bytes`, `build_synthetic_pdf` | Optional driverless IPP printer & isolated PDF/PWG Raster renderer (`virtrig.printing`, requires `virtrig[printing-ipp]`) | `v0.7.0-rc.1` |

## Minimal Programmatic Example

```python
from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, load_hardware_catalog

# Inspect bundled 35-provider hardware catalog (v0.6.0+)
catalog = load_hardware_catalog()
print(f"Loaded {len(catalog.solutions)} audited providers (schema {catalog.schema_version})")

# Start a programmatic Modbus TCP PLC on an ephemeral port
cfg = EngineConfig(
    seed=42,
    devices=[
        DeviceConfig(
            id="plc",
            protocol="modbus_tcp",
            protocol_options={"unit_ids": [1], "holding_registers": {0: 100}},
        )
    ],
)
with SyncSimulationHarness(cfg, ephemeral_ports=True) as sim:
    host, port = sim.get_address("plc")
    sim.set_state("plc", {"holding_registers": {0: 250}})
    print(f"Virtual PLC ready on {host}:{port}")
```
