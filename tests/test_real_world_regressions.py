"""Executable real-world regression scenario suite using independent clients and test vectors.

Each test loads a declarative YAML scenario from ``examples/regression_scenarios/``
and verifies the documented communication failure and recovery behavior over real
OS TCP sockets or POSIX PTYs.
"""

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
from pymodbus.exceptions import ModbusException
from pymodbus.framer import FramerRTU, FramerType
from pymodbus.pdu import DecodePDU
from pymodbus.pdu.register_message import ReadHoldingRegistersRequest, ReadHoldingRegistersResponse

from virtrig import EngineConfig, SimulationHarness, decode_modbus_registers

SCENARIOS_DIR = Path(__file__).parent.parent / "examples" / "regression_scenarios"


def _read_fd_until(fd: int, *, min_bytes: int, timeout: float = 0.25) -> bytes:
    buf = bytearray()
    deadline = time.monotonic() + timeout
    while len(buf) < min_bytes:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        ready, _, _ = select.select([fd], [], [], min(0.03, remaining))
        if ready:
            chunk = os.read(fd, 256)
            if not chunk:
                break
            buf.extend(chunk)
    return bytes(buf)


def test_all_regression_scenario_yaml_files_validate() -> None:
    """Every YAML file under examples/regression_scenarios/ must validate cleanly."""
    files = sorted(SCENARIOS_DIR.glob("*.yaml"))
    assert len(files) == 8
    for path in files:
        cfg = EngineConfig.from_file(path)
        assert cfg.devices, f"{path.name} has no devices"


async def test_scenario_1_modbus_outage_and_same_port_reconnect() -> None:
    """Source: node-red-contrib-modbus#6, pyserial#887 — outage (ConnectionRefused) + recovery."""
    async with SimulationHarness(SCENARIOS_DIR / "modbus_outage_reconnect.yaml") as h:
        host, port = h.get_address("tcp-plc")

        # Initial healthy read
        cli = AsyncModbusTcpClient(host=host, port=port, timeout=1.0)
        assert await cli.connect()
        try:
            rd = await cli.read_holding_registers(0, count=2, device_id=1)
            assert not rd.isError() and rd.registers == [1000, 2000]
        finally:
            cli.close()

        # Verify true OS-level ConnectionRefusedError (non-blocking async connect with
        # Windows-safe timeout, as Winsock retries loopback SYN for ~2s before ECONNREFUSED)
        await h.set_refusing_connections("tcp-plc", True)
        with pytest.raises(ConnectionRefusedError):
            await asyncio.wait_for(asyncio.open_connection(host, port), timeout=5.0)
        await h.set_refusing_connections("tcp-plc", False)

        # Execute the declarative outage & same-port recovery scenario end-to-end
        report = await h.run_scenario("temporary_outage_and_recovery")
        assert report.steps_executed == 3
        assert len(h.events(kind="device.connection_refused", device_id="tcp-plc")) >= 2
        assert len(h.events(kind="device.connection_refused_cleared", device_id="tcp-plc")) >= 2

        # Reconnect on exact same (host, port) succeeds
        cli2 = AsyncModbusTcpClient(host=host, port=port, timeout=1.0)
        assert await cli2.connect()
        try:
            rd2 = await cli2.read_holding_registers(0, count=2, device_id=1)
            assert not rd2.isError() and rd2.registers == [1000, 2000]
        finally:
            cli2.close()


async def test_scenario_2_partial_chunked_and_truncated_modbus_responses() -> None:
    """Source: pymodbus#2193, aldas/modbus-tcp-client#61 — chunked delivery & truncated PDU."""
    async with SimulationHarness(SCENARIOS_DIR / "modbus_partial_and_truncated.yaml") as h:
        host, port = h.get_address("inverter-plc")

        # Request 1: chunked 2-byte partial_response -> compliant TCP client reassembles cleanly
        cli = AsyncModbusTcpClient(host=host, port=port, timeout=2.0, retries=0)
        assert await cli.connect()
        try:
            rd1 = await cli.read_holding_registers(0, count=2, device_id=1)
            assert not rd1.isError()
            assert rd1.registers == [2305, 5000]
        finally:
            cli.close()

        # Request 2: truncated PDU (MBAP declares 7 bytes = 13 total, server sends only 10 bytes)
        r, w = await asyncio.open_connection(host, port)
        try:
            # Standard FC 0x03 request for 2 registers starting at 0 (TID=0x0002)
            req = bytes.fromhex("000200000006010300000002")
            w.write(req)
            await w.drain()
            raw = await asyncio.wait_for(r.read(64), timeout=1.0)
            declared_remaining = int.from_bytes(raw[4:6], "big")
            assert len(raw) == 10
            assert len(raw) < 6 + declared_remaining  # Truncated PDU reproduced!
        finally:
            w.close()
            await w.wait_closed()


