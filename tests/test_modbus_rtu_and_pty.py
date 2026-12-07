"""Interoperability and lifecycle tests for Modbus RTU (FramerRTU) and POSIX PTY transport."""

from __future__ import annotations

import asyncio
import os
import select
import struct
import sys
import time
from pathlib import Path

import pytest
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.constants import ExcCodes
from pymodbus.framer import FramerRTU, FramerType
from pymodbus.pdu import DecodePDU, ExceptionResponse
from pymodbus.pdu.register_message import (
    ReadHoldingRegistersRequest,
    ReadHoldingRegistersResponse,
    WriteSingleRegisterRequest,
)

from virtrig import (
    DeviceConfig,
    EngineConfig,
    FaultRuleConfig,
    SimulationHarness,
    TransportConfig,
)
from virtrig.transport.pty import PosixPtyTransport


async def test_modbus_rtu_over_tcp_with_independent_pymodbus_client() -> None:
    """Verify Modbus RTU-over-TCP against independent pymodbus RTU client (all platforms)."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="rtu-plc",
                protocol="modbus_rtu",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "coils": {0: True, 1: False},
                    "discrete_inputs": {0: True},
                    "input_registers": {0: 321},
                    "holding_registers": {0: 100, 1: 200},
                    "typed_holding_registers": [
                        {
                            "address": 10,
                            "data_type": "float32",
                            "value": 12.25,
                            "order": "CDAB",
                            "read_only": True,
                        }
                    ],
                    "read_only_holding_registers": [1],
                },
            )
        ]
    )

    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address("rtu-plc")
        client = AsyncModbusTcpClient(host=host, port=port, framer=FramerType.RTU, timeout=2.0)
        assert await client.connect()
        try:
            # FC 0x01 / 0x02 / 0x03 / 0x04
            coils = await client.read_coils(0, count=2, device_id=1)
            assert not coils.isError()
            assert coils.bits[:2] == [True, False]

            din = await client.read_discrete_inputs(0, count=1, device_id=1)
            assert not din.isError()
            assert din.bits[0] is True

            ir = await client.read_input_registers(0, count=1, device_id=1)
            assert not ir.isError()
            assert ir.registers == [321]

            hr = await client.read_holding_registers(0, count=2, device_id=1)
            assert not hr.isError()
            assert hr.registers == [100, 200]

            # Typed CDAB float32 decoded by pymodbus client helper
            typed_hr = await client.read_holding_registers(10, count=2, device_id=1)
            assert not typed_hr.isError()
            assert client.convert_from_registers(
                typed_hr.registers, client.DATATYPE.FLOAT32, word_order="little"
            ) == pytest.approx(12.25)

            # FC 0x05 / 0x06 / 0x0F / 0x10
            assert not (await client.write_coil(1, True, device_id=1)).isError()
            assert not (await client.write_register(0, 777, device_id=1)).isError()
            assert not (await client.write_coils(0, [False, True], device_id=1)).isError()
            assert not (await client.write_registers(0, [555], device_id=1)).isError()
            assert (await client.read_holding_registers(0, count=1, device_id=1)).registers == [555]

            # Read-only register write rejected with Illegal Data Address (0x02)
            ro_resp = await client.write_register(1, 999, device_id=1)
            assert isinstance(ro_resp, ExceptionResponse)
            assert ro_resp.exception_code == int(ExcCodes.ILLEGAL_ADDRESS)

            # Unknown unit ID -> Gateway Target Failed to Respond (0x0B)
            unk_resp = await client.read_holding_registers(0, count=1, device_id=99)
            assert isinstance(unk_resp, ExceptionResponse)
            assert unk_resp.exception_code == int(ExcCodes.GATEWAY_NO_RESPONSE)

            # Protocol-layer fault injection returns valid RTU exception with CRC-16
            await harness.inject_fault(
                FaultRuleConfig(
                    id="rtu-busy",
                    device_id="rtu-plc",
                    kind="protocol_error",
                    protocol_error_code=int(ExcCodes.DEVICE_BUSY),
                    max_triggers=1,
                )
            )
            busy_resp = await client.read_holding_registers(0, count=1, device_id=1)
            assert isinstance(busy_resp, ExceptionResponse)
            assert busy_resp.exception_code == int(ExcCodes.DEVICE_BUSY)

            # Subsequent normal read recovers cleanly
            ok_resp = await client.read_holding_registers(0, count=1, device_id=1)
            assert not ok_resp.isError()
            assert ok_resp.registers == [555]
        finally:
            client.close()

        # Raw TCP CRC-16 error check: server must silently discard corrupted-CRC RTU frames
        reader, writer = await asyncio.open_connection(host, port)
        try:
            cli_framer = FramerRTU(DecodePDU(is_server=False))
            good_req = cli_framer.buildFrame(
                ReadHoldingRegistersRequest(address=0, count=1, dev_id=1)
            )
            bad_crc_req = good_req[:-1] + bytes([good_req[-1] ^ 0xFF])
            writer.write(bad_crc_req)
            await writer.drain()
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(reader.read(64), timeout=0.08)

            # Next valid RTU frame on the same socket still gets a valid CRC-16 response
            writer.write(good_req)
            await writer.drain()
            raw_reply = await asyncio.wait_for(reader.readexactly(7), timeout=1.0)
            crc_val = (raw_reply[-2] << 8) | raw_reply[-1]
            assert FramerRTU.check_CRC(raw_reply[:-2], crc_val)
            _, decoded = cli_framer.handleFrame(raw_reply, exp_devid=1, exp_tid=0)
            assert isinstance(decoded, ReadHoldingRegistersResponse)
            assert decoded.registers == [555]

            # Fragmented 1-byte-at-a-time RTU frame over TCP must reassemble cleanly
            for b in good_req:
                writer.write(bytes([b]))
                await writer.drain()
                await asyncio.sleep(0.002)
            frag_reply = await asyncio.wait_for(reader.readexactly(7), timeout=1.0)
            assert FramerRTU.check_CRC(frag_reply[:-2], (frag_reply[-2] << 8) | frag_reply[-1])

            # Coalesced back-to-back RTU frames in one TCP write must yield 2 separate replies
            writer.write(good_req + good_req)
            await writer.drain()
            rep_a = await asyncio.wait_for(reader.readexactly(7), timeout=1.0)
            rep_b = await asyncio.wait_for(reader.readexactly(7), timeout=1.0)
            assert rep_a == raw_reply and rep_b == raw_reply

            # Unsupported FC (0x41) with valid CRC must return valid-CRC Illegal Function (0x01)
            unk_body = bytes([1, 0x41, 0x00, 0x00])
            unk_crc = FramerRTU.compute_CRC(unk_body).to_bytes(2, "big")
            writer.write(unk_body + unk_crc)
            await writer.drain()
            exc_reply = await asyncio.wait_for(reader.readexactly(5), timeout=1.0)
            assert exc_reply[0] == 1
            assert exc_reply[1] == (0x41 | 0x80)
            assert exc_reply[2] == int(ExcCodes.ILLEGAL_FUNCTION)
            assert FramerRTU.check_CRC(exc_reply[:-2], (exc_reply[-2] << 8) | exc_reply[-1])
        finally:
            writer.close()
            await writer.wait_closed()


async def test_modbus_rtu_v11b3_quantity_boundaries_and_bit_packing() -> None:
    """Exercise every V1.1b3 quantity limit and LSB-first reads using RTU framing."""
    expected_bits = [index % 3 != 1 for index in range(17)]
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="rtu-limits",
                protocol="modbus_rtu",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "coils": dict(enumerate(expected_bits)),
                    "discrete_inputs": dict(enumerate(expected_bits)),
                    "coil_count": 2001,
                    "discrete_input_count": 2001,
                    "holding_register_count": 126,
                    "input_register_count": 126,
                },
            )
        ]
    )

    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address("rtu-limits")

        async def assert_raw_illegal_value(pdu: bytes) -> None:
            """Send requests that pymodbus's client-side encoder refuses to encode."""
            reader, writer = await asyncio.open_connection(host, port)
            try:
                body = bytes([1]) + pdu
                writer.write(body + FramerRTU.compute_CRC(body).to_bytes(2, "big"))
                await writer.drain()
                response = await asyncio.wait_for(reader.readexactly(5), timeout=2.0)
                assert response[:3] == bytes(
                    [1, pdu[0] | 0x80, int(ExcCodes.ILLEGAL_VALUE)]
                )
                assert FramerRTU.check_CRC(
                    response[:-2], (response[-2] << 8) | response[-1]
                )
            finally:
                writer.close()
                await writer.wait_closed()

        client = AsyncModbusTcpClient(
            host=host, port=port, framer=FramerType.RTU, timeout=2.0
        )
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
            # The quantity field alone must produce Illegal Data Value even when
            # a full 124-register payload would exceed the maximum RTU ADU size.
            await assert_raw_illegal_value(struct.pack(">BHHB", 0x10, 0, 124, 0))
        finally:
            client.close()


