"""Tests for built-in pytest11 plugin fixtures, SyncSimulationHarness, and YAML device profiles."""

from __future__ import annotations

import asyncio
import socket
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pymodbus.client import AsyncModbusTcpClient

from virtrig.config import EngineConfig
from virtrig.testing import SimulationHarness, SyncSimulationHarness

PROFILES_DIR = Path(__file__).parent.parent / "examples" / "profiles"


def test_pytest_sync_fixture_with_generic_tcp_profile(
    virtrig_sync: Callable[..., SyncSimulationHarness],
) -> None:
    """Verifies synchronous pytest fixture starts device and cleans up automatically."""
    sim = virtrig_sync(PROFILES_DIR / "generic_tcp.yaml")
    host, port = sim.get_address("temp-sensor")
    with socket.create_connection((host, port), timeout=2.0) as sock:
        sock.sendall(b"PING\r\n")
        assert sock.recv(64) == b"PONG\r\n"
        sock.sendall(b"READ?\r\n")
        assert sock.recv(128) == b"TEMP=22.5 STATUS=OK READS=1\r\n"


async def test_pytest_async_harness_fixture_with_all_profiles(
    virtrig_harness: Callable[..., Any],
) -> None:
    """Verifies all standalone YAML profiles load, start, and answer real TCP requests."""
    for name in ("generic_tcp.yaml", "modbus_tcp.yaml", "mt_sics_scale.yaml"):
        cfg = EngineConfig.from_file(PROFILES_DIR / name)
        assert len(cfg.devices) == 1

    sim: SimulationHarness = await virtrig_harness(PROFILES_DIR / "mt_sics_scale.yaml")
    host, port = sim.get_address("bench-scale")
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(b"S\r\n")
        await writer.drain()
        reply = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=2.0)
        assert reply == b"S S     125.50 g\r\n"
    finally:
        writer.close()
        await writer.wait_closed()


async def test_pytest_ready_to_use_modbus_plc_fixture(
    virtrig_modbus_plc: tuple[SimulationHarness, str, int],
) -> None:
    _, host, port = virtrig_modbus_plc
    client = AsyncModbusTcpClient(host=host, port=port, timeout=2.0)
    assert await client.connect()
    try:
        wr = await client.write_register(0, 777, device_id=1)
        assert not wr.isError()
        rd = await client.read_holding_registers(0, count=1, device_id=1)
        assert not rd.isError()
        assert rd.registers == [777]
    finally:
        client.close()


async def test_pytest_ready_to_use_mt_sics_scale_fixture(
    virtrig_mt_sics_scale: tuple[SimulationHarness, str, int],
) -> None:
    harness, host, port = virtrig_mt_sics_scale
    harness.set_state("scale", {"gross_weight": 42.25})
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(b"S\r\n")
        await writer.drain()
        reply = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=2.0)
        assert reply == b"S S      42.25 g\r\n"
    finally:
        writer.close()
        await writer.wait_closed()


def test_pytest_async_fixtures_work_under_strict_mode_subprocess(tmp_path: Path) -> None:
    """PyPI 0.3.0rc1 acceptance regression: async fixtures must work under Mode.STRICT."""
    ini_file = tmp_path / "pytest.ini"
    ini_file.write_text(
        "[pytest]\nasyncio_mode = strict\nasyncio_default_fixture_loop_scope = function\n",
        encoding="utf-8",
    )
    test_file = tmp_path / "test_strict_consumer.py"
    test_file.write_text(
        """\
import pytest

@pytest.mark.asyncio
async def test_strict_modbus_and_scale(virtrig_modbus_plc, virtrig_mt_sics_scale):
    _, m_host, m_port = virtrig_modbus_plc
    _, s_host, s_port = virtrig_mt_sics_scale
    assert m_host == "127.0.0.1" and m_port > 0
    assert s_host == "127.0.0.1" and s_port > 0
""",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-v",
            "-c",
            str(ini_file),
            "--rootdir",
            str(tmp_path),
            str(test_file),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert proc.returncode == 0, f"STRICT mode failed:\n{proc.stdout}\n{proc.stderr}"
    assert "test_strict_modbus_and_scale PASSED" in proc.stdout


def test_sync_harness_thread_safe_state_events_and_disconnect(
    virtrig_sync: Callable[..., SyncSimulationHarness],
) -> None:
    """Verifies SyncSimulationHarness thread-safe inspection and disconnect_clients parity."""
    sim = virtrig_sync(PROFILES_DIR / "generic_tcp.yaml")
    host, port = sim.get_address("temp-sensor")
    with socket.create_connection((host, port), timeout=2.0) as sock:
        for expected_reads in range(1, 6):
            sock.sendall(b"READ?\r\n")
            line = sock.recv(128)
            assert f"READS={expected_reads}".encode() in line
            state = sim.get_state("temp-sensor")
            assert state["reads"] == expected_reads

        matched = sim.assert_event_occurred("frame.received", device_id="temp-sensor", min_count=5)
        assert len(matched) >= 5
        assert sim.disconnect_clients("temp-sensor") == 1
