# Tutorial 1: Testing a Modbus Application Without a Physical PLC

**Verified Environments:** macOS (`arm64`, Python 3.12) & GitHub Actions CI (`ubuntu-latest`, `macos-latest`, `windows-latest`, Python 3.11–3.13) via [`tests/test_tutorials.py`](../../tests/test_tutorials.py).  
**Runnable Files:** [`examples/tutorials/modbus_plc/plc_profile.yaml`](../../examples/tutorials/modbus_plc/plc_profile.yaml), [`examples/tutorials/modbus_plc/client_check.py`](../../examples/tutorials/modbus_plc/client_check.py).

---

## 1. Problem Statement

Applications that poll or control industrial PLCs over Modbus TCP regularly suffer from bugs that unit-level mocks never catch:
- Read-only holding registers returning Modbus exception `0x02` (`Illegal Data Address`) on unexpected writes.
- Clients hanging or failing to recover when a PLC drops off the network (`ECONNREFUSED`) and returns on the same IP/port.
- Wire framing, unit ID, or register byte-order mismatches (`ABCD` vs. `CDAB`).

Running physical PLCs in every developer laptop and parallel CI job is impractical. VirtRig lets your unmodified Modbus TCP client connect to a real local `127.0.0.1` socket backed by a stateful virtual PLC with deterministic fault injection.

---

## 2. Installation

Install stable VirtRig from PyPI (`pymodbus` is installed automatically as a core dependency):

```bash
pip install virtrig
# or from a repository checkout:
uv sync --dev
```

Verify the installation:

```bash
virtrig --version
```

---

## 3. Minimal Configuration

Save the following YAML profile as [`examples/tutorials/modbus_plc/plc_profile.yaml`](../../examples/tutorials/modbus_plc/plc_profile.yaml):

```yaml
seed: 42
devices:
  - id: pump-plc
    protocol: modbus_tcp
    transport:
      type: tcp
      host: 127.0.0.1
      port: 15020
    protocol_options:
      unit_ids: [1]
      holding_registers:
        0: 1200   # Pump setpoint RPM (read/write)
        1: 45     # Discharge temperature C (read/write)
      input_registers:
        0: 1195   # Measured RPM (read-only)
      coils:
        0: true   # Pump enabled
      read_only_holding_registers: [1]
```

Validate and launch the virtual PLC in Terminal 1:

```bash
virtrig validate examples/tutorials/modbus_plc/plc_profile.yaml
virtrig run examples/tutorials/modbus_plc/plc_profile.yaml
```

---

## 4. Independent Client Example (Zero VirtRig Imports)

Run [`examples/tutorials/modbus_plc/client_check.py`](../../examples/tutorials/modbus_plc/client_check.py) in Terminal 2. Notice it imports **only** `pymodbus` (your client could equally be in Rust, Go, Node.js, C, or C#):

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient(host="127.0.0.1", port=15020, timeout=1.5)
assert client.connect()
rr = client.read_holding_registers(address=0, count=2, device_id=1)
print("INITIAL_REGISTERS=", rr.registers)
client.write_register(address=0, value=1450, device_id=1)
ro = client.write_register(address=1, value=99, device_id=1)
print("READ_ONLY_REJECTED=", ro)
client.close()
```

Execute the bundled script:

```bash
python examples/tutorials/modbus_plc/client_check.py 127.0.0.1 15020
```

---

## 5. Failure Reproduction (OS-Level Outage & Recovery in `pytest`)

To test real `ConnectionRefusedError` (`ECONNREFUSED`) handling and same-port recovery inside `pytest` without manual terminal windows, use `SyncSimulationHarness` (or the auto-registered `virtrig_sync` fixture):

```python
from pymodbus.client import ModbusTcpClient
from virtrig import FaultRuleConfig, SyncSimulationHarness


def test_plc_outage_recovery():
    with SyncSimulationHarness(
        "examples/tutorials/modbus_plc/plc_profile.yaml",
        ephemeral_ports=True,
    ) as sim:
        host, port = sim.get_address("pump-plc")

        # 1. Close the OS TCP listener -> real ECONNREFUSED on the client
        sim.inject_fault(
            FaultRuleConfig(id="plc-outage", device_id="pump-plc", kind="connection_refused")
        )
        down = ModbusTcpClient(host=host, port=port, timeout=0.5, retries=0)
        assert down.connect() is False
        down.close()

        # 2. Remove the fault -> listener rebinds the exact same port with state preserved
        sim.remove_fault("plc-outage")
        up = ModbusTcpClient(host=host, port=port, timeout=1.5, retries=0)
        assert up.connect() is True
        rr = up.read_holding_registers(address=0, count=1, device_id=1)
        assert not rr.isError()
        assert rr.registers == [1200]
        up.close()
```

Run the verified tutorial test directly:

```bash
uv run pytest tests/test_tutorials.py -k test_tutorial_1 -v
```

---

## 6. Expected Results

Observed output from `examples/tutorials/modbus_plc/client_check.py`:

```text
INITIAL_REGISTERS=[1200, 45]
UPDATED_SETPOINT=1450
READ_ONLY_REJECTED=ExceptionResponse(dev_id=1, function_code=134, exception_code=2)
```

During `connection_refused` fault injection:
- `client.connect()` returns `False` (underlying OS socket receives `ECONNREFUSED`).
- After `sim.remove_fault("plc-outage")`, reconnecting to the **exact same port** succeeds and preserves prior register writes (`1450`).

---

## 7. Troubleshooting

- **`Address already in use` (`EADDRINUSE`):** Another process is listening on port `15020`. Use `port: 0` in YAML or `ephemeral_ports=True` in `SyncSimulationHarness`, then read the bound port via `sim.get_address("pump-plc")`.
- **`ValidationError: Extra inputs are not permitted`:** VirtRig `v0.5.0+` rejects misspelled keys (e.g., `unit_id: 1` instead of `unit_ids: [1]`). Always check profiles with `virtrig validate`.
- **`pymodbus` keyword mismatch (`slave=` vs `device_id=`):** `pymodbus >= 3.10` uses `device_id=1`; older `3.7`–`3.9` releases used `slave=1`.

---

## 8. Known Limitations

- Simulates the verified Modbus V1.1b3 subset (FC `0x01`–`0x06`, `0x0F`, `0x10`, typed registers `INT16`–`FLOAT64`/`STRING`, standard exceptions `0x01`–`0x04`, `0x06`, `0x0B`). File/FIFO/MEI function codes and proprietary vendor PLC ladder runtimes are out of scope.
- All configured `unit_ids` on a single device share that device's register table; use multiple device entries for isolated register maps.
- Simulates loopback TCP outages, not physical Ethernet switch ARP/NAT table timeouts.
