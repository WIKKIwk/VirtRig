"""Contract tests proving reusable adapter suite works for built-in and third-party adapters."""

from __future__ import annotations

import asyncio
import struct

from examples.custom_plugin.sensor_plugin import create_humidity_sensor_adapter

from virtrig.config import DeviceConfig, FramingConfig, TransportConfig
from virtrig.devices import (
    build_generic_tcp_device_config,
    build_modbus_tcp_device_config,
    build_mt_sics_scale_config,
)
from virtrig.registry import ComponentRegistry
from virtrig.testing import AdapterContractCase, verify_adapter_contract


async def _line_exchange(host: str, port: int, request: bytes, delim: bytes) -> bytes:
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(request)
        await writer.drain()
        return await asyncio.wait_for(reader.readuntil(delim), timeout=2.0)
    finally:
        writer.close()
        await writer.wait_closed()


async def test_generic_tcp_adapter_passes_contract_suite() -> None:
    cfg = build_generic_tcp_device_config(
        "contract-tcp",
        framing=FramingConfig(mode="delimiter", delimiter="\n"),
        rules=[{"match": "PING", "response": "PONG"}],
    )
    await verify_adapter_contract(
        AdapterContractCase(
            device_config=cfg,
            exchange=lambda h, p: _line_exchange(h, p, b"PING\n", b"\n"),
            validate_response=lambda data: _assert_eq(data, b"PONG\n"),
        )
    )


async def test_modbus_tcp_adapter_passes_contract_suite() -> None:
    cfg = build_modbus_tcp_device_config("contract-modbus", holding_registers={0: 42})

    async def modbus_exchange(host: str, port: int) -> bytes:
        reader, writer = await asyncio.open_connection(host, port)
        try:
            # FC 0x03 Read Holding Register 0 count 1 (tid=1, proto=0, len=6, unit=1)
            req = struct.pack(">HHHBBHH", 1, 0, 6, 1, 0x03, 0, 1)
            writer.write(req)
            await writer.drain()
            hdr = await asyncio.wait_for(reader.readexactly(6), timeout=2.0)
            rem = int.from_bytes(hdr[4:6], "big")
            body = await asyncio.wait_for(reader.readexactly(rem), timeout=2.0)
            return hdr + body
        finally:
            writer.close()
            await writer.wait_closed()

    expected = struct.pack(">HHHBBBH", 1, 0, 5, 1, 0x03, 2, 42)
    await verify_adapter_contract(
        AdapterContractCase(
            device_config=cfg,
            exchange=modbus_exchange,
            validate_response=lambda data: _assert_eq(data, expected),
        )
    )


async def test_mt_sics_adapter_passes_contract_suite() -> None:
    cfg = build_mt_sics_scale_config("contract-sics", initial_gross_weight=10.5)
    await verify_adapter_contract(
        AdapterContractCase(
            device_config=cfg,
            exchange=lambda h, p: _line_exchange(h, p, b"S\r\n", b"\r\n"),
            validate_response=lambda data: _assert_eq(data, b"S S      10.50 g\r\n"),
        )
    )


async def test_third_party_humidity_plugin_passes_contract_suite() -> None:
    registry = ComponentRegistry.with_defaults()
    registry.register_protocol("humidity_sensor", create_humidity_sensor_adapter)
    cfg = DeviceConfig(
        id="contract-humidity",
        protocol="humidity_sensor",
        transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
        framing=FramingConfig(mode="delimiter", delimiter="\n"),
        initial_state={"humidity": 50.0, "offset": 0.0},
    )
    await verify_adapter_contract(
        AdapterContractCase(
            device_config=cfg,
            registry=registry,
            exchange=lambda h, p: _line_exchange(h, p, b"HUM?\n", b"\n"),
            validate_response=lambda data: _assert_eq(data, b"HUM=50.0%\n"),
        )
    )


def _assert_eq(actual: bytes, expected: bytes) -> None:
    assert actual == expected