async def test_scenario_3_invalid_length_and_mismatched_transaction_id() -> None:
    """Source: pymodbus#2371, node-red-contrib-modbus#541, home-assistant/core#138077."""
    async with SimulationHarness(
        SCENARIOS_DIR / "modbus_invalid_and_mismatched_response.yaml"
    ) as h:
        host, port = h.get_address("quirky-meter")

        # Request 1 (raw): client sends TID=0x0001, server returns mismatched TID=0x9999
        r, w = await asyncio.open_connection(host, port)
        try:
            w.write(bytes.fromhex("000100000006010300000001"))
            await w.drain()
            raw1 = await asyncio.wait_for(r.readexactly(11), timeout=1.0)
            assert int.from_bytes(raw1[0:2], "big") == 0x9999

            # Request 2: client asks for 1 register (expecting 2 data bytes), server returns 4
            w.write(bytes.fromhex("000200000006010302da0001"))
            await w.drain()
            raw2 = await asyncio.wait_for(r.readexactly(13), timeout=1.0)
            assert raw2[8] == 4  # Mismatched byte count (expected 2, got 4)

            # Request 3: subsequent normal request recovers cleanly
            w.write(bytes.fromhex("000300000006010302da0001"))
            await w.drain()
            raw3 = await asyncio.wait_for(r.readexactly(11), timeout=1.0)
            assert int.from_bytes(raw3[0:2], "big") == 0x0003
            assert int.from_bytes(raw3[9:11], "big") == 888
        finally:
            w.close()
            await w.wait_closed()


async def test_scenario_4_modbus_rtu_corrupted_crc_both_directions() -> None:
    """Source: MODBUS Serial Line V1.02 §2.5.1.2, pymodbus#629, libmodbus#192."""
    async with SimulationHarness(SCENARIOS_DIR / "modbus_rtu_corrupted_crc.yaml") as h:
        host, port = h.get_address("rtu-gateway")
        cli_framer = FramerRTU(DecodePDU(is_server=False))
        good_req = cli_framer.buildFrame(ReadHoldingRegistersRequest(address=0, count=1, dev_id=1))

        r, w = await asyncio.open_connection(host, port)
        try:
            # 1. Server->Client corrupted CRC on request 1 (client detects bad CRC via FramerRTU)
            w.write(good_req)
            await w.drain()
            bad_reply = await asyncio.wait_for(r.readexactly(7), timeout=1.0)
            bad_crc = (bad_reply[-2] << 8) | bad_reply[-1]
            assert not FramerRTU.check_CRC(bad_reply[:-2], bad_crc)

            # 2. Client->Server corrupted CRC must be silently discarded (no response)
            w.write(good_req[:-1] + bytes([good_req[-1] ^ 0x55]))
            await w.drain()
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(r.read(32), timeout=0.06)

            # 3. Subsequent valid RTU request succeeds cleanly with valid CRC-16
            w.write(good_req)
            await w.drain()
            ok_reply = await asyncio.wait_for(r.readexactly(7), timeout=1.0)
            assert FramerRTU.check_CRC(ok_reply[:-2], (ok_reply[-2] << 8) | ok_reply[-1])
            _, decoded = cli_framer.handleFrame(ok_reply, exp_devid=1, exp_tid=0)
            assert isinstance(decoded, ReadHoldingRegistersResponse)
            assert decoded.registers == [1500]
        finally:
            w.close()
            await w.wait_closed()


async def test_scenario_5_abrupt_disconnect_and_device_restart_state_reset() -> None:
    """Source: toxiproxy#465, toxiproxy#479 — abrupt mid-session disconnect + controller reboot."""
    async with SimulationHarness(SCENARIOS_DIR / "unexpected_disconnect_and_restart.yaml") as h:
        host, port = h.get_address("rebooting-plc")

        # Request 1: mutate holding register 0 -> 999
        cli = AsyncModbusTcpClient(host=host, port=port, timeout=1.0, retries=0)
        assert await cli.connect()
        try:
            assert not (await cli.write_register(0, 999, device_id=1)).isError()
            # Request 2 triggers abrupt disconnect before response -> client sees I/O failure
            with pytest.raises((ModbusException, OSError, TimeoutError, RuntimeError)):
                res = await cli.read_holding_registers(0, count=1, device_id=1)
                if res.isError():
                    raise RuntimeError("Modbus I/O error")
        finally:
            cli.close()

        # Simulate device reboot (state reset restores configured holding register 0 -> 100)
        h.engine.devices.get("rebooting-plc").state.reset()

        cli2 = AsyncModbusTcpClient(host=host, port=port, timeout=1.0)
        assert await cli2.connect()
        try:
            rd = await cli2.read_holding_registers(0, count=1, device_id=1)
            assert not rd.isError()
            assert rd.registers == [100]
        finally:
            cli2.close()


