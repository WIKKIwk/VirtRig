---
description: "Verified real-world application compatibility for VirtRig v0.6.0: unmodified Node-RED 5.0.10, Home Assistant Core 2026.12.1, and FUXA SCADA v1.3.6 over Modbus TCP, Modbus RTU PTY, and MT-SICS PTY."
---
# Real-World Application Compatibility

VirtRig exposes real operating-system sockets and virtual serial endpoints so **existing third-party industrial and automation software** can be configured, tested, and fault-injected **without modifying application source code, adding VirtRig imports, or monkey-patching drivers**.

All entries below were independently executed against the **published PyPI `virtrig==0.6.0`** package (`pip install virtrig`). Applications that have not been executed end-to-end are deliberately omitted from the verified table.

---

## Verified Compatibility Matrix

| Application | Tested Version | OS Tested | Required VirtRig | Protocol & Transport | Failure Scenarios Verified | Known Limitations & Config Notes | Last Verified |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- |
| **[Node-RED](https://nodered.org/)** (`node-red-contrib-modbus` + `node-red-node-serialport`) | `5.0.10` (`5.62.1` / `2.1.1`) | macOS `arm64` *(Linux compatible)* | `v0.6.0` | `modbus_tcp` (`tcp`), `mt_sics` (`pty`) | `drop_response` timeout (`Error: Timed out` / `ERR_TIMEOUT`), `connection_refused` outage, auto-reconnect | Set `serial-port` split delimiter to `\n` (not `\r\n`) for clean MT-SICS framing; PTY symlink requires explicit Level 1 path entry (not auto-enumerated). | `2026-12-09` |
| **[Home Assistant Core](https://www.home-assistant.io/)** (`homeassistant.components.modbus`) | `2026.12.1` (`pymodbus==3.13.1`, `tmodbus==1.1.0`) | macOS `arm64` *(Linux compatible)* | `v0.6.0` | `modbus_tcp` (`tcp`: `FLOAT32` CDAB, `UINT16`, Coil) | `drop_response` -> `unavailable` (`8.54s`) -> recover (`1.01s`); forced disconnect + `connection_refused` -> all entities `unavailable` (`1.00s`) -> recover (`1.01s`) | Add `verify: {}` on `switches:` so HA polls `FC1` coil state; align VirtRig `order` (`CDAB`) with HA `swap: word`. | `2026-12-09` |
| **[FUXA](https://github.com/frangoteam/FUXA)** (Web SCADA / HMI) | `v1.3.6-3098` (`modbus-serial@8.0.19`) | macOS `arm64` *(Linux compatible)* | `v0.6.0` | `modbus_tcp` (`tcp`: `Float32` ABCD, `UInt16`, Coil) + `modbus_rtu` (`pty`) | `drop_response` timeout -> recover (`6.07s`); forced disconnect + `connection_refused` -> reconnect (`3.94s`); bidirectional TCP & RTU writes | FUXA coalesces holding-register reads by default: set `holding_register_count` (or `allow_unmapped_reads: true`) in VirtRig, or enable FUXA fragmented reads (`property.options: true`). During transient timeouts, FUXA caches the last tag value with a frozen timestamp (`ts`). | `2026-12-09` |

See the full execution logs and root-cause gap analysis in [`docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/APPLICATION_COMPATIBILITY_REPORT.md) and the upstream candidate survey in [`docs/research/REAL_WORLD_APPLICATIONS.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/research/REAL_WORLD_APPLICATIONS.md).

---

## Reproducible Integration Recipes

### 1. Node-RED `5.0.10` (Modbus TCP + MT-SICS Weighing Scale over PTY)

**Start VirtRig (`v0.6.0`):**

```yaml
# nodered_bench.yaml
devices:
  - id: plc_1
    protocol: modbus_tcp
    transport:
      type: tcp
      host: 127.0.0.1
      port: 15020
    protocol_options:
      unit_ids: [1]
      holding_registers:
        0: 100
        1: 2500
        2: 42

  - id: scale_1
    protocol: mt_sics
    transport:
      type: pty
      options:
        symlink: /tmp/virtrig_scale.tty
    initial_state:
      gross_weight: 42.50
      stable: true
    protocol_options:
      unit: g
```

```bash
pip install virtrig
virtrig validate nodered_bench.yaml
virtrig run nodered_bench.yaml
```

**Configure Node-RED (zero code changes):**

1. Install standard nodes: `npm install node-red node-red-contrib-modbus node-red-node-serialport`.
2. Add a **`modbus-client`** config node pointing to `127.0.0.1:15020` (Unit ID `1`, `TCP`) and attach `modbus-read` (`FC3`, Address `0`, Quantity `3`) and `modbus-write` (`FC6`, Address `0`).
3. Add a **`serial-port`** config node with explicit path `/tmp/virtrig_scale.tty` (`9600 8N1`), **`Split input: on the character` = `\n`** *(avoid `\r\n`, which splits on `\r` alone in `node-red-node-serialport@2.1.1`)*, and send `S\r\n` through a **`serial request`** node.

**Verified Output:**
- Modbus TCP `FC3` read returns `[100, 2500, 42]`; `modbus-write` `FC6` updates `HR[0]` live.
- MT-SICS `S\r\n` over `/tmp/virtrig_scale.tty` returns `"S S      42.50 g\r\n"`.
- Injecting `drop_response` surfaces `Error: Timed out` (Modbus) and `ERR_TIMEOUT` (Serial), and both recover automatically when cleared.

---

### 2. Home Assistant Core `2026.12.1` (`modbus` Integration)

**Start VirtRig (`v0.6.0`):**

```yaml
# ha_plc.yaml
devices:
  - id: ha_reactor_plc
    protocol: modbus_tcp
    transport:
      type: tcp
      host: 127.0.0.1
      port: 15021
    protocol_options:
      unit_ids: [1]
      holding_registers:
        10: 42
      typed_holding_registers:
        - address: 0
          data_type: float32
          value: 65.25
          order: CDAB
      coils:
        0: true
```

```bash
pip install virtrig
virtrig validate ha_plc.yaml
virtrig run ha_plc.yaml
```

**Configure Home Assistant (`configuration.yaml`, unmodified Core `2026.12.1`):**

```yaml
modbus:
  - name: virtrig_plc
    type: tcp
    host: 127.0.0.1
    port: 15021
    timeout: 1
    delay: 0
    message_wait_milliseconds: 30
    sensors:
      - name: Reactor Temperature
        slave: 1
        address: 0
        input_type: holding
        data_type: float32
        swap: word
        precision: 2
        unit_of_measurement: "C"
        scan_interval: 5
      - name: Batch Counter
        slave: 1
        address: 10
        input_type: holding
        data_type: uint16
        scan_interval: 5
    switches:
      - name: Mixer Valve
        slave: 1
        address: 0
        write_type: coil
        verify: {}
        scan_interval: 5
```

!!! tip "Two Essential Home Assistant Modbus Settings"
    1. **`verify: {}` on `switches:`** — Without `verify`, Home Assistant's `ModbusToggleEntity` does not issue `FC1` coil reads on startup or polling.
    2. **Word-order alignment (`swap: word` <-> `order: CDAB`)** — Mismatched word order silently decodes IEEE-754 floats into bogus values (e.g., `65.25` as `-0.00`).

**Verified Output:**
- Initial entity states: `sensor.reactor_temperature = 65.25`, `sensor.batch_counter = 42`, `switch.mixer_valve = on`.
- Calling `switch.turn_off` writes `FC5` coil `0 = False` inside VirtRig and updates HA to `off`.
- Injecting `drop_response` or forced disconnect + `connection_refused` transitions entities to `unavailable` and recovers automatically once cleared.

---

### 3. FUXA `v1.3.6` Web SCADA / HMI (Modbus TCP + Modbus RTU over POSIX PTY)

**Start VirtRig (`v0.6.0`):**

```yaml
# fuxa_scada.yaml
devices:
  - id: fuxa_tcp_plc
    protocol: modbus_tcp
    transport:
      type: tcp
      host: 127.0.0.1
      port: 15022
    protocol_options:
      unit_ids: [1]
      holding_register_count: 16   # Contiguous bank for FUXA's default coalesced FC3 reads
      holding_registers:
        10: 123
      typed_holding_registers:
        - address: 0
          data_type: float32
          value: 42.75
          order: ABCD
      coils:
        0: true

  - id: fuxa_rtu_plc
    protocol: modbus_rtu
    transport:
      type: pty
      options:
        symlink: /tmp/fuxa_rtu_plc.tty
    protocol_options:
      unit_ids: [1]
      holding_registers:
        0: 512
        1: 1024
```

```bash
pip install virtrig
virtrig validate fuxa_scada.yaml
virtrig run fuxa_scada.yaml
```

**Configure FUXA (`v1.3.6`, unmodified, with `modbus-serial@8.0.19`):**

1. Start FUXA: `node main.js --port 1881`.
2. In FUXA's Devices UI (or `POST /api/project`), add:
   - **ModbusTCP** device at `127.0.0.1:15022` (Slave ID `1`, `TcpPort`):
     - `TempFloat32`: `Float32`, `memaddress: 400000`, `address: 1` *(FUXA uses 1-based tag addresses -> wire offset `0`)*
     - `BatchCounter`: `UInt16`, `memaddress: 400000`, `address: 11` *(wire offset `10`)*
     - `MixerValve`: `Bool`, `memaddress: 000000`, `address: 1` *(coil offset `0`)*
   - **ModbusRTU** device at `/tmp/fuxa_rtu_plc.tty` (`9600 8N1`, `RTUBufferedPort`, Slave ID `1`):
     - `RtuReg0` (`address: 1`, `UInt16`), `RtuReg1` (`address: 2`, `UInt16`).

!!! note "Coalesced Reads vs. Strict Register Maps"
    By default (`property.options: false`), FUXA merges all holding-register tags within a 100-register window into a single contiguous `FC3` block read. Defining `holding_register_count: 16` in VirtRig models a contiguous PLC register bank; alternatively, enable FUXA's fragmented-read mode (`property.options: true`) to test sparse maps strictly.

**Verified Output:**
- `GET /api/getTagValue` returns `TempFloat32 = 42.75`, `BatchCounter = 123`, `MixerValve = 1`, `RtuReg0 = 512`, `RtuReg1 = 1024`.
- `POST /api/setTagValue` writes `FC6`/`FC5` to both the TCP PLC and the POSIX PTY RTU PLC.
- During `drop_response` and `connection_refused`, FUXA logs `ETIMEDOUT`/`ECONNREFUSED` (retaining cached values with frozen `ts`) and reconnects automatically when faults clear.

---

## Contribute Additional Application Verification

Have you tested VirtRig with **InfluxData Telegraf**, **Prometheus `modbus_exporter`**, **ThingsBoard IoT Gateway**, **openHAB**, or a **Linux SocketCAN** application? Share reproducible verification evidence via the [Contributor Guide](../contributing/index.md) or [Contribute to Hardware Hub](../contributing/hardware-hub.md).
