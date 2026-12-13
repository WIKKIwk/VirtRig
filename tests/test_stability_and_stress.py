"""Phase 1 stability, stress, soak, backpressure, fuzz, and confirmed-defect regression tests."""

from __future__ import annotations

import asyncio
import gc
import json
import os
import random
import sys
import time
import tracemalloc
from pathlib import Path
from unittest.mock import patch

import pytest
from pymodbus.client import AsyncModbusTcpClient
from scripts import soak_benchmark as bench

from virtrig import (
    DeviceConfig,
    EngineConfig,
    FramingConfig,
    RequestTriggerConfig,
    ScenarioConfig,
    ScenarioStepConfig,
    SimulationHarness,
    TransportConfig,
)
from virtrig.transport.framing import (
    DelimiterFramer,
    FixedLengthFramer,
    FrameTooLargeError,
    FramingError,
    LengthPrefixFramer,
    ModbusMbapFramer,
    ModbusRtuFramer,
)


def _open_fd_count() -> int | None:
    for fd_dir in ("/dev/fd", "/proc/self/fd"):
        if os.path.isdir(fd_dir):
            return len(os.listdir(fd_dir))
    return None


async def test_regression_modbus_and_mt_sics_reinitialize_after_state_reset() -> None:
    """Confirmed Phase 1 defect: DeviceStateStore.reset() must restore adapter tables/weights."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"unit_ids": [1], "holding_registers": {0: 123}},
            ),
            DeviceConfig(
                id="scale",
                protocol="mt_sics",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"initial_gross_weight": 125.5, "initial_stable": True},
            ),
        ]
    )
    async with SimulationHarness(cfg) as h:
        m_host, m_port = h.get_address("plc")
        cli = AsyncModbusTcpClient(host=m_host, port=m_port, timeout=2.0)
        assert await cli.connect()
        try:
            assert not (await cli.write_register(0, 999, device_id=1)).isError()
            assert (await cli.read_holding_registers(0, count=1, device_id=1)).registers == [999]
            h.engine.devices.get("plc").state.reset()
            rd = await cli.read_holding_registers(0, count=1, device_id=1)
            assert not rd.isError()
            assert rd.registers == [123]
        finally:
            cli.close()

        s_host, s_port = h.get_address("scale")
        r, w = await asyncio.open_connection(s_host, s_port)
        try:
            h.set_state("scale", {"gross_weight": 500.0})
            w.write(b"S\r\n")
            await w.drain()
            assert b"500.00 g\r\n" in await asyncio.wait_for(r.readline(), timeout=2.0)

            h.engine.devices.get("scale").state.reset()
            w.write(b"S\r\n")
            await w.drain()
            assert await asyncio.wait_for(r.readline(), timeout=2.0) == b"S S     125.50 g\r\n"
        finally:
            w.close()
            await w.wait_closed()


async def test_regression_delimiter_framer_rejects_oversized_delimiterless_stream() -> None:
    """Confirmed Phase 1 defect: max_frame_bytes < 64 KiB must reject oversized streams promptly."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="lim",
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n", max_frame_bytes=64),
                protocol_options={"rules": [{"match": "PING", "response": "PONG"}]},
            )
        ]
    )
    async with SimulationHarness(cfg) as h:
        host, port = h.get_address("lim")
        r, w = await asyncio.open_connection(host, port)
        try:
            w.write(b"A" * 4096)
            await w.drain()
            ev = await h.wait_for_event("framing.error", device_id="lim", timeout=2.0)
            assert "max_frame_bytes" in str(ev.data.get("error", ""))
            # Connection is closed by server after framing error
            eof = await asyncio.wait_for(r.read(64), timeout=2.0)
            assert eof == b""
        finally:
            w.close()
            await w.wait_closed()


