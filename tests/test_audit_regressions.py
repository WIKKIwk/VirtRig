"""Regression tests locking in every confirmed defect uncovered during Milestone 1 audit."""

from __future__ import annotations

import asyncio
import time

import pytest

from virtrig.clock import SystemClock
from virtrig.config import DeviceConfig, EngineConfig, FaultRuleConfig
from virtrig.devices import (
    build_generic_tcp_device_config,
    build_mt_sics_scale_config,
)
from virtrig.engine import SimulationEngine
from virtrig.events import Event, EventBus
from virtrig.testing import SimulationHarness


async def test_regression_event_bus_async_subscriber_cleanup_and_error_isolation() -> None:
    """Audit #1: async subscriber errors do not leak tasks and stop() cancels pending ones."""
    bus = EventBus()
    started = asyncio.Event()
    cancelled = False

    async def slow_subscriber(ev: Event) -> None:
        nonlocal cancelled
        started.set()
        try:
            await asyncio.sleep(10.0)
        except asyncio.CancelledError:
            cancelled = True
            raise

    async def failing_subscriber(ev: Event) -> None:
        raise RuntimeError("boom in subscriber")

    bus.subscribe(slow_subscriber)
    bus.subscribe(failing_subscriber)

    bus.emit("test.event")
    await asyncio.wait_for(started.wait(), timeout=1.0)
    assert bus.pending_subscriber_tasks >= 1

    await bus.close()
    assert bus.pending_subscriber_tasks == 0
    assert cancelled is True


async def test_regression_stop_cancels_sleeping_timeout_fault_promptly() -> None:
    """Audit defect #2: stopping engine while a connection sleeps in a 10s timeout exits fast."""
    cfg = EngineConfig(
        devices=[
            build_generic_tcp_device_config(
                "slow-dev",
                rules=[{"match": "PING", "response": "PONG"}],
            )
        ]
    )
    engine = SimulationEngine(cfg)
    await engine.start()
    host, port = engine.get_address("slow-dev").as_tuple()

    await engine.inject_fault(
        FaultRuleConfig(
            id="long-hang",
            device_id="slow-dev",
            kind="timeout",
            timeout_ms=10_000,
        )
    )

    reader, writer = await asyncio.open_connection(host, port)
    writer.write(b"PING\n")
    await writer.drain()
    await engine.events.wait_for(lambda ev: ev.kind == "fault.triggered", timeout=2.0)

    t0 = time.perf_counter()
    await engine.stop()
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.5, f"stop() took too long ({elapsed:.2f}s) while timeout fault was sleeping"

    writer.close()
    await writer.wait_closed()
    assert reader is not None


async def test_regression_sir_stream_task_cleaned_up_on_disconnect_and_stop() -> None:
    """Audit defect #3: continuous SIR stream tasks are cancelled with zero leaks on disconnect."""
    cfg = EngineConfig(devices=[build_mt_sics_scale_config("scale-clean", sir_interval_ms=25.0)])
    tasks_before = len(asyncio.all_tasks())

    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address("scale-clean")
        reader, writer = await asyncio.open_connection(host, port)
        writer.write(b"SIR\r\n")
        await writer.drain()
        line1 = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=1.0)
        line2 = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=1.0)
        assert line1.startswith(b"S ")
        assert line2.startswith(b"S ")

        # Close client abruptly without '@' cancel -> server must cancel stream task cleanly
        writer.close()
        await writer.wait_closed()
        await harness.wait_for_event("connection.closed", device_id="scale-clean", timeout=2.0)
        assert len(harness.engine.devices.get("scale-clean")._stream_tasks) == 0

    await asyncio.sleep(0.02)
    assert len(asyncio.all_tasks()) <= tasks_before


