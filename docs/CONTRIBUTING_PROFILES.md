# Contributing Device Profiles (No Core Changes Required)

Many industrial devices—label printers, barcode scanners, temperature controllers, simple PLCs, and ASCII sensors—can be simulated purely with a declarative YAML profile using VirtRig's built-in `generic_tcp`, `modbus_tcp`, or `mt_sics` adapters.

---

## 1. Create a Profile File

Add your YAML file under `examples/profiles/<device_name>.yaml`. Include:
- A comment stating the protocol/device class and how to run it via `virtrig run`.
- Deterministic `seed`.
- Realistic `initial_state` and `protocol_options`.
- A clear note on any unsupported vendor commands.

Example (`examples/profiles/generic_tcp.yaml`):

```yaml
seed: 42
devices:
  - id: temp-sensor
    protocol: generic_tcp
    transport:
      type: tcp
      host: 127.0.0.1
      port: 9100
    framing:
      mode: delimiter
      delimiter: "\r\n"
    initial_state:
      temperature: 22.5
      status: OK
      reads: 0
    protocol_options:
      rules:
        - match: "PING"
          response: "PONG"
        - match: "READ?"
          response: "TEMP={temperature} STATUS={status} READS={reads}"
          increment_state:
            reads: 1
      default_response: "ERR UNKNOWN_CMD"
```

---

## 2. Validate & Test Against a Real Client

```bash
# 1. Validate schema & references
virtrig validate examples/profiles/<device_name>.yaml

# 2. Start locally and test with an independent TCP/Modbus client
virtrig run examples/profiles/<device_name>.yaml
```

Add a short `pytest` test using `virtrig_sync` or `virtrig_harness` verifying at least one happy-path request and one error/edge-case request over a real loopback socket.

---

## 3. Submit Your PR

- Never include proprietary vendor firmware binaries, copyrighted manuals, or private company credentials/IPs.
- Cite publicly available protocol documentation when modeling a standard device interface.
