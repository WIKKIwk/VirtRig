"""Unit and real-network conformance tests for ModbusTcpAdapter using pymodbus clients."""

from __future__ import annotations

import asyncio
import socket
import struct
import time

import pytest
from pymodbus.client import AsyncModbusTcpClient, ModbusTcpClient
from pymodbus.constants import ExcCodes
from pymodbus.pdu import ExceptionResponse

from virtrig.config import EngineConfig, FaultRuleConfig
from virtrig.devices.modbus_tcp import build_modbus_tcp_device_config
from virtrig.testing import SimulationHarness


async def test_modbus_tcp_all_supported_function_codes_with_async_pymodbus_client() -> None:
    """Verifies FC 0x01..0x06, 0x0F, 0x10 over real loopback TCP using AsyncModbusTcpClient."""
    plc_cfg = build_modbus_tcp_device_config(
        "plc-1",
        unit_ids=[1, 2],
        coils={0: True, 1: False, 2: True, 3: False},
        discrete_inputs={0: False, 1: True, 2: True},
        input_registers={0: 100, 1: 250, 2: 65535},
        holding_registers={0: 10, 1: 20, 2: 30, 3: 40, 10: 999},
        read_only_coils=[3],
        read_only_holding_registers=[10],
    )

    async with SimulationHarness(EngineConfig(devices=[plc_cfg])) as harness:
        host, port = harness.get_address("plc-1")
        client = AsyncModbusTcpClient(host=host, port=port, timeout=2.0)
        assert await client.connect()
        try:
            # FC 0x01 Read Coils
            r_coils = await client.read_coils(0, count=4, device_id=1)
            assert not r_coils.isError()
            assert r_coils.bits[:4] == [True, False, True, False]

            # FC 0x02 Read Discrete Inputs
            r_di = await client.read_discrete_inputs(0, count=3, device_id=1)
            assert not r_di.isError()
            assert r_di.bits[:3] == [False, True, True]

            # FC 0x03 Read Holding Registers
            r_hr = await client.read_holding_registers(0, count=4, device_id=1)
            assert not r_hr.isError()
            assert r_hr.registers == [10, 20, 30, 40]

            # FC 0x04 Read Input Registers (unit_id=2 also accepted)
            r_ir = await client.read_input_registers(0, count=3, device_id=2)
            assert not r_ir.isError()
            assert r_ir.registers == [100, 250, 65535]

            # FC 0x05 Write Single Coil
            w_coil = await client.write_coil(1, True, device_id=1)
            assert not w_coil.isError()
            r_coils2 = await client.read_coils(0, count=3, device_id=1)
            assert r_coils2.bits[:3] == [True, True, True]

            # FC 0x06 Write Single Register
            w_reg = await client.write_register(1, 555, device_id=1)
            assert not w_reg.isError()
            r_hr2 = await client.read_holding_registers(1, count=1, device_id=1)
            assert r_hr2.registers == [555]

            # FC 0x0F Write Multiple Coils
            w_coils = await client.write_coils(0, [False, True, False], device_id=1)
            assert not w_coils.isError()
            r_coils3 = await client.read_coils(0, count=3, device_id=1)
            assert r_coils3.bits[:3] == [False, True, False]

            # FC 0x10 Write Multiple Registers
            w_regs = await client.write_registers(0, [111, 222, 333], device_id=1)
            assert not w_regs.isError()
            r_hr3 = await client.read_holding_registers(0, count=4, device_id=1)
            assert r_hr3.registers == [111, 222, 333, 40]

            # Verify read-only holding register and coil reject writes with ILLEGAL_ADDRESS (0x02)
            ro_reg = await client.write_register(10, 123, device_id=1)
            assert isinstance(ro_reg, ExceptionResponse)
            assert ro_reg.exception_code == int(ExcCodes.ILLEGAL_ADDRESS)
            assert (await client.read_holding_registers(10, count=1, device_id=1)).registers == [
                999
            ]

            ro_coil = await client.write_coil(3, True, device_id=1)
            assert isinstance(ro_coil, ExceptionResponse)
            assert ro_coil.exception_code == int(ExcCodes.ILLEGAL_ADDRESS)

            # Verify unmapped address returns ILLEGAL_ADDRESS (0x02)
            unmapped = await client.read_holding_registers(500, count=1, device_id=1)
            assert isinstance(unmapped, ExceptionResponse)
            assert unmapped.exception_code == int(ExcCodes.ILLEGAL_ADDRESS)

            # Verify unknown unit_id returns GATEWAY_NO_RESPONSE (0x0B)
            bad_unit = await client.read_holding_registers(0, count=1, device_id=99)
            assert isinstance(bad_unit, ExceptionResponse)
            assert bad_unit.exception_code == int(ExcCodes.GATEWAY_NO_RESPONSE)

            # Dynamic state update via VirtRig state store (dot notation) immediately visible!
            harness.set_state("plc-1", {"holding_register.2": 777, "input_register.0": 888})
            assert (await client.read_holding_registers(2, count=1, device_id=1)).registers == [777]
            assert (await client.read_input_registers(0, count=1, device_id=1)).registers == [888]
        finally:
            client.close()