async def test_regression_connection_refused_is_distinct_from_unavailable() -> None:
    """Audit defect #4: connection_refused truly closes listener -> OS ConnectionRefusedError."""
    cfg = EngineConfig(
        devices=[
            build_generic_tcp_device_config(
                "net-dev",
                rules=[{"match": "PING", "response": "PONG"}],
            )
        ]
    )
    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address("net-dev")

        # 1) 'connection_refused' -> OS kernel refuses SYN with ConnectionRefusedError
        await harness.inject_fault(
            FaultRuleConfig(id="refuse", device_id="net-dev", kind="connection_refused")
        )
        with pytest.raises(ConnectionRefusedError):
            await asyncio.open_connection(host, port)
        assert harness.events(kind="connection.rejected", device_id="net-dev") == []

        # Recovery rebinds the exact same port
        await harness.remove_fault("refuse")
        r1, w1 = await asyncio.open_connection(host, port)
        w1.write(b"PING\n")
        await w1.drain()
        assert await r1.readline() == b"PONG\n"
        w1.close()
        await w1.wait_closed()

        # 2) 'unavailable' -> listener stays open and aborts accepted connections
        await harness.inject_fault(
            FaultRuleConfig(id="unavail", device_id="net-dev", kind="unavailable")
        )
        r2, w2 = await asyncio.open_connection(host, port)
        try:
            assert await r2.read(16) == b""
        except ConnectionResetError:
            pass
        finally:
            w2.close()
            await w2.wait_closed()
        harness.assert_event_occurred("connection.rejected", device_id="net-dev", min_count=1)


async def test_regression_protocol_default_framing_when_omitted() -> None:
    """Audit defect #5: omitting framing in DeviceConfig selects protocol's natural framing."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(id="default-modbus", protocol="modbus_tcp"),
            DeviceConfig(id="default-sics", protocol="mt_sics"),
        ]
    )
    async with SimulationHarness(cfg) as harness:
        s_host, s_port = harness.get_address("default-sics")
        reader, writer = await asyncio.open_connection(s_host, s_port)
        try:
            writer.write(b"I4\r\n")
            await writer.drain()
            resp = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=1.0)
            assert resp.startswith(b'I4 A "')
        finally:
            writer.close()
            await writer.wait_closed()


async def test_regression_repeated_startup_and_shutdown_cycles() -> None:
    """Repeated start/connect/stop cycles must cleanly release resources without leaking tasks."""
    tasks_before = len(asyncio.all_tasks())
    for _ in range(8):
        cfg = EngineConfig(
            devices=[
                build_generic_tcp_device_config(
                    "cycle-dev",
                    rules=[{"match": "PING", "response": "PONG"}],
                )
            ]
        )
        async with SimulationHarness(cfg) as harness:
            host, port = harness.get_address("cycle-dev")
            reader, writer = await asyncio.open_connection(host, port)
            writer.write(b"PING\n")
            await writer.drain()
            assert await reader.readline() == b"PONG\n"
            writer.close()
            await writer.wait_closed()

    await asyncio.sleep(0.02)
    assert len(asyncio.all_tasks()) <= tasks_before


async def test_regression_fault_trigger_count_preserved_after_removal() -> None:
    """Fault trigger count history must remain queryable after a fault is removed on recovery."""
    cfg = EngineConfig(
        devices=[
            build_generic_tcp_device_config(
                "hist-dev",
                rules=[{"match": "PING", "response": "PONG"}],
            )
        ]
    )
    async with SimulationHarness(cfg) as harness:
        await harness.inject_fault(
            FaultRuleConfig(id="temp-refuse", device_id="hist-dev", kind="connection_refused")
        )
        assert await harness.remove_fault("temp-refuse") is True
        harness.assert_fault_triggered("temp-refuse", min_times=1)


async def test_regression_system_clock_guards_against_coarse_os_timer_resolution() -> None:
    """CI regression (Windows Python 3.11/3.12): SystemClock.sleep must not wake in 0ms."""
    coarse_clock = SystemClock(loop_clock_resolution=0.015625)
    t0 = coarse_clock.now()
    await coarse_clock.sleep(0.015)
    elapsed = coarse_clock.now() - t0
    assert elapsed >= 0.014, f"SystemClock.sleep(0.015) returned too early: {elapsed * 1000:.2f}ms"
