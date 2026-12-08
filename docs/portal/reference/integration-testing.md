---
description: "Run hardware-dependent Modbus, virtual serial, and Linux SocketCAN integration tests in pytest and GitHub Actions CI using VirtRig v0.6.0 auto-registered fixtures."
---
# Integration Testing With `pytest` & CI Pipelines

Installing VirtRig (`pip install virtrig`, `v0.6.0`) automatically registers its `pytest11` plugin (`virtrig.testing.pytest_plugin`), verified under both plain synchronous `pytest` (`8.x` / `9.x`) and `pytest-asyncio` (`Mode.STRICT` and `Mode.AUTO`).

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

## Running Hardware-Dependent Tests in GitHub Actions CI

VirtRig's own cross-platform CI (`13/13`) and interoperability (`2/2`) pipelines follow this reproducible pattern:

```yaml
name: Hardware Integration Tests
on: [push, pull_request]

jobs:
  tcp-and-pty:
    strategy:
      matrix:
        os: [ubuntu-latest, macos-latest, windows-latest]
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install virtrig pytest
      - run: virtrig hardware doctor
      - run: pytest -v

  linux-socketcan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Provision virtual CAN interface (vcan0)
        run: |
          sudo apt-get update
          sudo apt-get install -y iproute2 can-utils "linux-modules-extra-$(uname -r)"
          sudo modprobe vcan
          sudo ip link add dev vcan0 type vcan
          sudo ip link set up vcan0
      - run: pip install virtrig pytest
      - run: virtrig hardware doctor
      - run: pytest tests/test_socketcan_transport.py -v
```

### CI Best Practices & Honest Boundaries
- **Always use ephemeral ports (`port: 0` or `ephemeral_ports=True`)** so parallel `pytest-xdist` workers never collide with `EADDRINUSE`.
- **Gate OS-specific suites cleanly:** Skip `transport.type: pty` on Windows (`sys.platform == "win32"`) and run `transport.type: socketcan` strictly on Linux (`sys.platform == "linux"`).
- **Explicit kernel provisioning:** VirtRig never runs `modprobe` or elevates privileges; provision `vcan0` explicitly in CI setup before invoking `virtrig` unprivileged.
