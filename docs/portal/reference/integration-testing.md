# Integration Testing With `pytest`

Installing VirtRig automatically registers its `pytest11` plugin (`virtrig.testing.pytest_plugin`), verified under both plain synchronous `pytest` (`8.x` / `9.x`) and `pytest-asyncio` (`Mode.STRICT` and `Mode.AUTO`).

## Auto-Registered Fixtures

| Fixture | Async/Sync | Returns | Lifecycle |
| :--- | :--- | :--- | :--- |
| `virtrig_sync` | Sync | Factory `virtrig_sync(cfg_or_path) -> SyncSimulationHarness` | Starts harness with `ephemeral_ports=True`, closes cleanly on teardown |
| `virtrig_harness` | Async | Async factory `await virtrig_harness(cfg_or_path) -> SimulationHarness` | Compatible with `pytest-asyncio` `Mode.STRICT` and `Mode.AUTO` |
| `virtrig_modbus_plc` | Sync | Tuple `(harness, host, port)` for a ready-to-use `modbus_tcp` PLC | Zero boilerplate Modbus TCP test fixture |
| `virtrig_mt_sics_scale` | Sync | Tuple `(harness, host, port)` for a ready-to-use `mt_sics` scale over TCP | Zero boilerplate weighing scale fixture |

## Synchronous `pytest` Example (No `pytest-asyncio` Needed)

```python
from pymodbus.client import ModbusTcpClient


def test_plc_read_write(virtrig_modbus_plc):
    harness, host, port = virtrig_modbus_plc
    client = ModbusTcpClient(host=host, port=port, timeout=1.5)
    assert client.connect()
    try:
        wr = client.write_register(address=0, value=321, device_id=1)
        assert not wr.isError()
        rr = client.read_holding_registers(address=0, count=1, device_id=1)
        assert rr.registers == [321]
    finally:
        client.close()
```

## Async `pytest-asyncio` (`Mode.STRICT`) Example

```python
import pytest
from virtrig import DeviceConfig, EngineConfig


@pytest.mark.asyncio
async def test_async_device(virtrig_harness):
    cfg = EngineConfig(devices=[DeviceConfig(id="sensor", protocol="generic_tcp")])
    sim = await virtrig_harness(cfg)
    host, port = sim.get_address("sensor")
    assert host == "127.0.0.1" and port > 0
```