async def test_modbus_tcp_sync_client_multiple_instances_and_illegal_function() -> None:
    """Tests synchronous ModbusTcpClient against two concurrent virtual PLCs + raw illegal FC."""
    cfg = EngineConfig(
        devices=[
            build_modbus_tcp_device_config("plc-a", unit_ids=[1], holding_registers={0: 1001}),
            build_modbus_tcp_device_config("plc-b", unit_ids=[5], holding_registers={0: 2002}),
        ]
    )

    async with SimulationHarness(cfg) as harness:
        h_a, p_a = harness.get_address("plc-a")
        h_b, p_b = harness.get_address("plc-b")

        def sync_probe() -> tuple[int, int, bytes]:
            c_a = ModbusTcpClient(host=h_a, port=p_a, timeout=2.0)
            c_b = ModbusTcpClient(host=h_b, port=p_b, timeout=2.0)
            try:
                assert c_a.connect()  # type: ignore[no-untyped-call]
                assert c_b.connect()  # type: ignore[no-untyped-call]
                val_a = c_a.read_holding_registers(0, count=1, device_id=1).registers[0]
                val_b = c_b.read_holding_registers(0, count=1, device_id=5).registers[0]
            finally:
                c_a.close()  # type: ignore[no-untyped-call]
                c_b.close()  # type: ignore[no-untyped-call]

            # Send unsupported function code 0x18 (Read FIFO Queue) directly over raw TCP socket
            with socket.create_connection((h_a, p_a), timeout=2.0) as raw_sock:
                # MBAP: tid=0x0007, proto=0x0000, len=4, unit=1 | PDU: fc=0x18, addr=0x0000
                req = struct.pack(">HHHBBH", 7, 0, 4, 1, 0x18, 0)
                raw_sock.sendall(req)
                resp = raw_sock.recv(9)
            return val_a, val_b, resp

        val_a, val_b, raw_exc = await asyncio.to_thread(sync_probe)
        assert val_a == 1001
        assert val_b == 2002
        # Exception response: tid=7, proto=0, len=3, unit=1, fc=0x98 (0x18|0x80), exc=0x01
        assert raw_exc == struct.pack(">HHHBBB", 7, 0, 3, 1, 0x98, 0x01)


