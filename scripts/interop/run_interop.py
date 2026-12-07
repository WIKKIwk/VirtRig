"""Orchestrates live VirtRig devices and drives independent non-Python interop clients.

Usage:
    uv run python scripts/interop/run_interop.py <client_command...>

Passes a single JSON argument describing bound localhost ports (`ctrl_port`,
`plc_tcp_port`, `plc_rtu_port`, `scale_sics_port`, `sensor_tcp_port`) so any
external-language client can verify real TCP communication, protocol errors,
malformed frames, timeouts, abrupt disconnects, OS ECONNREFUSED, and recovery.
"""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

from virtrig import (
    DeviceConfig,
    EngineConfig,
    FaultRuleConfig,
    FramingConfig,
    SimulationHarness,
    TransportConfig,
)


async def _handle_control(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    harness: SimulationHarness,
) -> None:
    try:
        while True:
            raw = await reader.readline()
            if not raw:
                break
            req = json.loads(raw.decode("utf-8"))
            cmd = req["cmd"]
            dev = req.get("device")
            resp: dict[str, Any] = {"ok": True}
            if cmd == "clear_faults":
                await harness.clear_faults(device_id=dev)
            elif cmd == "inject_fault":
                rule = FaultRuleConfig(**req["rule"])
                await harness.inject_fault(rule)
            elif cmd == "refuse":
                assert isinstance(dev, str)
                await harness.set_refusing_connections(dev, True)
            elif cmd == "recover":
                assert isinstance(dev, str)
                await harness.set_refusing_connections(dev, False)
            elif cmd == "reset_state":
                assert isinstance(dev, str)
                harness.engine.devices.get(dev).state.reset()
            else:
                resp = {"ok": False, "error": f"unknown cmd: {cmd}"}
            writer.write((json.dumps(resp) + "\n").encode("utf-8"))
            await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()


async def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: run_interop.py <client_cmd...>", file=sys.stderr)
        return 2

    cfg = EngineConfig(
        seed=42,
        devices=[
            DeviceConfig(
                id="plc-tcp",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "holding_register_count": 32,
                    "input_register_count": 16,
                    "coil_count": 16,
                    "discrete_input_count": 16,
                    "holding_registers": {0: 1234, 1: 5678, 10: 999},
                    "input_registers": {0: 4321, 1: 8765},
                    "coils": {0: True, 2: True},
                    "discrete_inputs": {1: True, 3: True},
                    "read_only_holding_registers": [10],
                    "typed_holding_registers": [
                        {
                            "address": 20,
                            "data_type": "float32",
                            "word_order": "little",
                            "value": 25.5,
                        }
                    ],
                },
            ),
            DeviceConfig(
                id="plc-rtu",
                protocol="modbus_rtu",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [2],
                    "holding_register_count": 16,
                    "holding_registers": {0: 777, 1: 888},
                },
            ),
            DeviceConfig(
                id="scale-sics",
                protocol="mt_sics",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "initial_gross_weight": 150.25,
                    "unit": "g",
                    "precision": 2,
                },
            ),
            DeviceConfig(
                id="sensor-tcp",
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\r\n"),
                initial_state={"temp": 21.5},
                protocol_options={
                    "rules": [
                        {"match": "PING", "response": "PONG"},
                        {"match": "TEMP?", "response": "TEMP={temp}"},
                    ],
                    "default_response": "ERR UNKNOWN",
                },
            ),
        ],
    )

    async with SimulationHarness(cfg) as harness:
        ctrl_server = await asyncio.start_server(
            lambda r, w: _handle_control(r, w, harness),
            host="127.0.0.1",
            port=0,
        )
        ctrl_port = ctrl_server.sockets[0].getsockname()[1]
        endpoints = {
            "ctrl_port": ctrl_port,
            "plc_tcp_port": harness.get_address("plc-tcp")[1],
            "plc_rtu_port": harness.get_address("plc-rtu")[1],
            "scale_sics_port": harness.get_address("scale-sics")[1],
            "sensor_tcp_port": harness.get_address("sensor-tcp")[1],
        }
        proc = await asyncio.create_subprocess_exec(
            *sys.argv[1:],
            json.dumps(endpoints),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        ctrl_server.close()
        await ctrl_server.wait_closed()
        if stdout:
            sys.stdout.write(stdout.decode("utf-8", errors="replace"))
        if stderr:
            sys.stderr.write(stderr.decode("utf-8", errors="replace"))
        return int(proc.returncode or 0)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
