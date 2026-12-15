# Prometheus Modbus Exporter (`RichiH/modbus_exporter`) + VirtRig Example

Reproducible configuration files demonstrating unmodified
[Prometheus Modbus Exporter](https://github.com/RichiH/modbus_exporter) (`v0.5.0`,
Apache-2.0) scraping VirtRig's `modbus_tcp` simulator over loopback TCP
(`127.0.0.1:15024`).

## Quick Start

1. Start VirtRig in one terminal:

```bash
virtrig validate examples/app_compat/prometheus_modbus/virtrig_modbus_plc.yaml
virtrig run examples/app_compat/prometheus_modbus/virtrig_modbus_plc.yaml
```

2. Start `modbus_exporter` in a second terminal:

```bash
modbus_exporter \
  --config.file=examples/app_compat/prometheus_modbus/modbus_exporter.yml \
  --web.listen-address=127.0.0.1:9602
```

3. Scrape Prometheus metrics:

```bash
curl -s "http://127.0.0.1:9602/modbus?target=127.0.0.1:15024&module=virtrig_plc&sub_target=1"
```

## Automated Reproducible Suite

```bash
python3 scripts/app_compat/run.py prometheus_modbus --repeats 3
```
