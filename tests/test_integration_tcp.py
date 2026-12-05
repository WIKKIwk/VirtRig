"""Real local network integration tests using independent TCP clients (no mocked sockets)."""

from __future__ import annotations

import asyncio
import socket

from examples.custom_plugin.sensor_plugin import create_humidity_sensor_adapter

from virtrig.config import DeviceConfig, EngineConfig, FramingConfig, TransportConfig
from virtrig.devices import build_generic_tcp_device_config
from virtrig.registry import ComponentRegistry
from virtrig.testing import SimulationHarness


async def test_generic_tcp_stateful_text_and_multiple_clients() -> None:
    """Verifies real TCP communication with greeting, stateful rules, and concurrent clients."""
    device_cfg = build_generic_tcp_device_config(
        "ctrl-1",
        framing=FramingConfig(mode="delimiter", delimiter="\r\n"),
        initial_state={"temp": 21.5, "reads": 0},
        greeting="HELLO CTRL-1",
        rules=[
            {
                "match": "READ?",
                "response": "TEMP={temp} READS={reads}",
                "increment_state": {"reads": 1},
            },
            {
                "match": r"^SET TEMP (?P<temp>\d+\.\d+)$",
                "match_type": "regex",
                "response": "OK TEMP={temp}",
            },
            {"match": "QUIT", "response": "BYE", "close_connection": True},
        ],
        default_response="ERR",
    )

    async with SimulationHarness(EngineConfig(devices=[device_cfg])) as harness:
        host, port = harness.get_address("ctrl-1")

        # Client A and Client B connect simultaneously over real loopback TCP sockets.
        r1, w1 = await asyncio.open_connection(host, port)
        r2, w2 = await asyncio.open_connection(host, port)
        try:
            assert await r1.readline() == b"HELLO CTRL-1\r\n"
            assert await r2.readline() == b"HELLO CTRL-1\r\n"

            w1.write(b"READ?\r\n")
            await w1.drain()
            assert await r1.readline() == b"TEMP=21.5 READS=1\r\n"

            # Client B updates shared device state; Client A observes the new value.
            w2.write(b"SET TEMP 30.2\r\n")
            await w2.drain()
            assert await r2.readline() == b"OK TEMP=30.2\r\n"

            w1.write(b"READ?\r\n")
            await w1.drain()
            assert await r1.readline() == b"TEMP=30.2 READS=2\r\n"

            # Unknown command triggers default response.
            w1.write(b"NOOP\r\n")
            await w1.drain()
            assert await r1.readline() == b"ERR\r\n"

            # QUIT triggers clean server-side close.
            w1.write(b"QUIT\r\n")
            await w1.drain()
            assert await r1.readline() == b"BYE\r\n"
            assert await r1.readline() == b""
        finally:
            w1.close()
            w2.close()
            await w1.wait_closed()
            await w2.wait_closed()

        harness.assert_event_occurred("frame.received", device_id="ctrl-1", min_count=5)
        assert harness.get_state("ctrl-1")["reads"] == 2


async def test_generic_tcp_binary_length_prefix_with_independent_stdlib_socket() -> None:
    """Tests binary length-prefixed protocol against Python's independent blocking socket client."""
    device_cfg = build_generic_tcp_device_config(
        "bin-plc",
        framing=FramingConfig(mode="length_prefix", length_field_bytes=2, byteorder="big"),
        rules=[
            {"match_hex": "01030001", "match_type": "exact", "response_hex": "010302002a"},
        ],
        default_response_hex="8301",
    )

    async with SimulationHarness(EngineConfig(devices=[device_cfg])) as harness:
        host, port = harness.get_address("bin-plc")

        def blocking_socket_exchange() -> tuple[bytes, bytes]:
            with socket.create_connection((host, port), timeout=2.0) as sock:
                # Send valid binary request: 2-byte big-endian length (4) + 01 03 00 01
                sock.sendall(b"\x00\x04\x01\x03\x00\x01")
                hdr1 = sock.recv(2)
                len1 = int.from_bytes(hdr1, "big")
                body1 = sock.recv(len1)

                # Send unknown binary request: length (2) + ff ff
                sock.sendall(b"\x00\x02\xff\xff")
                hdr2 = sock.recv(2)
                len2 = int.from_bytes(hdr2, "big")
                body2 = sock.recv(len2)
                return body1, body2

        body1, body2 = await asyncio.to_thread(blocking_socket_exchange)
        assert body1 == bytes.fromhex("010302002a")
        assert body2 == bytes.fromhex("8301")


async def test_multiple_heterogeneous_devices_concurrently() -> None:
    """Runs two devices with different protocols and framings concurrently in one engine."""
    registry = ComponentRegistry.with_defaults()
    registry.register_protocol("humidity_sensor", create_humidity_sensor_adapter)

    cfg = EngineConfig(
        devices=[
            build_generic_tcp_device_config(
                "fixed-bin",
                framing=FramingConfig(mode="fixed_length", fixed_length=4),
                rules=[{"match_hex": "deadbeef", "response_hex": "cafebabe"}],
            ),
            DeviceConfig(
                id="humidity-1",
                protocol="humidity_sensor",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                initial_state={"humidity": 55.0, "offset": 0.0},
                protocol_options={"model": "HUM-TEST"},
            ),
        ]
    )

    async with SimulationHarness(cfg, registry=registry) as harness:
        h1, p1 = harness.get_address("fixed-bin")
        h2, p2 = harness.get_address("humidity-1")
        assert p1 != p2

        r1, w1 = await asyncio.open_connection(h1, p1)
        r2, w2 = await asyncio.open_connection(h2, p2)
        try:
            w1.write(bytes.fromhex("deadbeef"))
            await w1.drain()
            assert await r1.readexactly(4) == bytes.fromhex("cafebabe")

            w2.write(b"INFO?\nHUM?\nCALIBRATE 2.5\nHUM?\n")
            await w2.drain()
            assert await r2.readline() == b"MODEL=HUM-TEST\n"
            assert await r2.readline() == b"HUM=55.0%\n"
            assert await r2.readline() == b"OK OFFSET=2.5\n"
            assert await r2.readline() == b"HUM=57.5%\n"
        finally:
            w1.close()
            w2.close()
            await w1.wait_closed()
            await w2.wait_closed()