def _read_fd_until(fd: int, *, min_bytes: int, timeout: float = 2.0) -> bytes:
    """Read from a POSIX file descriptor with select timeout (used in PTY tests)."""
    buf = bytearray()
    deadline = time.monotonic() + timeout
    while len(buf) < min_bytes:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        ready, _, _ = select.select([fd], [], [], min(0.05, remaining))
        if ready:
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            buf.extend(chunk)
    return bytes(buf)


def _open_fd_count() -> int | None:
    for fd_dir in ("/dev/fd", "/proc/self/fd"):
        if os.path.isdir(fd_dir):
            return len(os.listdir(fd_dir))
    return None


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTY transport is Linux/macOS only")
async def test_posix_pty_transport_mt_sics_and_modbus_rtu_and_cleanup(tmp_path: Path) -> None:
    """Verify real kernel PTYs for both MT-SICS ASCII and Modbus RTU binary, plus zero FD leaks."""
    scale_link = tmp_path / "virtual_scale0"
    plc_link = tmp_path / "virtual_plc0"

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="scale-pty",
                protocol="mt_sics",
                transport=TransportConfig(type="pty", options={"symlink": str(scale_link)}),
                protocol_options={"initial_gross_weight": 42.5, "unit": "g", "precision": 2},
            ),
            DeviceConfig(
                id="plc-pty",
                protocol="modbus_rtu",
                transport=TransportConfig(type="pty", options={"symlink": str(plc_link)}),
                protocol_options={"unit_ids": [1], "holding_registers": {0: 1234}},
            ),
        ]
    )

    fds_before = _open_fd_count()

    async with SimulationHarness(cfg) as harness:
        assert scale_link.is_symlink()
        assert plc_link.is_symlink()
        assert str(harness.engine.get_address("scale-pty")) == str(scale_link)
        assert str(harness.engine.get_address("plc-pty")) == str(plc_link)

        # 1. Exercise MT-SICS over real POSIX PTY
        scale_fd = os.open(str(scale_link), os.O_RDWR | os.O_NOCTTY)
        try:
            os.write(scale_fd, b"S\r\n")
            reply = await asyncio.to_thread(_read_fd_until, scale_fd, min_bytes=10)
            assert b"S S" in reply
            assert b"42.50 g\r\n" in reply
        finally:
            os.close(scale_fd)

        # 2. Exercise Modbus RTU binary frames + CRC-16 over real POSIX PTY
        plc_fd = os.open(str(plc_link), os.O_RDWR | os.O_NOCTTY)
        try:
            cli_framer = FramerRTU(DecodePDU(is_server=False))
            read_wire = cli_framer.buildFrame(
                ReadHoldingRegistersRequest(address=0, count=1, dev_id=1)
            )
            os.write(plc_fd, read_wire)
            raw_read = await asyncio.to_thread(_read_fd_until, plc_fd, min_bytes=7)
            assert len(raw_read) == 7
            _, resp = cli_framer.handleFrame(raw_read, exp_devid=1, exp_tid=0)
            assert isinstance(resp, ReadHoldingRegistersResponse)
            assert resp.registers == [1234]

            # Write register 0 -> 5678 and verify state update
            write_wire = cli_framer.buildFrame(
                WriteSingleRegisterRequest(address=0, registers=[5678], dev_id=1)
            )
            os.write(plc_fd, write_wire)
            raw_write = await asyncio.to_thread(_read_fd_until, plc_fd, min_bytes=8)
            assert len(raw_write) == 8
            assert harness.get_state("plc-pty")["holding_registers"][0] == 5678
        finally:
            os.close(plc_fd)

        # 3. Verify sequential second client opening the same PTY persists cleanly
        plc_fd2 = os.open(str(plc_link), os.O_RDWR | os.O_NOCTTY)
        try:
            cli_framer2 = FramerRTU(DecodePDU(is_server=False))
            read_wire2 = cli_framer2.buildFrame(
                ReadHoldingRegistersRequest(address=0, count=1, dev_id=1)
            )
            os.write(plc_fd2, read_wire2)
            raw_read2 = await asyncio.to_thread(_read_fd_until, plc_fd2, min_bytes=7)
            assert len(raw_read2) == 7
            _, resp2 = cli_framer2.handleFrame(raw_read2, exp_devid=1, exp_tid=0)
            assert isinstance(resp2, ReadHoldingRegistersResponse)
            assert resp2.registers == [5678]
        finally:
            os.close(plc_fd2)

    # After context exit, symlinks must be cleanly removed and FDs not leaked
    assert not scale_link.exists()
    assert not scale_link.is_symlink()
    assert not plc_link.exists()
    assert not plc_link.is_symlink()
    fds_after = _open_fd_count()
    if fds_before is not None and fds_after is not None:
        assert fds_after <= fds_before