async def test_regression_scenario_match_hex_trigger_beyond_64_bytes() -> None:
    """Confirmed Phase 1 defect: scenario match_hex must inspect payload_hex past byte 64."""
    marker = b"ENDMARKER"
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="big",
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                protocol_options={"default_response": "OK"},
            )
        ]
    )
    scen = ScenarioConfig(
        name="big_hex",
        triggers=[
            RequestTriggerConfig(
                id="t_gt64",
                device_id="big",
                match_hex=marker.hex(),
                emit_event="big.marker.hit",
            )
        ],
        steps=[
            ScenarioStepConfig(
                action="wait_for_event",
                event_kind="big.marker.hit",
                device_id="big",
                timeout_ms=2000,
            )
        ],
    )
    async with SimulationHarness(cfg) as h:
        host, port = h.get_address("big")

        async def _send() -> None:
            await asyncio.sleep(0.02)
            r, w = await asyncio.open_connection(host, port)
            try:
                w.write(b"X" * 80 + marker + b"\n")
                await w.drain()
                assert await asyncio.wait_for(r.readline(), timeout=2.0) == b"OK\n"
            finally:
                w.close()
                await w.wait_closed()

        report, _ = await asyncio.gather(h.run_scenario(scen), _send())
        assert report.triggers_fired == {"t_gt64": 1}


async def test_concurrent_clients_stress_and_abrupt_rst_recovery() -> None:
    """Verify concurrent Modbus TCP + MT-SICS load and abrupt mid-frame RST disconnects."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="stress-modbus",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"unit_ids": [1], "holding_register_count": 32},
            ),
            DeviceConfig(
                id="stress-sics",
                protocol="mt_sics",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"initial_gross_weight": 100.0},
            ),
        ]
    )
    async with SimulationHarness(cfg) as h:
        m_host, m_port = h.get_address("stress-modbus")
        s_host, s_port = h.get_address("stress-sics")

        async def _modbus_worker(wid: int) -> None:
            cli = AsyncModbusTcpClient(host=m_host, port=m_port, timeout=5.0)
            assert await cli.connect()
            try:
                reg = wid % 32
                for i in range(10):
                    val = (wid * 100 + i) & 0xFFFF
                    assert not (await cli.write_register(reg, val, device_id=1)).isError()
                    rd = await cli.read_holding_registers(reg, count=1, device_id=1)
                    assert not rd.isError()
            finally:
                cli.close()

        async def _sics_worker() -> None:
            r, w = await asyncio.open_connection(s_host, s_port)
            try:
                for _ in range(10):
                    w.write(b"S\r\n")
                    await w.drain()
                    line = await asyncio.wait_for(r.readline(), timeout=5.0)
                    assert b"100.00 g\r\n" in line
            finally:
                w.close()
                await w.wait_closed()

        await asyncio.gather(
            *[_modbus_worker(i) for i in range(12)],
            *[_sics_worker() for _ in range(12)],
        )

        # Abrupt mid-frame RST disconnects followed by clean recovery
        for _ in range(10):
            _, w = await asyncio.open_connection(m_host, m_port)
            w.write(b"\x00\x01\x00\x00")
            await w.drain()
            w.transport.abort()
        await asyncio.sleep(0.05)

        cli = AsyncModbusTcpClient(host=m_host, port=m_port, timeout=2.0)
        assert await cli.connect()
        try:
            rd = await cli.read_holding_registers(0, count=1, device_id=1)
            assert not rd.isError()
        finally:
            cli.close()


async def test_repeated_start_stop_soak_and_backpressure_isolation() -> None:
    """Verify repeated start/stop cycles leak no FDs/tasks and stalled readers don't block stop."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="soak-scale",
                protocol="mt_sics",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"sir_interval_ms": 10.0, "initial_gross_weight": 50.0},
            )
        ]
    )
    gc.collect()
    fds_before = _open_fd_count()
    tasks_before = len(asyncio.all_tasks())

    for _ in range(15):
        async with SimulationHarness(cfg) as h:
            host, port = h.get_address("soak-scale")
            r, w = await asyncio.open_connection(host, port)
            w.write(b"S\r\n")
            await w.drain()
            assert b"50.00 g\r\n" in await asyncio.wait_for(r.readline(), timeout=2.0)
            w.close()
            await w.wait_closed()

    gc.collect()
    assert len(asyncio.all_tasks()) <= tasks_before
    fds_after = _open_fd_count()
    if fds_before is not None and fds_after is not None:
        assert fds_after <= fds_before

    # Backpressure: stalled SIR reader must not block healthy sibling client or stop()
    async with SimulationHarness(cfg) as h:
        host, port = h.get_address("soak-scale")
        _, stalled_w = await asyncio.open_connection(host, port)
        stalled_w.write(b"SIR\r\n")
        await stalled_w.drain()
        await asyncio.sleep(0.1)

        ok_r, ok_w = await asyncio.open_connection(host, port)
        try:
            ok_w.write(b"S\r\n")
            await ok_w.drain()
            assert b"50.00 g\r\n" in await asyncio.wait_for(ok_r.readline(), timeout=2.0)
        finally:
            ok_w.close()
            await ok_w.wait_closed()
        t0 = time.perf_counter()
    stop_elapsed = time.perf_counter() - t0
    stalled_w.close()
    assert stop_elapsed < 1.0


