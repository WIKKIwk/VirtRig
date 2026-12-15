# InfluxData Telegraf `inputs.modbus` + VirtRig Example

Reproducible configuration files demonstrating unmodified InfluxData Telegraf
(`v1.41.0`) polling VirtRig's `modbus_tcp` simulator over loopback TCP
(`127.0.0.1:15023`).

## Quick Start

1. Start VirtRig in one terminal:

```bash
virtrig validate examples/app_compat/telegraf/virtrig_modbus_plc.yaml
virtrig run examples/app_compat/telegraf/virtrig_modbus_plc.yaml
```

2. Run unmodified Telegraf in a second terminal:

```bash
telegraf --config examples/app_compat/telegraf/telegraf_modbus.conf --once
```

## Automated Reproducible Suite

To run the full automated compatibility suite (typed registers, all 4 byte/word
orders, `optimization = "max_insert"` vs `"none"`, timeout + Transaction-ID
recovery, forced disconnect + `connection_refused` reconnect, concurrent polling,
and POSIX PTY Modbus RTU):

```bash
python3 scripts/app_compat/run.py telegraf --repeats 3
```