async def test_modbus_tcp_unified_fault_injection_and_recovery() -> None:
    """Verifies transport & protocol faults (delay, protocol_error, refusal) on Modbus."""
    plc_cfg = build_modbus_tcp_device_config("plc-fault", holding_register_count=5)

    async with SimulationHarness(EngineConfig(seed=42, devices=[plc_cfg])) as harness:
        host, port = harness.get_address("plc-fault")
        client = AsyncModbusTcpClient(host=host, port=port, timeout=1.0, retries=0)
        assert await client.connect()
        try:
            # 1) Protocol-layer fault: inject Modbus Exception 0x06 (Server Device Busy)
            await harness.inject_fault(
                FaultRuleConfig(
                    id="modbus-busy",
                    device_id="plc-fault",
                    kind="protocol_error",
                    protocol_error_code=int(ExcCodes.DEVICE_BUSY),
                    max_triggers=1,
                )
            )
            busy_res = await client.read_holding_registers(0, count=2, device_id=1)
            assert isinstance(busy_res, ExceptionResponse)
            assert busy_res.exception_code == int(ExcCodes.DEVICE_BUSY)

            # Auto-recovered on next read (max_triggers=1)
            ok_res = await client.read_holding_registers(0, count=2, device_id=1)
            assert not ok_res.isError()
            assert ok_res.registers == [0, 0]

            # 2) Transport-layer fault: response delay
            await harness.inject_fault(
                FaultRuleConfig(
                    id="modbus-slow",
                    device_id="plc-fault",
                    kind="delay",
                    delay_ms=100,
                    max_triggers=1,
                )
            )
            t0 = time.perf_counter()
            delayed_res = await client.read_holding_registers(0, count=1, device_id=1)
            assert not delayed_res.isError()
            assert (time.perf_counter() - t0) >= 0.08

            # 3) True OS-level connection refusal & recovery on the same port
            await harness.inject_fault(
                FaultRuleConfig(
                    id="plc-refuse",
                    device_id="plc-fault",
                    kind="connection_refused",
                )
            )
            with pytest.raises(ConnectionRefusedError):
                await asyncio.open_connection(host, port)

            # Remove fault -> listener rebinds same port and pymodbus client reconnects cleanly
            await harness.remove_fault("plc-refuse")
            client.close()
            client = AsyncModbusTcpClient(host=host, port=port, timeout=1.0, retries=0)
            assert await client.connect()
            rec_res = await client.read_holding_registers(0, count=1, device_id=1)
            assert not rec_res.isError()
            assert rec_res.registers == [0]
        finally:
            client.close()


async def test_modbus_tcp_typed_registers_and_byte_word_orders() -> None:
    """Verifies FLOAT32/INT32/STRING and ABCD/CDAB/BADC/DCBA via pymodbus client codecs."""
    from virtrig.config import DeviceConfig, TransportConfig
    from virtrig.protocols.modbus_tcp import decode_modbus_registers

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="plc-typed",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "typed_input_registers": [
                        {
                            "address": 0,
                            "data_type": "float32",
                            "value": -4.25,
                            "order": "DCBA",
                        }
                    ],
                    "typed_holding_registers": [
                        {
                            "address": 0,
                            "data_type": "float32",
                            "value": 23.5,
                            "word_order": "big",
                            "byte_order": "big",
                        },
                        {
                            "address": 2,
                            "data_type": "float32",
                            "value": 23.5,
                            "word_order": "little",
                            "byte_order": "big",
                        },
                        {
                            "address": 4,
                            "data_type": "int32",
                            "value": -123456,
                            "word_order": "big",
                            "byte_order": "little",
                            "read_only": True,
                        },
                        {
                            "address": 10,
                            "data_type": "string",
                            "value": "OK01",
                        },
                    ],
                },
            )
        ]
    )

    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address("plc-typed")
        client = AsyncModbusTcpClient(host=host, port=port, timeout=2.0)
        assert await client.connect()
        try:
            # ABCD float32 decoded directly by independent pymodbus client helper
            r_abcd = await client.read_holding_registers(0, count=2, device_id=1)
            val_abcd = client.convert_from_registers(
                r_abcd.registers, client.DATATYPE.FLOAT32, word_order="big"
            )
            assert val_abcd == pytest.approx(23.5)

            # CDAB word-swapped float32 decoded directly by pymodbus client helper
            r_cdab = await client.read_holding_registers(2, count=2, device_id=1)
            assert r_cdab.registers == list(reversed(r_abcd.registers))
            val_cdab = client.convert_from_registers(
                r_cdab.registers, client.DATATYPE.FLOAT32, word_order="little"
            )
            assert val_cdab == pytest.approx(23.5)

            # BADC byte-swapped int32 + read-only protection across both registers
            r_badc = await client.read_holding_registers(4, count=2, device_id=1)
            assert (
                decode_modbus_registers(
                    r_badc.registers, "int32", word_order="big", byte_order="little"
                )
                == -123456
            )
            ro_write = await client.write_register(5, 0, device_id=1)
            assert isinstance(ro_write, ExceptionResponse)
            assert ro_write.exception_code == int(ExcCodes.ILLEGAL_ADDRESS)

            # DCBA byte+word-swapped float32 in typed_input_registers via order preset
            r_dcba = await client.read_input_registers(0, count=2, device_id=1)
            assert decode_modbus_registers(
                r_dcba.registers, "float32", word_order="little", byte_order="little"
            ) == pytest.approx(-4.25)

            # ASCII STRING
            r_str = await client.read_holding_registers(10, count=2, device_id=1)
            assert client.convert_from_registers(r_str.registers, client.DATATYPE.STRING) == "OK01"
        finally:
            client.close()


