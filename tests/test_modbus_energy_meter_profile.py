"""Real loopback interoperability test for the synthetic energy meter profile."""

from __future__ import annotations

import struct
from collections.abc import Sequence
from pathlib import Path

import pytest
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.pdu import ExceptionResponse

from virtrig.config import EngineConfig
from virtrig.testing import SimulationHarness

PROFILE = Path(__file__).parent.parent / "examples" / "profiles" / "modbus_energy_meter.yaml"


def _float32(registers: Sequence[int], *, word_swapped: bool = False) -> float:
    assert len(registers) == 2
    words = registers[::-1] if word_swapped else registers
    return float(struct.unpack(">f", struct.pack(">HH", *words))[0])


async def test_energy_meter_measurements_and_calibration_protection() -> None:
    cfg = EngineConfig.from_file(PROFILE)
    async with SimulationHarness(cfg, ephemeral_ports=True) as harness:
        host, port = harness.get_address("energy-meter")
        assert host == "127.0.0.1"
        client = AsyncModbusTcpClient(host=host, port=port, timeout=2.0, retries=0)
        try:
            assert await client.connect()
            voltage = await client.read_input_registers(0, count=2, device_id=1)
            current = await client.read_input_registers(2, count=2, device_id=1)
            frequency = await client.read_input_registers(4, count=2, device_id=1)
            power = await client.read_holding_registers(10, count=2, device_id=1)
            for response in (voltage, current, frequency, power):
                assert not response.isError()
            assert list(voltage.registers) == [0x4366, 0x0000]
            assert list(current.registers) == [0x0000, 0x40A0]
            assert list(frequency.registers) == [0x4248, 0x0000]
            assert list(power.registers) == [0x0000, 0x4466]
            assert _float32(voltage.registers) == pytest.approx(230.0)
            assert _float32(current.registers, word_swapped=True) == pytest.approx(5.0)
            assert _float32(frequency.registers) == pytest.approx(50.0)
            assert _float32(power.registers, word_swapped=True) == pytest.approx(920.0)

            before = await client.read_holding_registers(100, count=2, device_id=1)
            assert not before.isError()
            assert _float32(before.registers) == pytest.approx(1.0)
            for address in (100, 101):
                denied = await client.write_register(address, 0xFFFF, device_id=1)
                assert isinstance(denied, ExceptionResponse)
                assert denied.exception_code == 0x02
            denied_multiple = await client.write_registers(100, [0x4000, 0], device_id=1)
            assert isinstance(denied_multiple, ExceptionResponse)
            assert denied_multiple.exception_code == 0x02
            after = await client.read_holding_registers(100, count=2, device_id=1)
            assert not after.isError()
            assert after.registers == before.registers
        finally:
            client.close()
