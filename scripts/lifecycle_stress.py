"""Measure repeated ownership transitions against loopback and private test PTYs.

Run with the locked dev group. The optional printing extra adds a virtual ZPL
endpoint to the mixed phase, including on Windows. No existing serial device,
system print queue, driver, or network interface is needed.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import errno
import importlib.util
import json
import os
import socket
import sys
import tempfile
import threading
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import psutil

from virtrig import DeviceConfig, EngineConfig, SimulationEngine, TrafficRecorder, TransportConfig
from virtrig.config import FramingConfig
from virtrig.events import Event
from virtrig.printing import get_printer_store
from virtrig.testing import SyncSimulationHarness

PRINTING = importlib.util.find_spec("zxingcpp") is not None
COUNTER = "handles" if os.name == "nt" else "fds"


def tcp_pairs() -> set[tuple[tuple[str, int], tuple[str, int]]]:
    return {
        ((s.laddr.ip, s.laddr.port), (s.raddr.ip, s.raddr.port))
        for s in psutil.Process().net_connections(kind="tcp")
        if s.status == psutil.CONN_ESTABLISHED and s.raddr
    }


def snapshot(root: Path) -> dict[str, int]:
    process = psutil.Process()
    sockets = process.net_connections(kind="tcp")
    # The Windows proactor uses a private loopback TCP pair to wake its loop.
    # Match both endpoints exactly. An unrelated pair with the same count fails.
    loop = asyncio.get_running_loop()
    wakeups = set()
    for name in ("_ssock", "_csock"):
        sock = getattr(loop, name, None)
        if sock is not None and sock.family in (socket.AF_INET, socket.AF_INET6):
            wakeups.add((sock.getsockname()[:2], sock.getpeername()[:2]))
    actual = tcp_pairs()
    if actual != wakeups:
        raise AssertionError(f"Unexpected TCP endpoints (actual={actual}, loop={wakeups})")
    return {
        "rss_bytes": process.memory_info().rss,
        COUNTER: getattr(process, "num_" + COUNTER)(),
        "tasks": len(asyncio.all_tasks()),
        "threads": threading.active_count(),
        "native_threads": process.num_threads(),
        "children": len(process.children(recursive=True)),
        "listeners": sum(s.status == psutil.CONN_LISTEN for s in sockets),
        "established": len(actual),
        "loop_wakeups": len(wakeups),
        "temp_entries": len(list(root.iterdir())),
    }


def endpoint(name: str, transport: TransportConfig | None = None) -> DeviceConfig:
    return DeviceConfig(
        id=name,
        protocol="generic_tcp",
        protocol_options={"default_response": "OK"},
        framing=FramingConfig(mode="delimiter", delimiter="\n"),
        transport=transport or TransportConfig(type="tcp", host="127.0.0.1", port=0),
    )


def rebind(address: tuple[str, int]) -> None:
    with socket.socket() as probe:
        if os.name == "posix":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(address)
        probe.listen(1)


def released(engine: SimulationEngine) -> None:
    assert not engine.is_running
    for device in engine.devices.all():
        assert not device.needs_cleanup and device.address is None
        assert not device.transport.active_connection_count
    bus = engine.events
    assert not (bus.pending_subscriber_tasks or bus._subscribers or bus._waiters)


async def rollback(engine: SimulationEngine, cancel: bool) -> None:
    """Park the third protocol after two real listener allocations."""
    entered = asyncio.Event()

    async def interrupt(_state: object) -> None:
        entered.set()
        if cancel:
            await asyncio.Event().wait()
        else:
            raise OSError("third protocol failed")

    first, second, third = engine.devices.all()
    addresses: list[tuple[str, int]] = []

    def bound(event: Event) -> None:
        if event.kind == "device.started" and event.device_id:
            addresses.append(engine.get_address(event.device_id).as_tuple())

    engine.events.subscribe(bound)
    with patch.object(third.protocol, "on_start", interrupt):
        task = asyncio.create_task(engine.start())
        try:
            await entered.wait()
            if cancel:
                assert first.is_running and second.is_running
                task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                if not cancel:
                    raise
            except OSError as exc:
                if cancel or str(exc) != "third protocol failed":
                    raise
            else:
                raise AssertionError("Injected startup interruption was lost")
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    released(engine)
    assert len(addresses) == 2
    for address in addresses:
        rebind(address)


async def active_client(engine: SimulationEngine, trace: Path) -> None:
    """Keep real traffic and a blocked event subscriber live until stop."""
    entered, finalized = asyncio.Event(), asyncio.Event()

    async def hold(event: Event) -> None:
        if event.kind == "connection.opened":
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                finalized.set()

    engine.events.subscribe(hold)
    recorder = TrafficRecorder(engine.events, trace).start()
    handle = recorder._file
    address = (await engine.start())["tcp"].as_tuple()
    reader, writer = await asyncio.open_connection(*address)
    try:
        writer.write(b"PING\n")
        await writer.drain()
        assert await reader.readline() == b"OK\n"
        await entered.wait()
        await engine.stop()
        assert await reader.read() == b"" and finalized.is_set()
    finally:
        writer.close()
        await writer.wait_closed()
    assert handle is not None and handle.closed
    released(engine)
    verify_trace(recorder, trace)
    if os.name == "posix":
        rebind(address)


def verify_trace(recorder: TrafficRecorder, trace: Path) -> None:
    """Check the two synthetic frames and dispose of this cycle's scratch log."""
    records = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    assert recorder.record_count == len(records)
    assert {"frame.received", "frame.sent"} <= {r["kind"] for r in records}
    trace.unlink()