async def test_modbus_tcp_v11b3_quantity_boundaries_and_bit_packing() -> None:
    """Exercise every V1.1b3 quantity limit and LSB-first reads over real TCP."""
    expected_bits = [index % 3 != 1 for index in range(17)]
    plc_cfg = build_modbus_tcp_device_config(
        "plc-limits",
        unit_ids=[1],
        coils={index: value for index, value in enumerate(expected_bits)},
        discrete_inputs={index: value for index, value in enumerate(expected_bits)},
        coil_count=2001,
        discrete_input_count=2001,
        holding_register_count=126,
        input_register_count=126,
    )

    async with SimulationHarness(EngineConfig(devices=[plc_cfg])) as harness:
        host, port = harness.get_address("plc-limits")

        async def assert_raw_illegal_value(pdu: bytes) -> None:
            """Send requests that pymodbus's client-side encoder refuses to encode."""
            reader, writer = await asyncio.open_connection(host, port)
            try:
                request = struct.pack(">HHHB", 99, 0, len(pdu) + 1, 1) + pdu
                writer.write(request)
                await writer.drain()
                response = await asyncio.wait_for(reader.readexactly(9), timeout=2.0)
                assert response == struct.pack(
                    ">HHHBBB", 99, 0, 3, 1, pdu[0] | 0x80, int(ExcCodes.ILLEGAL_VALUE)
                )
            finally:
                writer.close()
                await writer.wait_closed()

        client = AsyncModbusTcpClient(host=host, port=port, timeout=2.0)
        assert await client.connect()
        try:
            for count in (8, 9, 16, 17):
                coils = await client.read_coils(0, count=count, device_id=1)
                discrete = await client.read_discrete_inputs(0, count=count, device_id=1)
                assert coils.bits[:count] == expected_bits[:count]
                assert discrete.bits[:count] == expected_bits[:count]

            for read_bits, function_code in (
                (client.read_coils, 0x01),
                (client.read_discrete_inputs, 0x02),
            ):
                response = await read_bits(0, count=2000, device_id=1)
                assert not response.isError()
                assert len(response.bits[:2000]) == 2000
                await assert_raw_illegal_value(struct.pack(">BHH", function_code, 0, 2001))

            response = await client.write_coils(0, [True] * 1968, device_id=1)
            assert not response.isError()
            await assert_raw_illegal_value(
                struct.pack(">BHHB", 0x0F, 0, 1969, 247) + bytes(247)
            )

            for read_registers, function_code in (
                (client.read_holding_registers, 0x03),
                (client.read_input_registers, 0x04),
            ):
                response = await read_registers(0, count=125, device_id=1)
                assert not response.isError()
                assert response.registers == [0] * 125
                await assert_raw_illegal_value(struct.pack(">BHH", function_code, 0, 126))

            response = await client.write_registers(0, list(range(123)), device_id=1)
            assert not response.isError()
            assert (
                await client.read_holding_registers(0, count=123, device_id=1)
            ).registers == list(range(123))
            # A 124-register write with a full payload exceeds the maximum TCP ADU size.
            # The quantity field alone must still produce Illegal Data Value.
            await assert_raw_illegal_value(struct.pack(">BHHB", 0x10, 0, 124, 0))
        finally:
            client.close()
