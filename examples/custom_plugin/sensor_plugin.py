"""Complete example of a community-contributed VirtRig protocol adapter plugin.

Demonstrates how to implement a custom ProtocolAdapter using only ``virtrig.plugins``
without modifying VirtRig's core engine.
"""

from __future__ import annotations

import asyncio
from typing import Any

from virtrig.config import (
    DeviceConfig,
    EngineConfig,
    FaultRuleConfig,
    FramingConfig,
    TransportConfig,
)
from virtrig.plugins import (
    ConnectionContext,
    DeviceStateStore,
    PluginManifest,
    ProtocolAdapter,
    ProtocolResponse,
)
from virtrig.registry import ComponentRegistry
from virtrig.testing import SimulationHarness

MANIFEST = PluginManifest(
    name="humidity-sensor-plugin",
    version="0.1.0",
    author="VirtRig Contributors",
    description="Example custom ASCII humidity sensor protocol adapter.",
    supported_subset=("HUM?", "CALIBRATE <offset>", "INFO?"),
    unsupported_features=("Firmware flashing", "Binary calibration tables"),
)


class HumiditySensorAdapter(ProtocolAdapter):
    """Custom protocol adapter for an ASCII relative-humidity sensor."""

    protocol_name = "humidity_sensor"

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        opts = options or {}
        self._model = str(opts.get("model", "HUM-200"))

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        cmd = frame.decode("utf-8", errors="replace").strip()

        if cmd == "INFO?":
            return ProtocolResponse(payload=f"MODEL={self._model}".encode())

        if cmd == "HUM?":
            base = float(state.get("humidity", 45.0))
            offset = float(state.get("offset", 0.0))
            return ProtocolResponse(payload=f"HUM={base + offset:.1f}%".encode())

        if cmd.startswith("CALIBRATE "):
            try:
                offset = float(cmd.split(" ", 1)[1])
            except ValueError:
                return ProtocolResponse(payload=b"ERR BAD_OFFSET")
            state.set("offset", offset, source="protocol")
            return ProtocolResponse(payload=f"OK OFFSET={offset:.1f}".encode())

        return ProtocolResponse(payload=b"ERR UNKNOWN_CMD")


def create_humidity_sensor_adapter(options: dict[str, Any]) -> ProtocolAdapter:
    return HumiditySensorAdapter(options)


async def _run_example() -> None:
    registry = ComponentRegistry.with_defaults()
    registry.register_protocol("humidity_sensor", create_humidity_sensor_adapter)

    config = EngineConfig(
        seed=7,
        devices=[
            DeviceConfig(
                id="lab-humidity-1",
                protocol="humidity_sensor",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                initial_state={"humidity": 48.2, "offset": 0.0},
                protocol_options={"model": "HUM-200X"},
            )
        ],
    )

    async with SimulationHarness(config, registry=registry) as harness:
        host, port = harness.get_address("lab-humidity-1")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            for cmd in ("INFO?", "HUM?", "CALIBRATE 1.5", "HUM?"):
                writer.write(f"{cmd}\n".encode())
                await writer.drain()
                reply = (await reader.readline()).decode().strip()
                print(f"{cmd} -> {reply}")

            # Verify VirtRig fault injection works automatically on custom plugins:
            await harness.inject_fault(
                FaultRuleConfig(
                    id="sensor-drift",
                    device_id="lab-humidity-1",
                    kind="state_change",
                    state_updates={"humidity": 99.0},
                    max_triggers=1,
                )
            )
            writer.write(b"HUM?\n")
            await writer.drain()
            print("HUM? (after state fault) ->", (await reader.readline()).decode().strip())
        finally:
            writer.close()
            await writer.wait_closed()


if __name__ == "__main__":
    asyncio.run(_run_example())
