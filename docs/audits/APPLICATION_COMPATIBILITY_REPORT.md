# Real-World Application Compatibility Report

**Verification Date:** 2026-12-09  
**Published VirtRig Package Tested:** `virtrig==0.6.0` (installed cleanly from PyPI into an isolated virtual environment)  
**Verification Host:** macOS (`arm64`, Apple Silicon), Python `3.12.13` (VirtRig venv), Python `3.14.7` (Home Assistant Core venv), Node.js `v22.23.1` / npm `10.9.8`  
**Strict Verification Rules:**
- Zero modifications to external application communication source code.
- Zero `virtrig` imports inside any external application.
- Zero monkey-patching of serial/network/protocol libraries.
- Real OS endpoints only (`127.0.0.1:<port>` TCP sockets and POSIX PTY `/dev/ttys*` symlinks).
- Synthetic device data only.

---

## 1. Verified Application Compatibility Matrix

| Application | Tested Version | Upstream License | Protocol & Transport Tested | Normal Read / State Update | Bidirectional Write | Timeout (`drop_response`) + Recovery | Forced Disconnect / `connection_refused` + Recovery | Verified Date |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **[Node-RED](https://nodered.org/)** (`node-red-contrib-modbus` + `node-red-node-serialport`) | `5.0.10` (`5.62.1` / `2.1.1`) | Apache-2.0 / BSD-3-Clause | `modbus_tcp` (`tcp`) + `mt_sics` (`pty`) | **PASS** | **PASS** (Modbus `FC6`) | **PASS** (`Error: Timed out` / `ERR_TIMEOUT` -> auto-recover) | **PASS** (auto-reconnect) | `2026-12-09` |
| **[Home Assistant Core](https://www.home-assistant.io/)** (`homeassistant.components.modbus`) | `2026.12.1` (`pymodbus==3.13.1`, `tmodbus==1.1.0`) | Apache-2.0 | `modbus_tcp` (`tcp`: `FLOAT32` CDAB, `UINT16`, Coil) | **PASS** | **PASS** (`switch.turn_off` `FC5`) | **PASS** (`unavailable` in `8.54s` -> recovered in `1.01s`) | **PASS** (all 3 entities `unavailable` in `1.00s` -> recovered in `1.01s`) | `2026-12-09` |
| **[FUXA](https://github.com/frangoteam/FUXA)** (Web SCADA / HMI) | `v1.3.6-3098` (`modbus-serial@8.0.19`) | MIT | `modbus_tcp` (`tcp`: `Float32` ABCD, `UInt16`, Coil) + `modbus_rtu` (`pty`) | **PASS** | **PASS** (`POST /api/setTagValue`: TCP `FC6`+`FC5`, RTU `FC6`) | **PASS** (stale value retained during fault; recovered in `6.07s`) | **PASS** (stale value retained during outage; reconnected in `3.94s`) | `2026-12-09` |

> **Honest Scope Boundary:** Only the three applications above were executed end-to-end on this host. Other researched applications (Telegraf, Prometheus `modbus_exporter`, ThingsBoard Gateway, openHAB) are **not** marked compatible here until independently executed. Windows native virtual COM (`COMx`) and Linux-only SocketCAN applications remain outside macOS host verification.

---

## 2. Independent Execution Evidence

### 2.1 Application 1 — Node-RED `5.0.10` (`node-red-contrib-modbus@5.62.1` + `node-red-node-serialport@2.1.1`)

**Configuration Interface Used:** Standard Node-RED `flows.json` + `settings.js` (HTTP endpoints exposing polled flow state, Modbus write trigger, and serial weighing request; zero code changes to Node-RED or its contrib nodes).

**VirtRig `v0.6.0` Virtual Devices:**
- `modbus_tcp` over `tcp` (`127.0.0.1:<ephemeral>`, unit `1`, holding registers `0..2 = [100, 2500, 42]`).
- `mt_sics` weighing scale over real POSIX `pty` (`symlink` configured; initial gross weight `42.50 g`, stable).

**Observed Results (6 / 6 Scenarios Passed):**
1. **Initial Modbus TCP poll (`FC3`, HR `0..2`):** Node-RED `modbus-read` returned `[100, 2500, 42]` with `0` errors.
2. **VirtRig state update (`HR[1] = 3125`):** Node-RED live poll updated automatically to `[100, 3125, 42]`.
3. **Bidirectional Modbus write (`modbus-write` `FC6`, `HR[0] = 777`):** VirtRig register state updated to `777` and subsequent Node-RED poll confirmed `[777, 3125, 42]`.
4. **Timeout fault (`drop_response`) + recovery:** Node-RED caught `Error: Timed out` (`mb_count_delta = 0` during fault). Clearing `drop_response` and updating `HR[1] = 4000` produced automatic recovery to `[777, 4000, 42]`.
5. **Outage fault (`connection_refused`) + reconnect recovery:** Node-RED logged connection errors during refusal; clearing refusal and setting `HR[0] = 888` produced automatic reconnection and updated poll `[888, 4000, 42]`.
6. **MT-SICS Weighing Scale over POSIX PTY (`node-red-node-serialport` `serial request`):**
   - Initial `S\r\n` -> `{'reply': 'S S      42.50 g\r', 'status': 'OK'}` (with `newline: "\\r\\n"`).
   - After VirtRig weight update (`88.25 g`) -> `{'reply': '\nS S      88.25 g\r', 'status': 'OK'}` (revealing upstream delimiter split nuance — see §3.1).
   - During `drop_response` -> `{'reply': '\n', 'status': 'ERR_TIMEOUT'}`.
   - After clearing `drop_response` -> recovered cleanly to `{'reply': 'S S      88.25 g\r', 'status': 'OK'}`.
   - **Follow-up verification with `newline: "\\n"`:** Consecutive `S\r\n` requests returned cleanly framed `'S S       0.00 g\r\n'` with **zero** leftover `\n` byte bleed-over.

---

### 2.2 Application 2 — Home Assistant Core `2026.12.1` (`homeassistant.components.modbus`)

**Configuration Interface Used:** Standard Home Assistant `configuration.yaml` (`modbus:` platform with `sensors:` and `switches:`) bootstrapped headlessly via Home Assistant's own `homeassistant.bootstrap.async_from_config_dict` in a separate Python `3.14.7` process (zero modifications to Home Assistant Core or `components/modbus`).

**VirtRig `v0.6.0` Virtual Device:**
- `modbus_tcp` over `tcp` (`127.0.0.1:<ephemeral>`, unit `1`):
  - `typed_holding_registers`: `address: 0`, `data_type: float32`, `value: 65.25`, `order: CDAB` (word-swapped IEEE 754).
  - `holding_registers`: `{10: 42}` (`UINT16`).
  - `coils`: `{0: True}`.

**Observed Results (5 / 5 Scenarios Passed, Total Runtime `16s`):**
1. **Initial poll (`FLOAT32` CDAB + `UINT16` + Coil `verify: {}`):**
   `{'sensor.reactor_temperature': '65.25', 'sensor.batch_counter': '42', 'switch.mixer_valve': 'on'}`
2. **VirtRig live state update (`FLOAT32` CDAB `78.50`, `UINT16` `99`):**
   `{'sensor.reactor_temperature': '78.50', 'sensor.batch_counter': '99', 'switch.mixer_valve': 'on'}`
3. **Bidirectional write (`switch.turn_off` -> `FC5` Write Single Coil):**
   HA updated to `switch.mixer_valve: 'off'` and verified via readback; VirtRig state store confirmed `coils[0] == False`.
4. **Timeout fault (`drop_response`) + automatic recovery:**
   - Fault injected -> HA marked `sensor.reactor_temperature` and `sensor.batch_counter` `'unavailable'` after `8.54s` (matching upstream retry/timeout cycle).
   - Fault cleared + `HR[10] = 101` -> HA recovered automatically in **`1.01s`** to `{'sensor.reactor_temperature': '78.50', 'sensor.batch_counter': '101', 'switch.mixer_valve': 'off'}`.
5. **Forced disconnect (`disconnect_all()`) + `connection_refused` outage + automatic reconnect:**
   - Outage injected -> HA marked **all three entities** (`sensor.reactor_temperature`, `sensor.batch_counter`, `switch.mixer_valve`) `'unavailable'` in **`1.00s`**.
   - Outage cleared + `HR[10] = 105` -> HA reconnected automatically and recovered in **`1.01s`** to `{'sensor.reactor_temperature': '78.50', 'sensor.batch_counter': '105', 'switch.mixer_valve': 'off'}`.

---

### 2.3 Application 3 — FUXA `v1.3.6-3098` (Web SCADA / HMI)

**Configuration Interface Used:** Standard unmodified FUXA server (`node main.js --port <port> --userDir <dir>`) with official `modbus-serial@8.0.19` driver, configured strictly via FUXA's native REST API (`GET /api/project`, `POST /api/project`, `GET /api/getTagValue`, `POST /api/setTagValue`).

**VirtRig `v0.6.0` Virtual Devices (Running Concurrently):**
- `fuxa_tcp_plc`: `modbus_tcp` over `tcp` (`127.0.0.1:<ephemeral>`, `holding_register_count: 16`, `FLOAT32` `ABCD` `42.75` at HR `0..1`, `UINT16` `123` at HR `10`, `coils: {0: True}`).
- `fuxa_rtu_plc`: `modbus_rtu` over real POSIX `pty` (`symlink` configured, `holding_registers: {0: 512, 1: 1024}`).

**Observed Results (5 / 5 Scenarios Passed, Total Runtime `22s`):**
1. **Initial SCADA poll across BOTH TCP and POSIX PTY RTU:**
   `{'t_temp': 42.75, 't_cnt': 123, 't_valve': 1, 't_rtu_0': 512, 't_rtu_1': 1024}`
2. **VirtRig state updates (TCP `Float32` -> `89.5`, `UInt16` -> `456`; RTU PTY `HR[0]` -> `2048`):**
   `{'t_temp': 89.5, 't_cnt': 456, 't_rtu_0': 2048}`
3. **Bidirectional SCADA writes (`POST /api/setTagValue` -> TCP `FC6` + `FC5` and RTU PTY `FC6`):**
   FUXA wrote `t_cnt=789`, `t_valve=0`, `t_rtu_1=3333` -> confirmed in FUXA readback **and** inside VirtRig state stores (`TCP HR[10]=789`, `coil[0]=False`, `RTU HR[1]=3333`).
4. **Timeout fault (`drop_response`) + recovery:**
   - During `drop_response` (while VirtRig `HR[10]` was updated to `900`), FUXA logged `TransactionTimedOutError (ETIMEDOUT)` and `GET /api/getTagValue` retained the last cached value `789` (proving `900` was blocked by the fault).
   - After clearing `drop_response`, FUXA automatically recovered and polled `{'t_cnt': 900}` in **`6.07s`**.
5. **Forced disconnect + `connection_refused` outage + reconnect recovery:**
   - During outage (while `HR[10]` was updated to `999`), FUXA logged `PortNotOpenError (ECONNREFUSED)` and retained stale cached value `900` (`ts` frozen).
   - After clearing outage, FUXA reconnected automatically and recovered `{'t_cnt': 999, 't_temp': 89.5}` in **`3.94s`**.

---

## 3. Evidence-Driven Gap Analysis

Every friction point encountered during live execution was traced directly to upstream source code and classified honestly by root cause (**Application**, **OS**, or **VirtRig**). **Zero VirtRig protocol or transport defects were uncovered across all 16 live scenarios.**

| # | Observed Behavior | Root Cause Owner | Upstream Source / Evidence | Proven Resolution (No Code Patches) |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **Node-RED `serial-port` splits `\r\n` on `\r` alone:** Configuring `out: "char"` with `newline: "\\r\\n"` caused message #1 to end in `\r` and message #2 to begin with leftover `\n` (`"\nS S      88.25 g\r"`). | **Application** (`node-red-node-serialport@2.1.1`) | `serial-port` `out: "char"` splits on a single character delimiter when `\r\n` is supplied rather than matching a 2-byte sequence. | Configure `newline: "\\n"` (`0x0A`) in the Node-RED `serial-port` node (empirically verified: returns cleanly framed `"S S      ... g\r\n"` with zero byte bleed-over). |
| **2** | **POSIX PTY not listed in serial UI dropdowns:** Node-RED's `serial-port` node and FUXA's Modbus RTU UI cannot auto-enumerate VirtRig's POSIX PTY symlink. | **OS / Capability Level 1** (Linux/macOS PTY) | Documented in [`TRANSPARENT_PORT_DISCOVERY.md`](../research/TRANSPARENT_PORT_DISCOVERY.md): `pty` provides Level 1 explicit path access, not OS USB/udev/IOKit Level 2 enumeration. | Enter the configured `transport.options.symlink` path explicitly in the app's serial port field (or use Linux `dummy_hcd` + `f_acm` for Level 3 discovery). |
| **3** | **Home Assistant `modbus.switch` defaults to `off` and never polls coils without `verify`:** Omitting `verify: {}` left `switch.mixer_valve` stuck at `'off'` even when VirtRig `coil[0]` was `True`, and prevented it from going `'unavailable'` on timeout. | **Application** (`homeassistant/components/modbus/entity.py` L326–391) | `ModbusToggleEntity.__init__` sets `self._verify_active = False` when `CONF_VERIFY` is omitted; `_async_update()` returns early without issuing `FC1`. | Include `verify: {}` on Modbus switches in `configuration.yaml` (official Home Assistant YAML option). |
| **4** | **Home Assistant `FLOAT32` word-order mismatch silently yields `-0.00`:** Reading VirtRig's default `ABCD` `65.25` with HA `swap: word` decoded `0x80004282` (`-2.38585e-41`), formatted as `'-0.00'` at `precision: 2`. | **Configuration Alignment** (Modbus spec has no wire-level endianness header) | `entity.py` L228–231 reverses 16-bit words when `swap: word` is set (`CDAB`). | Match VirtRig `typed_holding_registers[].order` to HA `swap`: `ABCD` <-> omit `swap`; `CDAB` <-> `swap: word`; `BADC` <-> `swap: byte`; `DCBA` <-> `swap: word_byte`. |
| **5** | **Headless `hass --skip-pip` without `home-assistant-frontend` enters `recovery_mode`:** Running `hass --skip-pip` in minimal CI environments without the ~250 MB frontend wheel fails `frontend` setup, causing HA to enter `recovery_mode` and close the user `modbus` hub. | **Application** (`homeassistant` bootstrap) | Confirmed in live logs: `recovery_mode` closed `virtrig_plc` immediately after opening. | In full deployments install standard `homeassistant` (with frontend); in minimal headless CI harnesses call `homeassistant.bootstrap.async_from_config_dict` with `frame.async_setup` and `loader.async_setup`. |
| **6** | **FUXA coalesced block reads trigger Modbus Exception `0x02` on sparse VirtRig maps:** With default `property.options: false`, FUXA coalesced tags at HR `0..1` and HR `10` into a single `FC3(start=0, count=11)` read. VirtRig rejected unmapped gaps `2..9` with Exception `0x02`. | **Application + Strict PLC Modeling** (`fuxa/server/runtime/devices/modbus/index.js` L148–157 & L214–243) | VirtRig's default `allow_unmapped_reads: false` faithfully enforces strict PLC memory-map boundaries, exposing SCADA coalescing behavior just like real hardware. | Either provision a contiguous bank in VirtRig (`holding_register_count: 16` or `allow_unmapped_reads: true`) **or** enable FUXA's fragmented-read mode (`property.options: true`). |
| **7** | **FUXA caches stale tag values during transient outages:** Unlike Home Assistant (which transitions entities to `'unavailable'`), FUXA's `GET /api/getTagValue` retained the last polled tag value and frozen `ts` during `drop_response` and `connection_refused`, while logging `ETIMEDOUT` / `ECONNREFUSED`. | **Application** (`fuxa/server/runtime/devices/modbus/index.js` L154–156 & L754–766) | FUXA clears `varsValue` only on `connect-error` / `disconnect`, not immediately on `_readMemory` timeout errors. | SCADA operators and integration tests asserting FUXA failure behavior should inspect device connection status (`connect-error` / `connect-off`) and tag timestamp staleness (`ts`), not only `value === null`. |

---

## 4. Conclusions & Contributor Opportunities

1. **VirtRig `v0.6.0` works out of the box** with unmodified Node-RED `5.0.10`, Home Assistant Core `2026.12.1`, and FUXA `v1.3.6` across Modbus TCP, Modbus RTU over POSIX PTY, and MT-SICS over POSIX PTY—including live state changes, bidirectional writes, timeout injection, forced disconnects, and automatic reconnection.
2. **Real applications expose real integration nuances** (FUXA coalesced reads vs. strict PLC register maps, Home Assistant `verify: {}` and `swap: word`, Node-RED `\n` serial framing, FUXA stale-value caching on timeout) that self-authored mock tests never catch.
3. **Justified New Community Contribution Opportunity:** Testing Go-based telemetry collectors (`InfluxData Telegraf inputs.modbus` and `Prometheus modbus_exporter`, especially Telegraf's documented Modbus transaction-ID / coalescing edge cases) is drafted locally in [`docs/issues/20-intermediate-telegraf-modbus-app-compat.md`](../issues/20-intermediate-telegraf-modbus-app-compat.md) (not opened remotely without maintainer approval).

---

## 5. Milestone 16 Audit & Reproducible Automation Update (`2026-12-09`)

### 5.1 Audit of Milestone 15 Evidence & Resolved Inconsistencies

Auditing the Milestone 15 reports and regenerating the environments from scratch uncovered five evidence/documentation gaps that are now explicitly resolved:

1. **Missing reproducible automation:** Milestone 15 ran ad-hoc commands in temporary directories that were discarded after execution. All three suites are now codified in [`scripts/app_compat/`](../../scripts/app_compat/) with pinned dependency manifests, SHA-256 tarball verification (`fuxa/manifest.json`), isolated PyPI `virtrig==0.6.0` verification, readiness/state polling, and deterministic process + PTY cleanup.
2. **Node-RED LF (`\n`) framing verification scope:** In Milestone 15 §2.1, the 6-scenario run used `newline: "\\r\\n"` (which exhibited `\n` bleed-over on subsequent messages and `reply: '\n'` on timeout because `node-red-node-serialport@2.1.1` `25-serial.js` L549 checks only `c === splitc[0]`), while the `newline: "\\n"` check was run only in an ad-hoc snippet against a default `0.00 g` scale. Milestone 16 now verifies `newline: "\\n"` end-to-end inside `scripts/app_compat/nodered/test_nodered.py`: initial `S\r\n` -> `'S S      42.50 g\r\n'`, live weight update -> `'S S      88.25 g\r\n'`, consecutive read -> `'S S      88.25 g\r\n'` (zero leftover bytes), `drop_response` -> `{'reply': None, 'status': 'ERR_TIMEOUT'}` (zero leftover `\n`), and recovery -> `'S S      91.75 g\r\n'`.
3. **Full application vs. headless component execution:** Milestone 15's Hardware Hub table did not distinguish execution modes. Documentation now explicitly classifies **Node-RED** (`node-red` server) and **FUXA** (`node main.js` SCADA server) as **full application server execution**, and **Home Assistant Core** (`homeassistant.bootstrap.async_from_config_dict` in an isolated Python `3.14` process) as **headless Core component execution** (because full `hass --skip-pip` without `home-assistant-frontend` + `default_config` wheels such as `numpy`, `haffmpeg`, and `aiohasupervisor` enters `recovery_mode`).
4. **Unverified Linux OS claim:** Milestone 15's table noted `*(Linux compatible)*` before executing on Linux. The compatibility matrix now states `macOS arm64` as locally verified (`3 / 3` repeats) and references the manually triggered Linux CI workflow [`.github/workflows/app-compat.yml`](../../.github/workflows/app-compat.yml) (`ubuntu-latest`) separately until executed.
5. **Omitted upstream install details:** Re-provisioning from scratch confirmed two required upstream installation steps omitted from Milestone 15 notes:
   - Home Assistant `modbus` requires `modbus-connection[tmodbus]==4.12.8` (including the `[tmodbus]` extra, which installs `serialx==1.15.1`), not bare `modbus-connection==4.12.8`.
   - FUXA `v1.3.6-3098` loads `modbus-serial@8.0.19` as an optional plugin (`server/runtime/plugins/index.js` L294), requiring `npm install --no-save modbus-serial@8.0.19` inside `server/`.

### 5.2 Reproducible Suite Execution & Repeated-Run Reliability (`macOS arm64`)

Command executed:

```bash
python3 scripts/app_compat/run.py all --repeats 3 --artifacts-dir /tmp/virtrig-m16-artifacts
```

| Suite | Execution Mode | Isolated Cache Footprint | Runs Passed | Min / Median / Max Duration | Orphan Processes / Leaked PTY Symlinks / Artifact Path Leaks |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **`nodered`** (`5.0.10`) | Full server (`node-red`) | `131 MB` | **3 / 3** | `5.92s` / `6.80s` / `7.24s` | `0` / `0` / `0` |
| **`homeassistant`** (`2026.12.1`) | Headless Core bootstrap | `628 MB` | **3 / 3** | `15.35s` / `15.44s` / `31.99s` *(cold `.pyc` on Run 1)* | `0` / n/a / `0` |
| **`fuxa`** (`v1.3.6-3098`) | Full server (`node main.js`) | `315 MB` | **3 / 3** | `21.44s` / `21.50s` / `21.76s` | `0` / `0` / `0` |
| **`virtrig==0.6.0` runner venv** | Isolated PyPI `site-packages` | `22 MB` | **9 / 9 total** | Cold provision (all 4 envs): `44.81s` | `0` / `0` / `0` |

### 5.3 Manual CI Integration Architecture

Added [`.github/workflows/app-compat.yml`](../../.github/workflows/app-compat.yml) as a separate, manually triggered (`workflow_dispatch`) workflow rather than a mandatory PR check (~1.1 GB of third-party runtimes should not block routine contributor PRs). The workflow enforces `permissions: contents: read`, zero secrets, bounded `timeout-minutes: 20` per matrix job (`nodered`, `homeassistant`, `fuxa`), `/usr/bin/time -v` + `du -sh` resource telemetry, and sanitized log/JUnit/JSON artifact uploads (`retention-days: 7`).


---

## Milestone 27 — InfluxData Telegraf `v1.41.0` (`inputs.modbus`) Integration (2026-12-15)

Added a fourth reproducible, SHA-256-verified third-party application compatibility suite in `scripts/app_compat/telegraf/` (`manifest.json` + `test_telegraf.py`) and standalone user recipe in `examples/app_compat/telegraf/`, wired into `scripts/app_compat/run.py` and `.github/workflows/app-compat.yml` (`suite: telegraf` and `all`).

- **Tested Upstream Binary:** Official unmodified InfluxData Telegraf `v1.41.0` (`git: HEAD@15a44186`, MIT license; `darwin_arm64` SHA-256 `ca7bfcb6baffb39a1fb4f41ab92ded58ea25a1664f6411dff5f58cf3afef88c1`; `linux_amd64` SHA-256 `8e10ad9f5e9fec08050bdefb435fb34618cc86fde6d0fabb0eae1ace3192ccdd`).
- **Repeated-Run Reliability (`3 / 3 PASS` against published PyPI `virtrig==0.6.0` on macOS `arm64`):** `5.01s`–`6.06s` (median `5.03s`, `6/6` tests per run, `0` flakes, `0` orphan processes).
- **Verified Scenarios:**
  1. `UINT16`, signed `INT16` (`-125`), `FLOAT32` in all four byte/word orders (`ABCD`, `CDAB`, `BADC`, `DCBA`), Coils (`BOOL`), Discrete Inputs (`BOOL`), and live VirtRig `set_state` updates.
  2. Coalescing behavior: `optimization = "max_insert"` against sparse strict VirtRig maps (`allow_unmapped_reads: false`) returns Modbus Exception `0x02` (`Illegal Data Address`), while `optimization = "none"` or a contiguous `holding_register_count: 16` bank succeeds cleanly.
  3. Timeout and Transaction-ID recovery: `delay` (`450ms` > Telegraf `250ms` timeout) + `drop_response` on persistent TCP (`close_connection_after_gather = false`). Telegraf `v1.41.0` redials on `i/o timeout` and maintains exact post-recovery register alignment (`4444`, `5555`, `6666`) with zero Transaction-ID shift across consecutive polls.
  4. Forced disconnect + `connection_refused` outage and automatic reconnection delivering fresh post-outage values (`777 -> 888`).
  5. Two concurrent independent Telegraf processes polling one VirtRig `modbus_tcp` endpoint simultaneously during live state updates.
  6. Modbus RTU serial polling over a real VirtRig POSIX PTY (`controller = "file://<symlink>"`, `transmission_mode = "RTU"`) with live update and verified symlink teardown.


---

## Milestone 28 — Prometheus Modbus Exporter `v0.5.0` (`RichiH/modbus_exporter`) Integration (2026-12-15)

Added a fifth reproducible, SHA-256-verified third-party application compatibility suite in `scripts/app_compat/prometheus_modbus/` (`manifest.json` + `test_prometheus_modbus.py`) and standalone user recipe in `examples/app_compat/prometheus_modbus/`, wired into `scripts/app_compat/run.py` and `.github/workflows/app-compat.yml`.

- **Tested Upstream Binary:** Official unmodified `RichiH/modbus_exporter` `v0.5.0` (`rev 376f85cadf`, Apache-2.0 license; `darwin_arm64` SHA-256 `f55200493409756329a18b887db2f5defb433b34caed76fc126aea2d7cd554f9`; `linux_amd64` SHA-256 `82e51b025a1d0ba5ad0017a4b2682d3b088c92033c5929acee42900e3361d270`).
- **Repeated-Run Reliability (`3 / 3 PASS` against published PyPI `virtrig==0.6.0` on macOS `arm64`):** `2.40s`–`2.41s` (median `2.41s`, `3/3` tests per run, `0` flakes, `0` orphan processes).
- **Verified Scenarios & Confirmed Upstream Nuances:**
  1. All four Modbus Function Codes (`1`=FC1 Coils with `bitOffset: 0`, `2`=FC2 Discrete Inputs, `3`=FC3 Holding Registers, `4`=FC4 Input Registers), `uint16`, signed `int16` with `factor` scaling, `float32` across all four byte/word orders (`big`=ABCD, `mixed`=BADC, `yolo`=CDAB, `little`=DCBA), `specialValues` (`modbus_special_value_caught`), and live VirtRig state updates.
  2. Multi-target & `sub_target` (Unit ID `1` vs Unit ID `2`) routing through one exporter process.
  3. Fault injection (`drop_response` timeout and `connection_refused` outage -> HTTP 500 scrape failure -> immediate HTTP 200 recovery with updated register values) plus 8 concurrent parallel Prometheus scrapes.
