#!/usr/bin/env python3
"""Independent Modbus TCP client for Tutorial 1 (zero VirtRig imports).

Usage:
    python examples/tutorials/modbus_plc/client_check.py 127.0.0.1 15020
"""

from __future__ import annotations

import sys

from pymodbus.client import ModbusTcpClient


def main(argv: list[str]) -> int:
    host = argv[1] if len(argv) > 1 else "127.0.0.1"
    port = int(argv[2]) if len(argv) > 2 else 15020

    client = ModbusTcpClient(host=host, port=port, timeout=1.5)
    if not client.connect():  # type: ignore[no-untyped-call]
        print(f"ERROR: Could not connect to Modbus PLC at {host}:{port}", file=sys.stderr)
        return 1

    try:
        # 1. Read holding registers 0..1 (setpoint RPM & discharge temperature)
        rr = client.read_holding_registers(address=0, count=2, device_id=1)
        if rr.isError():
            print(f"ERROR: Read holding registers failed: {rr}", file=sys.stderr)
            return 2
        print(f"INITIAL_REGISTERS={rr.registers}")

        # 2. Write a new setpoint to register 0 and read it back
        wr = client.write_register(address=0, value=1450, device_id=1)
        if wr.isError():
            print(f"ERROR: Write register 0 failed: {wr}", file=sys.stderr)
            return 3
        rr2 = client.read_holding_registers(address=0, count=1, device_id=1)
        if rr2.isError():
            print(f"ERROR: Read-back failed: {rr2}", file=sys.stderr)
            return 4
        print(f"UPDATED_SETPOINT={rr2.registers[0]}")

        # 3. Verify read-only register 1 rejects writes with Modbus exception 0x02
        ro = client.write_register(address=1, value=99, device_id=1)
        if not ro.isError():
            print("ERROR: Expected read-only register 1 write to fail", file=sys.stderr)
            return 5
        print(f"READ_ONLY_REJECTED={ro}")
        return 0
    finally:
        client.close()  # type: ignore[no-untyped-call]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