def test_posix_pty_transport_raises_clear_error_on_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PosixPtyTransport must fail loudly and honestly on Windows."""
    from virtrig.transport.framing import RawFramer

    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(RuntimeError, match="Windows"):
        PosixPtyTransport(device_id="win-test", framer=RawFramer())


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTY transport is Linux/macOS only")
async def test_posix_pty_stop_while_pending_input_does_not_raise_feed_data_after_eof(
    tmp_path: Path,
) -> None:
    """Regression: stopping a PTY with unread bytes must not call feed_data after feed_eof."""
    link = tmp_path / "race_pty"
    loop = asyncio.get_running_loop()
    loop_errors: list[dict[str, object]] = []
    prev_handler = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, ctx: loop_errors.append(ctx))
    try:
        cfg = EngineConfig(
            devices=[
                DeviceConfig(
                    id="race-scale",
                    protocol="mt_sics",
                    transport=TransportConfig(type="pty", options={"symlink": str(link)}),
                )
            ]
        )
        async with SimulationHarness(cfg):
            fd = os.open(str(link), os.O_RDWR | os.O_NOCTTY)
            try:
                # Write bytes right before exiting context without yielding to the loop
                os.write(fd, b"S\r\n")
            finally:
                os.close(fd)
        await asyncio.sleep(0.02)
        assert not loop_errors, f"Unexpected event loop exceptions: {loop_errors}"
    finally:
        loop.set_exception_handler(prev_handler)
