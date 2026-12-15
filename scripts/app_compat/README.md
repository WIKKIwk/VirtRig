# Third-Party Application Compatibility Suites (`scripts/app_compat/`)

Reproducible, automated integration suites verifying the **published PyPI `virtrig==0.6.0` package** against unmodified third-party industrial and automation applications over real local TCP sockets and POSIX PTY serial endpoints.

## Design Principles

- **Published package verification:** Every test asserts `virtrig==0.6.0` is imported from an isolated `site-packages` virtual environment (never the editable repository working tree).
- **Zero upstream modifications:** No source edits, no `virtrig` imports, and no monkey-patching inside any external application.
- **Version-pinned isolated environments:** Managed via standard package managers (`uv`, `npm`) and SHA-256 checksum verification (`fuxa/manifest.json`, `telegraf/manifest.json`, `prometheus_modbus/manifest.json`) inside `.cache/app_compat/` (gitignored).
- **Deterministic synchronization:** Uses bounded readiness and state polling (`poll_until`) instead of blind fixed sleeps, with guaranteed process-group and PTY symlink teardown.

## Applications & Execution Modes

| Suite | Application & Exact Pins | Execution Mode | Protocols & Transports |
| :--- | :--- | :--- | :--- |
| `nodered` | Node-RED `5.0.10`, `node-red-contrib-modbus@5.62.1`, `node-red-node-serialport@2.1.1` | **Full application server** (`node-red` CLI + HTTP runtime) | `modbus_tcp` (`tcp`), `mt_sics` (`pty`, LF `\n` framing) |
| `homeassistant` | Home Assistant Core `2026.12.1`, `pymodbus==3.13.1`, `modbus-connection[tmodbus]==4.12.8`, `tmodbus==1.1.0` | **Headless Core component bootstrap** (`homeassistant.bootstrap.async_from_config_dict` in an isolated Python 3.14 process, without `home-assistant-frontend` / `default_config` extras) | `modbus_tcp` (`tcp`: `FLOAT32` `CDAB`, `UINT16`, Coil `verify: {}`) |
| `fuxa` | FUXA `v1.3.6-3098` (`56f9703520`), `modbus-serial@8.0.19` | **Full application server** (`node main.js` Web SCADA/HMI + native REST API) | `modbus_tcp` (`tcp`: `Float32` `ABCD`, `UInt16`, Coil) + `modbus_rtu` (`pty`) |
| `telegraf` | InfluxData Telegraf `v1.41.0` (`inputs.modbus`, MIT) | **Full unmodified Go telemetry agent** (`telegraf --config`, SHA-256-verified official binary) | `modbus_tcp` (`tcp`: `UINT16`, `INT16`, `FLOAT32` `ABCD`/`CDAB`/`BADC`/`DCBA`, Coil, Discrete Input, `max_insert` vs `none`, timeout + TXID recovery, outage reconnect, concurrent agents) + `modbus_rtu` (`pty`) |
| `prometheus_modbus` | Prometheus Modbus Exporter (`RichiH/modbus_exporter` `v0.5.0`, Apache-2.0) | **Full unmodified Go HTTP exporter** (`modbus_exporter`, SHA-256-verified official binary) | `modbus_tcp` (`tcp`: `FC1` Coil, `FC2` Discrete Input, `FC3` Holding `uint16`/`int16`/`float32` `big`/`mixed`/`yolo`/`little`, `factor`, `specialValues`, `FC4` Input, `sub_target` multi-unit routing, timeout & outage recovery, concurrent HTTP scrapes) |
| `binarykits_zpl` | `BinaryKits.Zpl.Viewer` `1.3.1` (pinned, MIT; see transitive dependency notice in README) via a local .NET 8 CLI helper | **Subprocess-isolated comparison harness** (`scripts/app_compat/binarykits_zpl/binarykits_backend.py`, opt-in; offline, no Labelary) | ZPL II cross-renderer diff at 8/12 dpmm: dimensions + `zxing-cpp` barcode parity + MAE/bbox report. See [`binarykits_zpl/README.md`](binarykits_zpl/README.md); run it directly, it is not a `run.py` suite |

## Prerequisites

- **OS:** Linux or macOS (`pty` tests require POSIX; Windows cannot run POSIX PTY suites).
- **Tools on `PATH`:** `python3` (3.9+), `uv` (provisions Python `3.12` and `3.14`), `node` (`v22.x`) & `npm`, `curl`, `tar`.
- **Network access:** Needed on first run to fetch `virtrig==0.6.0`, npm packages, Home Assistant wheels, and the SHA-256-verified FUXA, Telegraf, and Prometheus `modbus_exporter` tarballs into `.cache/app_compat/`. Subsequent runs reuse the local cache automatically.

## Commands

Run a single application suite:

```bash
python3 scripts/app_compat/run.py nodered
python3 scripts/app_compat/run.py homeassistant
python3 scripts/app_compat/run.py fuxa
python3 scripts/app_compat/run.py telegraf
python3 scripts/app_compat/run.py prometheus_modbus
```

Run all five suites, optionally with repeated runs and sanitized log/JSON artifacts:

```bash
python3 scripts/app_compat/run.py all
python3 scripts/app_compat/run.py all --repeats 3 --artifacts-dir /tmp/virtrig-app-compat
```

Force clean re-provisioning of cached environments:

```bash
python3 scripts/app_compat/run.py all --reprovision
```

Run the optional BinaryKits.Zpl cross-renderer comparison (requires the
.NET 8 SDK; provisioning performs a one-time NuGet restore, rendering is
offline):

```bash
python3 scripts/app_compat/binarykits_zpl/cross_renderer_compare.py --build-helper
python3 scripts/app_compat/binarykits_zpl/cross_renderer_compare.py --report-json /tmp/cross_report.json
```
