# Adapter & Plugin Development Guide

Adding a new virtual hardware protocol adapter to VirtRig **does not require modifying the simulation engine**. Implement `ProtocolAdapter`, validate your options with Pydantic, register your factory, and run VirtRig's reusable real-network contract test suite.

---

## 1. Public Adapter SDK Surface

Import everything from `virtrig.plugins`:

```python
from virtrig.plugins import (
    ConnectionContext,
    DeviceStateStore,
    FaultRuleConfig,
    FramingConfig,
    PluginManifest,
    ProtocolAdapter,
    ProtocolResponse,
)
```

---

## 2. Adapter Lifecycle & Error-Handling Contract

1. **`default_framing(self) -> FramingConfig`**
   - Return your protocol's natural wire framing (e.g., `FramingConfig(mode="delimiter", delimiter="\r\n")` or `FramingConfig(mode="modbus_mbap")`). Used automatically whenever a YAML profile omits `framing`.
2. **`async def on_connect(self, state, context) -> bytes | None`** *(optional)*
   - Return optional greeting/banner bytes sent when a client opens a TCP connection.
3. **`async def handle_frame(self, frame, state, context) -> ProtocolResponse`** *(required)*
   - Receives one complete frame decoded by `FrameCodec`.
   - Store all mutable device state in `state: DeviceStateStore` so YAML scenarios, request triggers, faults, and test assertions stay synchronized. If your adapter caches structured defaults in `state`, lazily re-initialize missing keys if `state.reset()` is invoked between tests.
   - Return:
     - `ProtocolResponse(payload=b"...")` for a single response frame.
     - `ProtocolResponse(payloads=(b"line1", b"line2"))` for multi-frame responses (e.g., MT-SICS `I0`).
     - `ProtocolResponse(payload=first, start_stream=producer, stream_interval_ms=100.0)` for continuous periodic streaming (e.g., MT-SICS `SIR`). VirtRig automatically cancels the stream task when a command sets `stop_stream=True`, when the client disconnects, or when the device stops.
     - `ProtocolResponse(payload=None)` when no reply should be transmitted.
   - Never raise unhandled exceptions for malformed client input—return the protocol's documented error frame (e.g., Modbus ExceptionResponse, MT-SICS `ES`/`EL`).
4. **`async def build_protocol_fault(self, frame, rule, state, context) -> ProtocolResponse | None`** *(optional)*
   - Implement this hook to return authentic protocol-layer errors when a `kind: protocol_error` fault triggers (e.g., Modbus Exception `0x04`/`0x06` or MT-SICS `ET`).
5. **`async def on_disconnect(self, state, context) -> None`** *(optional)*
   - Perform any per-connection cleanup when a client disconnects.

---

## 3. Starter Template & Complete Third-Party Example

- **Minimal starter template:** [`src/virtrig/plugins/template.py`](../src/virtrig/plugins/template.py)
- **Complete runnable third-party adapter:** [`examples/custom_plugin/sensor_plugin.py`](../examples/custom_plugin/sensor_plugin.py)

---

## 4. Registration (Local or Distributable Package)

### Programmatic Registration

```python
from virtrig.registry import ComponentRegistry

registry = ComponentRegistry.with_defaults()
registry.register_protocol("my_device", create_my_device_adapter)
```

### Entry-Point Discovery (`pyproject.toml`)

```toml
[project.entry-points."virtrig.protocols"]
my_device = "my_virtrig_plugin:create_my_device_adapter"
```

Supported entry-point groups: `virtrig.protocols`, `virtrig.framers`, `virtrig.transports`, `virtrig.faults`. Verify with `virtrig plugins`.

---

## 5. Verifying Your Adapter with the Reusable Contract Suite

VirtRig ships a reusable real-network contract test helper in `virtrig.testing`:

```python
import asyncio

import pytest
from my_plugin import create_my_device_adapter

from virtrig import (
    AdapterContractCase,
    ComponentRegistry,
    DeviceConfig,
    verify_adapter_contract,
)


@pytest.mark.asyncio
async def test_my_device_contract() -> None:
    registry = ComponentRegistry.with_defaults()
    registry.register_protocol("my_device", create_my_device_adapter)

    async def exchange(host: str, port: int) -> bytes:
        reader, writer = await asyncio.open_connection(host, port)
        try:
            writer.write(b"STATUS?\n")
            await writer.drain()
            return await asyncio.wait_for(reader.readline(), timeout=2.0)
        finally:
            writer.close()
            await writer.wait_closed()

    await verify_adapter_contract(
        AdapterContractCase(
            device_config=DeviceConfig(id="my-dev", protocol="my_device"),
            registry=registry,
            exchange=exchange,
            validate_response=lambda raw: _assert_ok(raw),
        )
    )


def _assert_ok(raw: bytes) -> None:
    assert raw == b"OK\n"
```

`verify_adapter_contract` automatically tests ephemeral port binding, real TCP round-trip, `delay` fault injection, `disconnect` + reconnection, true OS-level `connection_refused` + same-port recovery, and leak-free shutdown with zero leaked asyncio tasks.
