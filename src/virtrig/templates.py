"""Bundled starter YAML profiles for ``virtrig init`` so PyPI installs work standalone."""

from __future__ import annotations

STARTER_PROFILES: dict[str, str] = {
    "generic_tcp": """\
# VirtRig Generic TCP starter profile
# Run: virtrig run generic_tcp.yaml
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
      delimiter: "\\r\\n"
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
        - match: "^SET TEMP (?P<temperature>[0-9]+\\\\.?[0-9]*)$"
          match_type: regex
          response: "ACK TEMP={temperature}"
      default_response: "ERR UNKNOWN_CMD"
""",
    "modbus_tcp": """\
# VirtRig Modbus TCP PLC starter profile
# Run: virtrig run modbus_tcp.yaml
seed: 42
devices:
  - id: plc-1
    protocol: modbus_tcp
    transport:
      type: tcp
      host: 127.0.0.1
      port: 5020
    protocol_options:
      unit_ids: [1]
      coils:
        0: false
        1: false
      discrete_inputs:
        0: true
        1: false
      input_registers:
        0: 235
        1: 1013
      holding_registers:
        0: 100
        1: 0
        10: 200
      read_only_holding_registers: [10]
""",
    "modbus_rtu": """\
# VirtRig Modbus RTU-over-TCP starter profile
# Run: virtrig run modbus_rtu.yaml
# Use RTU framing (not Modbus TCP) on the client, unit ID 1.
seed: 42
devices:
  - id: rtu-plc
    protocol: modbus_rtu
    # On Linux/macOS, replace this transport block with `transport: {type: pty}`
    # to use a POSIX pseudo-terminal instead of a TCP socket.
    transport:
      type: tcp
      host: 127.0.0.1
      port: 5021
    protocol_options:
      unit_ids: [1]
      holding_registers:
        0: 100
      # Read two holding registers starting at address 10 (low word first).
      typed_holding_registers:
        - address: 10
          data_type: float32
          value: 23.4  # Temperature in degrees Celsius
          order: CDAB
          read_only: true
""",
    "mt_sics": """\
# VirtRig MT-SICS industrial weighing scale starter profile
# Run: virtrig run mt_sics.yaml
seed: 42
devices:
  - id: bench-scale
    protocol: mt_sics
    transport:
      type: tcp
      host: 127.0.0.1
      port: 9200
    protocol_options:
      model: IND570-SIM
      serial_number: VR-SCALE-0001
      unit: g
      precision: 2
      max_capacity: 3000.0
      min_capacity: -50.0
      zero_range_min: -200.0
      zero_range_max: 200.0
      sir_interval_ms: 100.0
      initial_gross_weight: 125.50
      initial_stable: true
""",
}
