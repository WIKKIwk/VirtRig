---
description: "Reproducible third-party application compatibility suites for VirtRig: automated verification of unmodified Node-RED 5.0.10, Home Assistant Core 2026.12.1, FUXA SCADA v1.3.6-3098, InfluxData Telegraf v1.41.0, and Prometheus Modbus Exporter v0.5.0 over real TCP and POSIX PTY endpoints."
---
# Real-World Application Compatibility

VirtRig exposes real operating-system sockets and POSIX PTY virtual serial endpoints so **existing third-party industrial and automation software** can be configured, tested, and fault-injected **without modifying application source code, adding VirtRig imports, or monkey-patching drivers**.

All entries below are backed by **automated, version-pinned compatibility suites** under [`scripts/app_compat/`](https://github.com/WIKKIwk/VirtRig/tree/main/scripts/app_compat) that install and verify the **published PyPI `virtrig==0.6.0`** package (`pip install virtrig==0.6.0`) inside an isolated virtual environment. Applications that have not been executed end-to-end are deliberately omitted from the verified table.

---

## Verified Compatibility Matrix

| Application | Exact Tested Versions | Execution Mode | Verified OS | Required VirtRig | Protocol & Transport | Repeated-Run Reliability (`3x`) | Known Limitations & Config Notes | Last Verified |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- |
| **[Node-RED](https://nodered.org/)** (`node-red-contrib-modbus` + `node-red-node-serialport`) | `node-red@5.0.10`, `node-red-contrib-modbus@5.62.1`, `node-red-node-serialport@2.1.1` | **Full application server** (`node-red` CLI + HTTP runtime) | macOS `arm64` *(Linux supported via manual CI workflow)* | `v0.6.0` (PyPI) | `modbus_tcp` (`tcp`), `mt_sics` (`pty`) | **3 / 3 PASS** (`5.92s`–`7.24s`, median `6.80s`) | Set `serial-port` split delimiter to `\n` (not `\r\n`) for clean MT-SICS framing; POSIX PTY requires explicit Level 1 path entry (not auto-enumerated). | `2026-12-09` |
| **[Home Assistant Core](https://www.home-assistant.io/)** (`homeassistant.components.modbus`) | `homeassistant==2026.12.1`, `pymodbus==3.13.1`, `modbus-connection[tmodbus]==4.12.8`, `tmodbus==1.1.0` | **Headless Core component bootstrap** (`async_from_config_dict` in isolated Python `3.14` process; not full `hass` frontend/onboarding daemon) | macOS `arm64` *(Linux supported via manual CI workflow)* | `v0.6.0` (PyPI) | `modbus_tcp` (`tcp`: `FLOAT32` `CDAB`, `UINT16`, Coil) | **3 / 3 PASS** (`15.35s`–`31.99s`, median `15.44s`; cold run `31.99s`) | Install `modbus-connection[tmodbus]` (pulls `serialx`); include `verify: {}` on `switches:`; align VirtRig `order: CDAB` with HA `swap: word`. | `2026-12-09` |
| **[FUXA](https://github.com/frangoteam/FUXA)** (Web SCADA / HMI) | `v1.3.6-3098` (commit `56f9703520`), `modbus-serial@8.0.19` | **Full SCADA/HMI server** (`node main.js` + native REST API) | macOS `arm64` & Linux `x86_64` (CI) | `v0.6.0` (PyPI) & checkout | `modbus_tcp` (`tcp`: `Float32` `ABCD`, `UInt16`, Coil) + `modbus_rtu` (`pty`) | **3 / 3 PASS** (`21.44s`–`21.76s`, median `21.50s`) | Install optional `modbus-serial@8.0.19` plugin; FUXA coalesces `FC3` reads by default (set `holding_register_count` or `property.options: true`); caches stale tag value + frozen `ts` during transient timeouts. | `2026-12-14` |
| **[InfluxData Telegraf](https://github.com/influxdata/telegraf)** (`inputs.modbus`) | `telegraf` `v1.41.0` (`git: HEAD@15a44186`, MIT) | **Full unmodified Go telemetry agent** (`telegraf --config`, official SHA-256-verified binary) | macOS `arm64` & Linux `x86_64` (CI) | `v0.6.0` (PyPI) & checkout | `modbus_tcp` (`tcp`: `UINT16`, `INT16`, `FLOAT32` `ABCD`/`CDAB`/`BADC`/`DCBA`, Coil, Discrete Input) + `modbus_rtu` (`pty`) | **3 / 3 PASS** (`5.01s`–`6.06s`, median `5.03s`, `6/6` tests per run) | `optimization = "max_insert"` coalesces gaps between sparse addresses and hits Modbus Exception `0x02` against VirtRig's default `allow_unmapped_reads: false` (use contiguous `holding_register_count` or `optimization = "none"`); Telegraf `v1.41.0` redials on `i/o timeout`, keeping post-timeout Transaction-ID register alignment intact. | `2026-12-15` |
| **[Prometheus Modbus Exporter](https://github.com/RichiH/modbus_exporter)** (`RichiH/modbus_exporter`) | `modbus_exporter` `v0.5.0` (`rev 376f85ca`, Apache-2.0) | **Full unmodified Go HTTP exporter** (`modbus_exporter` + `/modbus` scrape endpoint, SHA-256-verified binary) | macOS `arm64` *(Linux `amd64`/`arm64` supported via manifest & manual CI workflow)* | `v0.6.0` (PyPI) & checkout | `modbus_tcp` (`tcp`: `FC1` Coil, `FC2` Discrete Input, `FC3` Holding `uint16`/`int16`/`float32` `big`/`mixed`/`yolo`/`little`, `factor`, `specialValues`, `FC4` Input, `sub_target`) | **3 / 3 PASS** (`2.40s`–`2.41s`, median `2.41s`, `3/3` tests per run) | First address digit encodes the Modbus Function Code (`1`=FC1, `2`=FC2, `3`=FC3, `4`=FC4) + 0-based wire offset; `dataType: bool` requires `bitOffset: 0`; endianness maps `big`=ABCD, `little`=DCBA, `mixed`=BADC, `yolo`=CDAB. | `2026-12-15` |

See the full evidence audit, gap analysis, and Milestone 16 verification log in [`docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/APPLICATION_COMPATIBILITY_REPORT.md) and the candidate survey in [`docs/research/REAL_WORLD_APPLICATIONS.md`](https://github.com/WIKKIwk/VirtRig/blob/main/docs/research/REAL_WORLD_APPLICATIONS.md).

---

## Reproducible Automated Test Suites

### Supported Operating Systems & Environment Requirements

- **Supported OS:**
  - **macOS (`arm64`):** Locally verified (`9 / 9` passes across `3` repeats per app, `0` flakes, `0` orphan processes).
  - **Linux (`x86_64` / `arm64`):** Supported via real local TCP + POSIX PTY (`/dev/pts/*`) and wired to the manually triggered least-privilege GitHub Actions workflow [`.github/workflows/app-compat.yml`](https://github.com/WIKKIwk/VirtRig/blob/main/.github/workflows/app-compat.yml) (`workflow_dispatch`, `ubuntu-latest`, `permissions: contents: read`). Linux execution results are recorded separately once dispatched on GitHub Actions.
  - **Windows:** Unsupported for POSIX PTY suites (`nodered` MT-SICS PTY and `fuxa` Modbus RTU PTY require POSIX `pty`).
- **Required Host Tools:**
  - `python3` (`3.9+` stdlib launcher for `scripts/app_compat/run.py`)
  - [`uv`](https://docs.astral.sh/uv/) (provisions isolated Python `3.12` for published `virtrig==0.6.0` and Python `3.14` for Home Assistant Core `2026.12.1`)
  - `node` (`v22.x`) and `npm` (`10.x`) for Node-RED and FUXA
  - `curl` and `tar` for downloading and SHA-256-verifying the pinned FUXA `v1.3.6`, InfluxData Telegraf `v1.41.0`, and Prometheus `modbus_exporter` `v0.5.0` archives
- **Disk & Network Requirements:**
  - Initial provisioning fetches pinned upstream packages into `.cache/app_compat/` (gitignored): `virtrig-0.6.0-venv` (`22 MB`), `nodered-5.0.10` (`131 MB`), `fuxa-v1.3.6` (`315 MB`), `ha-2026.12.1-venv` (`628 MB`) — `~1.1 GB` total across all three suites (`~45s` cold provision on Apple Silicon). Subsequent runs reuse the local cache automatically.
  - Zero production credentials, zero physical hardware, and zero elevated privileges or kernel drivers are required.

### Reproduction Commands

From the repository root, run any single application suite or all three suites:

```bash
# Run an individual application compatibility suite against published virtrig==0.6.0
python3 scripts/app_compat/run.py nodered
python3 scripts/app_compat/run.py homeassistant
python3 scripts/app_compat/run.py fuxa
python3 scripts/app_compat/run.py telegraf
python3 scripts/app_compat/run.py prometheus_modbus

# Run all five suites with repeated reliability checks and sanitized artifacts
python3 scripts/app_compat/run.py all --repeats 3 --artifacts-dir /tmp/virtrig-app-compat

# Force clean re-provisioning of cached environments
python3 scripts/app_compat/run.py all --reprovision
```

Every suite automatically:

1. Verifies `virtrig==0.6.0` is imported from the isolated `site-packages` venv (never local `src/`).
2. Waits for explicit application startup readiness (HTTP `/health`, `/api/project`, or IPC `ready` event) using bounded polling instead of blind fixed sleeps.
3. Exercises initial connection, register/sensor reads, live VirtRig state updates, bidirectional writes, `drop_response` timeouts, stale-value or `unavailable` detection, forced disconnects + `connection_refused`, automatic reconnection, and clean process + POSIX PTY symlink teardown.

### Actual Results & Limitations

- **Node-RED `5.0.10` (`3 / 3 PASS`, `5.92s`–`7.24s`):** Full `node-red` server verified end-to-end across Modbus TCP (`FC3` poll, state change, `FC6` write, `drop_response` timeout + stale-value/frozen-timestamp verification + recovery, forced disconnect + `connection_refused` + auto-reconnect) and MT-SICS over POSIX PTY with `newline: "\\n"` (`42.50 g` -> `88.25 g` -> consecutive read with zero `\n` bleed-over -> `drop_response` `ERR_TIMEOUT` with `reply: null` -> `91.75 g` recovery).
- **Home Assistant Core `2026.12.1` (`3 / 3 PASS`, `15.35s`–`31.99s`):** Headless Core component execution (`homeassistant.bootstrap.async_from_config_dict`) verified `FLOAT32` `CDAB` (`swap: word`), `UINT16`, Coil `verify: {}`, `switch.turn_off` (`FC5`), `drop_response` sensor `unavailable` transition + recovery, forced disconnect + `connection_refused` all-3-entities `unavailable` transition + automatic reconnect, and clean `hass.async_stop()` exit (`rc=0`). **Limitation:** Does not start the full `hass` web UI/onboarding stack (`home-assistant-frontend` + `default_config` extras such as `numpy`/`haffmpeg`/`aiohasupervisor`).
- **FUXA `v1.3.6-3098` (`3 / 3 PASS`, `21.44s`–`21.76s`):** Full `node main.js` server configured strictly via REST API verified concurrent Modbus TCP (`Float32` `ABCD`, `UInt16`, Coil) + Modbus RTU over POSIX PTY (`UInt16`), bidirectional `POST /api/setTagValue` writes across both transports, `drop_response` `ETIMEDOUT` logging + stale cached value & frozen `ts` detection + recovery, forced disconnect + `ECONNREFUSED` + automatic reconnection, and clean shutdown. **Limitation:** FUXA retains cached tag values during transient timeouts rather than clearing them to `null`; monitoring/tests must inspect device connection status, error logs, or tag `ts` staleness.
- **InfluxData Telegraf `v1.41.0` (`3 / 3 PASS`, `5.01s`–`6.06s`, `6/6` tests per run):** Full unmodified Go `telegraf` binary (`inputs.modbus` + `outputs.file` JSON) verified `UINT16`, signed `INT16`, `FLOAT32` across all four byte/word orders (`ABCD`, `CDAB`, `BADC`, `DCBA`), Coils (`BOOL`), Discrete Inputs (`BOOL`), live VirtRig state updates, `optimization = "max_insert"` vs. `"none"` coalescing against sparse vs. contiguous VirtRig maps, `delay` (> timeout) + `drop_response` Transaction-ID alignment recovery on persistent TCP connections, `disconnect_mid_frame` + `connection_refused` automatic reconnect, two concurrent independent Telegraf processes polling one VirtRig TCP simulator, and Modbus RTU over real POSIX PTY (`file://<symlink>`) with clean teardown. **Limitation:** Under `optimization = "max_insert"`, Telegraf merges non-adjacent addresses and reads unmapped gaps, causing Modbus Exception `0x02` against VirtRig's default `allow_unmapped_reads: false`; configure a contiguous `holding_register_count` bank or use `optimization = "none"` for sparse maps.
- **Prometheus Modbus Exporter `v0.5.0` (`3 / 3 PASS`, `2.40s`–`2.41s`, `3/3` tests per run):** Full unmodified Apache-2.0 Go `RichiH/modbus_exporter` binary scraping VirtRig `modbus_tcp` via HTTP `/modbus?target=...&module=...&sub_target=...` verified `FC1` Coils (`bitOffset: 0`), `FC2` Discrete Inputs, `FC3` Holding Registers (`uint16`, signed `int16` with `factor`, `float32` across `big`/ABCD, `mixed`/BADC, `yolo`/CDAB, `little`/DCBA, and `specialValues` -> `modbus_special_value_caught`), `FC4` Input Registers, live register mutations, multi-target / `sub_target` (Unit ID 1 vs Unit ID 2) routing, `drop_response` timeout and `connection_refused` outage HTTP 500 failure + immediate scrape recovery, and 8 concurrent parallel scrapes. **Nuances:** First digit of `address` encodes the Modbus Function Code (`1`..`4`) followed by the 0-based wire offset; `dataType: bool` requires `bitOffset: 0`; `mixed` maps to `BADC` and `yolo` maps to `CDAB`.

---

## Troubleshooting

- **Loopback HTTP requests fail with `400 Bad Request` or proxy errors:** Local `HTTP_PROXY` / `HTTPS_PROXY` environment variables can intercept `127.0.0.1` traffic. `scripts/app_compat/common.py` strips proxy variables for spawned app processes and uses `urllib.request.ProxyHandler({})` for loopback requests; if running apps manually, set `NO_PROXY=127.0.0.1,localhost`.
- **Node-RED MT-SICS responses start with a stray `\n`:** `node-red-node-serialport@2.1.1` compares only the first byte of `newline` in `out: "char"` mode (`25-serial.js` L549), so `newline: "\\r\\n"` splits on `\r` alone. Always configure `newline: "\\n"`.
- **Home Assistant `modbus` fails with `No module named 'serialx'`:** Install `modbus-connection[tmodbus]==4.12.8` (including the `[tmodbus]` extra), not bare `modbus-connection==4.12.8`.
- **Home Assistant `switch` stays `off` or `FLOAT32` reads `-0.00`:** Add `verify: {}` under `switches:` so Home Assistant polls `FC1` coil state, and align VirtRig `order` (`CDAB`) with Home Assistant `swap: word`.
- **Home Assistant `hass --skip-pip` enters `recovery_mode`:** Full `hass` CLI requires `home-assistant-frontend` and `default_config` wheels. Use `scripts/app_compat/run.py homeassistant` for lightweight headless Core component verification, or install the full `homeassistant` deployment stack for UI testing.
- **FUXA logs `Modbus` driver missing or Exception `0x02` (`Illegal Data Address`):** FUXA `v1.3.6` loads `modbus-serial@8.0.19` as an optional plugin (`npm install --no-save modbus-serial@8.0.19` inside `server/`). For sparse register maps, either provision a contiguous bank in VirtRig (`holding_register_count: 16`) or enable FUXA fragmented reads (`property.options: true`).
- **Telegraf `inputs.modbus` logs `illegal data address` with `optimization = "max_insert"`:** `max_insert` coalesces registers across unmapped gaps. Either define a contiguous VirtRig register bank (`holding_register_count: 16`) or split sparse addresses into separate `[[inputs.modbus.request]]` blocks with `optimization = "none"`.
- **Prometheus `modbus_exporter` returns HTTP 500 `expected bit position on boolean data type` or wrong `float32` values:** Always set `bitOffset: 0` on `dataType: bool` metrics, encode the Modbus Function Code in the leading digit (`300000` = FC3 offset `0`, `400000` = FC4 offset `0`), and map VirtRig `BADC` to `endianness: mixed` and `CDAB` to `endianness: yolo`.
- **Cached environment corruption or version mismatch:** Pass `--reprovision` to `scripts/app_compat/run.py` to rebuild `.cache/app_compat/` cleanly.

---

## Standalone Manual Integration Recipes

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
pip install "virtrig==0.6.0"
virtrig validate nodered_bench.yaml
virtrig run nodered_bench.yaml
```

**Configure Node-RED (zero code changes):**

1. Install pinned nodes: `npm install node-red@5.0.10 node-red-contrib-modbus@5.62.1 node-red-node-serialport@2.1.1`.
2. Add a **`modbus-client`** config node pointing to `127.0.0.1:15020` (Unit ID `1`, `TCP`) and attach `modbus-read` (`FC3`, Address `0`, Quantity `3`) and `modbus-write` (`FC6`, Address `0`).
3. Add a **`serial-port`** config node with explicit path `/tmp/virtrig_scale.tty` (`9600 8N1`), **`Split input: on the character` = `\n`** *(avoid `\r\n`, which splits on `\r` alone in `node-red-node-serialport@2.1.1`)*, and send `S\r\n` through a **`serial request`** node.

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
pip install "virtrig==0.6.0"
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

---

### 3. FUXA `v1.3.6-3098` Web SCADA / HMI (Modbus TCP + Modbus RTU over POSIX PTY)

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
pip install "virtrig==0.6.0"
virtrig validate fuxa_scada.yaml
virtrig run fuxa_scada.yaml
```

**Configure FUXA (`v1.3.6-3098`, unmodified, with `modbus-serial@8.0.19`):**

1. Inside FUXA `server/`, install server deps (`npm install --omit=dev`) plus FUXA's pinned Modbus driver (`npm install --no-save modbus-serial@8.0.19`), then start FUXA: `node main.js --port 1881`.
2. In FUXA's Devices UI (or `POST /api/project`), add:
   - **ModbusTCP** device at `127.0.0.1:15022` (Slave ID `1`, `TcpPort`):
     - `TempFloat32`: `Float32`, `memaddress: 400000`, `address: 1` *(FUXA uses 1-based tag addresses -> wire offset `0`)*
     - `BatchCounter`: `UInt16`, `memaddress: 400000`, `address: 11` *(wire offset `10`)*
     - `MixerValve`: `Bool`, `memaddress: 000000`, `address: 1` *(coil offset `0`)*
   - **ModbusRTU** device at `/tmp/fuxa_rtu_plc.tty` (`9600 8N1`, `RTUBufferedPort`, Slave ID `1`):
     - `RtuReg0` (`address: 1`, `UInt16`), `RtuReg1` (`address: 2`, `UInt16`).

!!! note "Coalesced Reads vs. Strict Register Maps"
    By default (`property.options: false`), FUXA merges all holding-register tags within a 100-register window into a single contiguous `FC3` block read. Defining `holding_register_count: 16` in VirtRig models a contiguous PLC register bank; alternatively, enable FUXA's fragmented-read mode (`property.options: true`) to test sparse maps strictly.

---

### 4. InfluxData Telegraf `v1.41.0` (`inputs.modbus` over Modbus TCP & POSIX PTY RTU)

Standalone reproducible files are included in [`examples/app_compat/telegraf/`](https://github.com/WIKKIwk/VirtRig/tree/main/examples/app_compat/telegraf):

```bash
# Terminal 1 — start VirtRig Modbus TCP PLC (127.0.0.1:15023)
virtrig validate examples/app_compat/telegraf/virtrig_modbus_plc.yaml
virtrig run examples/app_compat/telegraf/virtrig_modbus_plc.yaml

# Terminal 2 — run unmodified Telegraf v1.41.0 once
telegraf --config examples/app_compat/telegraf/telegraf_modbus.conf --once
```

Expected InfluxDB line-protocol output:

```text
modbus,name=virtrig_modbus_plc,slave_id=1,type=coil valve_open=true ...
modbus,name=virtrig_modbus_plc,slave_id=1,type=discrete_input door_closed=true ...
modbus,name=virtrig_modbus_plc,slave_id=1,type=holding_register batch_count=1234i,delta_temp=-125i,temp_abcd=23.75,voltage_cdab=415.25 ...
```

---

### 5. Prometheus Modbus Exporter `v0.5.0` (`RichiH/modbus_exporter` over Modbus TCP)

Standalone reproducible files are included in [`examples/app_compat/prometheus_modbus/`](https://github.com/WIKKIwk/VirtRig/tree/main/examples/app_compat/prometheus_modbus):

```bash
# Terminal 1 — start VirtRig Modbus TCP PLC (127.0.0.1:15024)
virtrig validate examples/app_compat/prometheus_modbus/virtrig_modbus_plc.yaml
virtrig run examples/app_compat/prometheus_modbus/virtrig_modbus_plc.yaml

# Terminal 2 — start unmodified RichiH/modbus_exporter v0.5.0
modbus_exporter \
  --config.file=examples/app_compat/prometheus_modbus/modbus_exporter.yml \
  --web.listen-address=127.0.0.1:9602

# Terminal 3 — scrape Prometheus metrics
curl -s "http://127.0.0.1:9602/modbus?target=127.0.0.1:15024&module=virtrig_plc&sub_target=1"
```

---

## Contribute Additional Application Verification

Have you tested VirtRig with **ThingsBoard IoT Gateway**, **openHAB**, or a **Linux SocketCAN** application? Share reproducible verification evidence via the [Contributor Guide](../contributing/index.md) or [Contribute to Hardware Hub](../contributing/hardware-hub.md).