async def test_seeded_framer_fuzz_no_hangs_or_unhandled_exceptions() -> None:
    """Property/fuzz test across all 5 framers with 500 seeded random malformed byte streams."""
    rng = random.Random(20261207)
    framers = [
        DelimiterFramer(b"\r\n", max_frame_bytes=128),
        LengthPrefixFramer(2, max_frame_bytes=128),
        FixedLengthFramer(16, max_frame_bytes=128),
        ModbusMbapFramer(max_frame_bytes=260),
        ModbusRtuFramer(max_frame_bytes=256),
    ]
    for framer in framers:
        for _ in range(100):
            payload = rng.randbytes(rng.randint(0, 300))
            reader = asyncio.StreamReader(limit=max(64, framer.max_frame_bytes + 64))
            reader.feed_data(payload)
            reader.feed_eof()
            try:
                while True:
                    frame = await asyncio.wait_for(framer.read_frame(reader), timeout=0.5)
                    if frame is None:
                        break
                    assert len(frame) <= framer.max_frame_bytes + 2
            except (FramingError, FrameTooLargeError):
                pass


def test_soak_benchmark_cross_platform_telemetry_collectors() -> None:
    """Verify RSS and FD/handle collectors return positive metrics on Linux, macOS, and Windows."""
    rss = bench._live_rss_kib()
    fds_or_handles = bench._open_fd_count()
    specs = bench._collect_hardware_specs()

    assert rss > 0, f"Expected positive RSS KiB, got {rss}"
    assert fds_or_handles > 0, f"Expected positive FD/handle count, got {fds_or_handles}"
    assert specs["python_version"]
    assert specs["fd_metric"] in {"open_fds", "windows_handles"}


def test_soak_reports_failed_startups_and_closes_each_client(tmp_path: Path) -> None:
    report = tmp_path / "failed.json"
    argv = ["soak_benchmark.py", "--mode", "soak", "--duration-seconds", "10", "-o", str(report)]
    tracing = tracemalloc.is_tracing()
    with (
        patch.object(sys, "argv", argv),
        patch.object(
            AsyncModbusTcpClient, "connect", side_effect=OSError("unavailable")
        ) as connect,
        patch.object(AsyncModbusTcpClient, "close", autospec=True) as close,
    ):
        assert bench.main() == 1
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["status"] == "failed"
    assert len(data["worker_ops"]) == 11
    assert sum(data["worker_ops"].values()) == data["total_ops"]
    assert data["unexpected_error_count"] == connect.call_count == close.call_count == 7
    assert all("unavailable" in err for err in data["sample_errors"])
    assert not data["runner"]["new_threads_after"] and not data["lingering_tasks"]
    assert tracemalloc.is_tracing() == tracing


async def test_soak_rejects_empty_or_unbounded_sampling() -> None:
    for duration, interval in [(0, 1), (5, 0), (-1, 2)]:
        with pytest.raises(ValueError, match="positive"):
            await bench.run_continuous_soak(
                duration_seconds=duration, interval_seconds=interval, output_path=None
            )


async def test_handshake_window_preserves_concurrent_client_count() -> None:
    for window in (None, 2):
        result = await bench._run_concurrency_level(9, ops_per_client=2, connect_window=window)
        assert result["connect_window"] == (window or 9)
        assert result["clients"] == result["connected"] == 9
        assert result["error_count"] == 0 and result["ok_ops"] == 18