async def exchange(fd: int) -> None:
    """Exercise an OS PTY through readiness notifications, without polling."""
    loop = asyncio.get_running_loop()
    os.set_blocking(fd, False)
    assert os.write(fd, b"PING\n") == 5
    data = bytearray()
    while not data.endswith(b"\n"):
        ready = asyncio.Event()
        loop.add_reader(fd, ready.set)
        try:
            await ready.wait()
            part = os.read(fd, 32)
            assert part
            data.extend(part)
        finally:
            loop.remove_reader(fd)
    assert data == b"OK\n"


async def mixed(root: Path) -> None:
    devices = [endpoint("tcp")]
    link = root / "pty"
    with contextlib.ExitStack() as resources:
        if os.name == "posix":
            import pty

            master, slave = pty.openpty()
            resources.callback(os.close, master)
            resources.callback(os.close, slave)
            original = os.ttyname(slave)
            devices.extend(
                [
                    endpoint("pty", TransportConfig(type="pty", options={"symlink": str(link)})),
                    endpoint("serial", TransportConfig(type="serial", options={"port": original})),
                ]
            )
        if PRINTING:
            devices.append(
                DeviceConfig(
                    id="zpl", protocol="zpl_printer", transport=TransportConfig(type="tcp", port=0)
                )
            )
        engine = SimulationEngine(EngineConfig(devices=devices))
        owned_fds: list[int] = []
        async with engine:
            addresses = [
                engine.get_address(dev.id).as_tuple()
                for dev in devices
                if dev.transport.type == "tcp"
            ]
            if PRINTING:
                assert get_printer_store("zpl") is not None
            if os.name == "posix":
                assert link.is_symlink() and link.exists()
                for name, field in (("pty", "_master_fd"), ("pty", "_slave_fd"), ("serial", "_fd")):
                    owned_fds.append(getattr(engine.devices.get(name).transport, field))
                with link.open("r+b", buffering=0) as reader:
                    await exchange(reader.fileno())
                await exchange(master)
        released(engine)
        assert get_printer_store("zpl") is None
        assert not link.is_symlink()
        for fd in owned_fds:
            try:
                os.fstat(fd)
            except OSError as exc:
                if exc.errno != errno.EBADF:
                    raise
            else:
                raise AssertionError("Transport descriptor still open")
        if os.name == "posix":
            assert os.ttyname(slave) == original and os.fstat(master)
        for address in addresses:
            rebind(address)