async def test_scenario_6_modbus_endianness_vectors_and_discrete_bit_order() -> None:
    """Source: aldas/modbus-tcp-client#71, pymodbus#2706 — standard byte/word & bit test vectors."""
    async with SimulationHarness(SCENARIOS_DIR / "modbus_endianness_and_bit_order.yaml") as h:
        host, port = h.get_address("endian-plc")
        cli = AsyncModbusTcpClient(host=host, port=port, timeout=2.0)
        assert await cli.connect()
        try:
            # Verify ABCD vs IEEE-754 big-endian struct bytes
            r_abcd = await cli.read_holding_registers(0, count=2, device_id=1)
            assert b"".join(r.to_bytes(2, "big") for r in r_abcd.registers) == struct.pack(
                ">f", 123.75
            )
            assert cli.convert_from_registers(
                r_abcd.registers, cli.DATATYPE.FLOAT32, word_order="big"
            ) == pytest.approx(123.75)

            # Verify CDAB word-swapped float32
            r_cdab = await cli.read_holding_registers(2, count=2, device_id=1)
            assert r_cdab.registers == list(reversed(r_abcd.registers))
            assert cli.convert_from_registers(
                r_cdab.registers, cli.DATATYPE.FLOAT32, word_order="little"
            ) == pytest.approx(123.75)

            # Verify BADC int32 & DCBA float32
            r_badc = await cli.read_holding_registers(4, count=2, device_id=1)
            assert (
                decode_modbus_registers(
                    r_badc.registers, "int32", word_order="big", byte_order="little"
                )
                == -654321
            )
            r_dcba = await cli.read_holding_registers(6, count=2, device_id=1)
            assert b"".join(r.to_bytes(2, "big") for r in r_dcba.registers) == struct.pack(
                "<f", -12.5
            )

            # Verify discrete inputs bit 0 and bit 8 across 2-byte boundary
            din = await cli.read_discrete_inputs(0, count=9, device_id=1)
            assert not din.isError()
            assert din.bits[:9] == [True, False, False, False, False, False, False, False, True]
        finally:
            cli.close()


async def test_scenario_7_multi_device_rtuovertcp_fault_isolation() -> None:
    """Source: home-assistant/core#99784, pymodbus#1784 — concurrent RTU-over-TCP isolation."""
    async with SimulationHarness(SCENARIOS_DIR / "multi_device_rtuovertcp_outage.yaml") as h:
        host_a, port_a = h.get_address("rtu-gw-a")
        host_b, port_b = h.get_address("rtu-gw-b")

        cli_a = AsyncModbusTcpClient(
            host=host_a, port=port_a, framer=FramerType.RTU, timeout=0.15, retries=0
        )
        cli_b = AsyncModbusTcpClient(
            host=host_b, port=port_b, framer=FramerType.RTU, timeout=1.0, retries=0
        )
        assert await cli_a.connect() and await cli_b.connect()
        try:
            # Gateway A drops first response (timeout), while Gateway B succeeds concurrently
            res_a, res_b = await asyncio.gather(
                cli_a.read_holding_registers(0, count=1, device_id=1),
                cli_b.read_holding_registers(0, count=1, device_id=2),
                return_exceptions=True,
            )
            assert isinstance(res_a, BaseException) or res_a.isError()
            assert not isinstance(res_b, BaseException) and not res_b.isError()
            assert res_b.registers == [222]

            # Gateway A recovers on the second request
            ok_a = await cli_a.read_holding_registers(0, count=1, device_id=1)
            assert not ok_a.isError() and ok_a.registers == [111]
        finally:
            cli_a.close()
            cli_b.close()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTY scenario is Linux/macOS only")
async def test_scenario_8_posix_pty_serial_stall_and_recovery() -> None:
    """Source: node-red-nodes#537, home-assistant/core#170257 — serial silent stall + recovery."""
    async with SimulationHarness(SCENARIOS_DIR / "posix_pty_serial_stall.yaml") as h:
        pty_path = str(h.engine.get_address("serial-scale"))
        fd = os.open(pty_path, os.O_RDWR | os.O_NOCTTY)
        try:
            # Request 1: normal weight reading
            os.write(fd, b"S\r\n")
            rep1 = await asyncio.to_thread(_read_fd_until, fd, min_bytes=12, timeout=1.0)
            assert b"88.40 g\r\n" in rep1

            # Request 2: silent stall (dropped response -> client observes read timeout)
            os.write(fd, b"S\r\n")
            rep2 = await asyncio.to_thread(_read_fd_until, fd, min_bytes=1, timeout=0.12)
            assert rep2 == b""

            # Request 3: recovers cleanly on the same PTY session
            os.write(fd, b"S\r\n")
            rep3 = await asyncio.to_thread(_read_fd_until, fd, min_bytes=12, timeout=1.0)
            assert b"88.40 g\r\n" in rep3
        finally:
            os.close(fd)