async def measure(
    root: Path, count: int, operation: Callable[[], Awaitable[None]]
) -> dict[str, Any]:
    before = snapshot(root)
    started = time.monotonic()
    max_rss = before["rss_bytes"]
    checkpoints: dict[int, int] = {}
    for i in range(count):
        async with asyncio.timeout(10):
            await operation()
        if (i + 1) % 25 == 0:
            rss = psutil.Process().memory_info().rss
            max_rss = max(max_rss, rss)
            if (i + 1) % 1000 == 0:
                checkpoints[i + 1] = rss
    elapsed = time.monotonic() - started
    after = snapshot(root)
    delta = {k: after[k] - before[k] for k in before}
    result = {
        "cycles": count,
        "elapsed_s": round(elapsed, 4),
        "delta": delta,
        "rss_at_cycle": checkpoints,
        "rss_high_sample_bytes": max(max_rss, after["rss_bytes"]),
    }
    # Native pool workers and their handles may retire between phases.
    # Keep raw values. Check process-wide growth across all phases below.
    if any(v for k, v in delta.items() if k not in {"rss_bytes", "native_threads", "handles"}):
        raise AssertionError(f"Resources changed after phase: {result}")
    return result


async def qualify(root: Path, cycles: int, trials: int) -> dict[str, Any]:
    single = EngineConfig(devices=[endpoint("tcp")])
    engine = SimulationEngine(single)
    triple = SimulationEngine(EngineConfig(devices=[endpoint(str(i)) for i in range(3)]))
    harness = SyncSimulationHarness(single)

    async def normal() -> None:
        address = (await engine.start())["tcp"].as_tuple()
        await engine.stop()
        released(engine)
        rebind(address)

    async def concurrent() -> None:
        attempts = await asyncio.gather(*(engine.start() for _ in range(4)))
        assert all(result == attempts[0] for result in attempts)
        await asyncio.gather(*(engine.stop() for _ in range(4)))
        released(engine)
        rebind(attempts[0]["tcp"].as_tuple())

    async def synchronous() -> None:
        with harness:
            address = harness.get_address("tcp")
        assert harness._thread is None and harness._loop is None
        rebind(address)

    operations: dict[str, Callable[[], Awaitable[None]]] = {
        "normal": normal,
        "cancel_third": lambda: rollback(triple, True),
        "fail_third": lambda: rollback(triple, False),
        "concurrent_four_callers": concurrent,
        "active_client_recorder": lambda: active_client(engine, root / "trace.jsonl"),
        "mixed": lambda: mixed(root),
        "sync_worker": synchronous,
    }
    try:
        for operation in operations.values():
            async with asyncio.timeout(10):
                await operation()
        report: dict[str, Any] = {
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "printing": PRINTING,
            "posix_pty_serial": os.name == "posix",
            "warmup_per_phase": 1,
            "before": snapshot(root),
        }
        for key in ("children", "listeners", "temp_entries"):
            assert report["before"][key] == 0, (key, report["before"])
        for name, operation in operations.items():
            result = await measure(root, cycles if name == "normal" else trials, operation)
            released(engine)
            released(triple)
            print(f"{name}: {json.dumps(result)}", file=sys.stderr, flush=True)
            report[name] = result
        report["after"] = snapshot(root)
        report["retained_history"] = len(engine.events.history())
        return report
    finally:
        await asyncio.gather(engine.stop(), triple.stop())
        harness.stop()


def main() -> None:
    if not __debug__:
        raise RuntimeError("Lifecycle checks require assertions (omit -O)")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=int, default=1000)
    parser.add_argument("--trials", type=int, default=100)
    args = parser.parse_args()
    if not (1 <= args.cycles <= 100_000 and 1 <= args.trials <= 10_000):
        parser.error("Use 1..100000 cycles and 1..10000 trials")
    with (
        tempfile.TemporaryDirectory(prefix="virtrig_lifecycle_") as directory,
        tempfile.TemporaryFile() as external,
    ):
        # A lower process count does not prove we preserved unrelated handles.
        token = os.urandom(32)
        external.write(token)
        external.flush()
        root = Path(directory)
        assert not tcp_pairs()
        result = asyncio.run(qualify(root, args.cycles, args.trials))
        result["established_after_loop_close"] = len(tcp_pairs())
        assert result["established_after_loop_close"] == 0
        external.seek(0)
        assert external.read() == token
        result["external_file_preserved"] = True
    assert not root.exists()
    print(json.dumps(result, indent=2), flush=True)
    if result["after"][COUNTER] > result["before"][COUNTER]:
        raise AssertionError(f"Process {COUNTER} increased across the workload")


if __name__ == "__main__":
    main()
