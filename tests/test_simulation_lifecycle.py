"""Failure injection at ownership boundaries, using real loopback sockets and test PTYs."""

from __future__ import annotations

import asyncio
import inspect
import os
import socket
import sys
import threading
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from virtrig import DeviceConfig, EngineConfig, FaultRuleConfig, SimulationEngine, TransportConfig
from virtrig.cli import _finish_recording, _run_engine_async
from virtrig.clock import ManualClock
from virtrig.config import RequestTriggerConfig, ScenarioConfig, ScenarioStepConfig
from virtrig.events import Event, EventBus
from virtrig.recording import TrafficRecorder, import_tshark_json
from virtrig.testing import SimulationHarness, SyncSimulationHarness
from virtrig.transport.base import ClientConnection, TransportAddress, close_session
from virtrig.transport.tcp import AsyncioTcpTransport


def config(*names: str) -> EngineConfig:
    return EngineConfig(
        devices=[
            DeviceConfig(
                id=name,
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
            )
            for name in names
        ]
    )


def assert_released(addresses: list[TransportAddress]) -> None:
    for address in addresses:
        with socket.socket() as probe:
            probe.bind(address.as_tuple())
            probe.listen(1)


class Barrier:
    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def pause(self, *_args: Any, **_kwargs: Any) -> None:
        self.entered.set()
        await self.release.wait()

    async def wait(self) -> None:
        await asyncio.wait_for(self.entered.wait(), timeout=3)


@pytest.mark.parametrize("stage", ["allocation", "protocol", "serving", "second", "faults"])
async def test_cancel_and_retry(
    stage: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = SimulationEngine(config("a", "b", "c"))
    recorder = TrafficRecorder(engine.events, tmp_path / "startup.jsonl").start()
    barrier = Barrier()
    first, second, _ = engine.devices.all()
    with monkeypatch.context() as m:
        if stage == "allocation":
            m.setattr(first.transport, "start", barrier.pause)
        elif stage == "protocol":
            m.setattr(second.protocol, "on_start", barrier.pause)
        elif stage == "serving":
            # Observe cancellation after asyncio owns a bound socket, before start returns.
            original = asyncio.Server.start_serving

            async def starting(server: asyncio.Server) -> None:
                await original(server)
                await barrier.pause()

            m.setattr(asyncio.Server, "start_serving", starting)
        elif stage == "second":
            m.setattr(second, "start", barrier.pause)
        else:
            m.setattr(engine, "_sync_lifecycle_faults", barrier.pause)

        task = asyncio.create_task(engine.start())
        await barrier.wait()
        addresses = [d.address for d in engine.devices.all() if d.address is not None]
        assert len(addresses) == {"allocation": 0, "faults": 3}.get(stage, 1)
        assert not engine.is_running
        with pytest.raises(RuntimeError, match="transition"):
            engine.add_device(config("late").devices[0])
        with pytest.raises(RuntimeError, match="transition"):
            await engine.inject_fault(FaultRuleConfig(id="f", kind="unavailable"))
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 3)
        assert all(not d.needs_cleanup and d.address is None for d in engine.devices.all())
        assert recorder._file is None and not engine.events._subscribers
        assert_released(addresses)
    async with engine:
        assert engine.is_running and len(await engine.start()) == 3
    assert not engine.is_running


@pytest.mark.parametrize("order", [("x", "a", "b"), ("a", "x", "b"), ("a", "b", "x")])
async def test_partial_start_preserves_unrelated_resources(order: tuple[str, ...]) -> None:
    with socket.socket() as external:
        external.bind(("127.0.0.1", 0))
        external.listen(1)
        cfg = config("prior", *order)
        cfg.devices[1 + order.index("x")].transport.port = external.getsockname()[1]
        engine = SimulationEngine(cfg)
        prior = await engine.lifecycle.start_device("prior")
        try:
            with pytest.raises(OSError):
                await engine.start()
            assert not engine.is_running
            assert engine.get_address("prior") == prior
            external.setblocking(False)
            _, writer = await asyncio.open_connection(*external.getsockname())
            client, _ = await asyncio.wait_for(asyncio.get_running_loop().sock_accept(external), 2)
            writer.close()
            client.close()
            await writer.wait_closed()
            for name in order:
                assert engine.devices.get(name).address is None
            with pytest.raises(RuntimeError, match="Stop device"):
                engine.devices.unregister("prior")
        finally:
            await engine.stop()
        assert_released([prior])


async def test_start_fault_and_failed_cleanup_keep_the_original_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = SimulationEngine(config("a", "b", "c"))
    teardown = []

    async def fail() -> None:
        raise ValueError("initial fault")

    monkeypatch.setattr(engine, "_sync_lifecycle_faults", fail)
    for device in engine.devices.all():

        async def release(state: Any) -> None:
            teardown.append(state.device_id)
            if state.device_id == "b":
                raise OSError("secondary release error")

        monkeypatch.setattr(device.protocol, "on_stop", release)
    with pytest.raises(ValueError, match="initial fault") as error:
        await engine.start()
    assert "secondary release error" in str(error.value.__notes__)
    assert teardown == ["c", "b", "a"]
    assert not engine.is_running and all(d.address is None for d in engine.devices.all())
    monkeypatch.undo()
    await engine.stop()
    async with engine:
        assert engine.is_running


async def test_concurrent_starts_and_cancelled_waiter(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = SimulationEngine(config("a"))
    barrier = Barrier()
    monkeypatch.setattr(engine.devices.get("a").protocol, "on_start", barrier.pause)
    owner = asyncio.create_task(engine.start())
    await barrier.wait()
    joined = asyncio.create_task(engine.start())
    cancelled = asyncio.create_task(engine.start())
    asyncio.get_running_loop().call_soon(cancelled.cancel)
    with pytest.raises(asyncio.CancelledError):
        await cancelled
    barrier.release.set()
    addresses = await owner
    addresses.clear()
    assert await joined == await engine.start() == {"a": engine.get_address("a")}
    assert len(engine.events.history(kind="engine.started")) == 1
    await asyncio.gather(engine.stop(), engine.stop(), engine.stop())
    await engine.stop()
    assert len(engine.events.history(kind="engine.stopped")) == 1


async def test_failed_start_joiners_wait_for_recorder_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = SimulationEngine(config("a"))
    recorder = TrafficRecorder(engine.events, tmp_path / "failure.jsonl").start()
    starting, draining = Barrier(), Barrier()
    close = engine.events.close

    async def fail(_state: Any) -> None:
        await starting.pause()
        raise OSError("protocol failed")

    async def wait_to_close() -> None:
        await draining.pause()
        await close()

    async def attempt() -> None:
        with pytest.raises(OSError, match="protocol failed"):
            await engine.start()
        assert recorder._file is None

    monkeypatch.setattr(engine.devices.get("a").protocol, "on_start", fail)
    monkeypatch.setattr(engine.events, "close", wait_to_close)
    owner = asyncio.create_task(attempt())
    await starting.wait()
    joined = asyncio.create_task(attempt())
    starting.release.set()
    try:
        await draining.wait()
        assert not owner.done() and not joined.done()
    finally:
        draining.release.set()
        await asyncio.wait_for(asyncio.gather(owner, joined), 3)
    assert not engine.is_running


async def test_stop_during_start_cancels_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = SimulationEngine(config("a", "b"))
    barrier = Barrier()
    monkeypatch.setattr(engine.devices.get("b").protocol, "on_start", barrier.pause)
    owner = asyncio.create_task(engine.start())
    await barrier.wait()
    address = engine.get_address("a")
    await asyncio.wait_for(engine.stop(), timeout=3)
    with pytest.raises(asyncio.CancelledError):
        await owner
    assert_released([address])
    assert not engine.is_running and not engine.events.history(kind="engine.started")


async def test_repeated_cancellation_during_rollback(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = SimulationEngine(config("a", "b"))
    startup, cleanup = Barrier(), Barrier()
    monkeypatch.setattr(engine.devices.get("b").protocol, "on_start", startup.pause)
    monkeypatch.setattr(engine.devices.get("b").protocol, "on_stop", cleanup.pause)
    task = asyncio.create_task(engine.start())
    await startup.wait()
    address = engine.get_address("a")
    task.cancel()
    await cleanup.wait()
    task.cancel()
    cleanup.release.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 3)
    assert_released([address])


async def test_stop_cancellation_drains_active_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = SimulationEngine(config("a", "b"))
    barrier = Barrier()
    monkeypatch.setattr(engine.devices.get("b").protocol, "on_stop", barrier.pause)
    await engine.start()
    reader, writer = await asyncio.open_connection(*engine.get_address("a").as_tuple())
    try:
        await engine.events.wait_for(lambda e: e.kind == "connection.opened", include_history=True)
        owner = asyncio.create_task(engine.stop())
        await barrier.wait()
        owner.cancel()
        joined = asyncio.create_task(engine.stop())
        with pytest.raises(RuntimeError, match="stopping"):
            await engine.start()
        barrier.release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(owner, 3)
        await joined
        assert await asyncio.wait_for(reader.read(), 2) == b""
        assert not engine.devices.get("a").transport.active_connection_count
        assert len(engine.events.history(kind="engine.stopped")) == 1
    finally:
        writer.close()
        await writer.wait_closed()


async def test_callback_shutdown_and_waiters() -> None:
    engine = SimulationEngine(config("a"))
    subscribed, blocked = asyncio.Event(), asyncio.Event()
    observed: list[str] = []

    async def callback(event: Event) -> None:
        if event.kind == "engine.started":
            subscribed.set()
            try:
                await blocked.wait()
            finally:
                engine.events.emit("subscriber.cleanup")
                with pytest.raises(RuntimeError, match="callbacks"):
                    await engine.stop()
                observed.append("cleaned")

    engine.events.subscribe(callback)
    await engine.start()
    await asyncio.wait_for(subscribed.wait(), 2)
    waiter = asyncio.create_task(engine.events.wait_for(lambda _: False))
    await asyncio.wait_for(engine.stop(), 3)
    with pytest.raises(asyncio.CancelledError):
        await waiter
    assert observed == ["cleaned"]
    assert engine.events.pending_subscriber_tasks == 0
    assert not engine.events._subscribers and not engine.events._waiters


async def test_scenario_and_trigger_cancel_without_advancing_virtual_time() -> None:
    clock = ManualClock()
    engine = SimulationEngine(config("a"), clock=clock)
    step = ScenarioStepConfig(action="wait", duration_ms=60000)
    scenario = ScenarioConfig(
        name="suspended",
        steps=[step],
        triggers=[RequestTriggerConfig(id="hold", device_id="a", actions=[step])],
    )
    await engine.start()
    run = asyncio.create_task(engine.run_scenario(scenario))
    await engine.events.wait_for(lambda e: e.kind == "scenario.step", timeout=2)
    engine.events.emit("frame.received", device_id="a")
    await engine.events.wait_for(
        lambda e: e.kind == "scenario.step" and e.data["scenario"] == "suspended:hold", timeout=2
    )
    assert clock.pending_sleepers == 2
    await asyncio.wait_for(engine.stop(), 3)
    with pytest.raises(asyncio.CancelledError):
        await run
    assert not clock._waiters and not engine.events._subscribers
    assert not engine.events.history(kind="scenario.completed")


async def test_async_context_body_error_survives_teardown(monkeypatch: pytest.MonkeyPatch) -> None:
    harness = SimulationHarness(config("a", "b"))
    monkeypatch.setattr(
        harness.engine.devices.get("b").protocol,
        "on_stop",
        AsyncMock(side_effect=OSError("stop failed")),
    )
    with pytest.raises(ValueError, match="body") as error:
        async with harness:
            raise ValueError("body")
    assert "stop failed" in str(error.value.__notes__)
    assert all(d.address is None for d in harness.engine.devices.all())
    assert not harness.engine.is_running
    monkeypatch.undo()
    await harness.stop()


async def test_stop_reports_all_failures_and_can_be_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = SimulationEngine(config("a", "b", "c"))
    addresses = await engine.start()
    for name in ("a", "c"):
        monkeypatch.setattr(
            engine.devices.get(name).protocol, "on_stop", AsyncMock(side_effect=OSError(name))
        )
    with pytest.raises(ExceptionGroup) as error:
        await engine.stop()
    assert [str(e) for e in error.value.exceptions] == ["c", "a"]
    assert_released(list(addresses.values()))
    monkeypatch.undo()
    await engine.stop()
    async with engine:
        assert engine.is_running


async def test_recorder_subscription_cancel_and_session_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bus = EventBus()
    path = tmp_path / "owned.jsonl"
    recorder = TrafficRecorder(bus, path, max_records=1)
    with monkeypatch.context() as m:

        def cancel(*_args: Any, **_kwargs: Any) -> None:
            raise asyncio.CancelledError

        m.setattr(bus, "subscribe", cancel)
        with pytest.raises(asyncio.CancelledError):
            recorder.start()
    assert recorder._file is None and not bus._subscribers
    for _ in range(2):
        recorder.start()
        bus.emit("frame.received", data={"hex": "0123"})
        await bus.close()
        assert recorder.record_count == 1 and recorder._file is None
        assert len(path.read_text().splitlines()) == 1
        assert not bus._subscribers


def test_tshark_aliases_and_transactional_output(tmp_path: Path) -> None:
    src, dst = tmp_path / "in", tmp_path / "out"
    src.write_bytes(b"[]")
    hardlink = tmp_path / "alternate"
    hardlink.hardlink_to(src)
    aliases = [src, hardlink]
    if os.name == "posix":
        link = tmp_path / "link"
        link.symlink_to(src)
        aliases.append(link)
    for other in aliases:
        with pytest.raises(ValueError, match="different files"):
            import_tshark_json(src, other, device_port=502)
        assert src.read_bytes() == b"[]"
    dst.write_bytes(b"prior")
    paths = set(tmp_path.iterdir())
    with (
        patch.object(Path, "replace", side_effect=OSError("commit failed")),
        pytest.raises(OSError, match="commit failed"),
    ):
        import_tshark_json(src, dst, device_port=502)
    assert set(tmp_path.iterdir()) == paths
    assert dst.read_bytes() == b"prior" and src.read_bytes() == b"[]"
    import_tshark_json(src, dst, device_port=502)
    assert dst.read_bytes() == b""


def test_independent_worker_failure_does_not_attach_to_handled_error() -> None:
    harness = SyncSimulationHarness(config("a"))
    try:
        raise LookupError("already handled by caller")
    except LookupError as handled:
        with (
            patch.object(harness, "_join_worker", side_effect=OSError("join")),
            pytest.raises(OSError, match="join"),
        ):
            harness.stop()
        assert not hasattr(handled, "__notes__")


@pytest.mark.parametrize("missing_scenario", [False, True])
async def test_cli_attempts_all_cleanup_without_overwriting_primary_error(
    tmp_path: Path, missing_scenario: bool
) -> None:
    source, trace = tmp_path / "sim.yaml", tmp_path / "session.jsonl"
    source.write_text("devices: []\n", encoding="utf-8")
    loop = asyncio.get_running_loop()
    with (
        patch.object(loop, "add_signal_handler") as add,
        patch.object(
            loop, "remove_signal_handler", side_effect=[OSError("detach"), True]
        ) as remove,
        patch("virtrig.cli.configure_logging"),
        patch("virtrig.cli.attach_event_logger") as logger,
        patch("virtrig.cli._finish_recording", wraps=_finish_recording) as finish,
        pytest.raises(KeyError if missing_scenario else OSError) as error,
    ):
        await _run_engine_async(
            str(source),
            scenario_name="missing" if missing_scenario else None,
            seed=None,
            log_level="INFO",
            json_logs=False,
            duration=0,
            exit_after_scenario=False,
            record_path=str(trace),
        )
    assert remove.call_count == add.call_count == 2
    logger.return_value.assert_called_once_with()
    finish.assert_called_once()
    assert trace.is_file() and finish.call_args.args[0]._file is None
    if missing_scenario:
        assert "detach" in str(error.value.__notes__)
    else:
        assert str(error.value) == "detach"


def test_sync_early_worker_failure_does_not_wait_or_leak() -> None:
    harness = SyncSimulationHarness(config("a"))
    with (
        patch("asyncio.new_event_loop", side_effect=RuntimeError("no loop")),
        pytest.raises(RuntimeError, match="no loop"),
    ):
        harness.start()
    assert harness._thread is None and harness._loop is None
    with (
        patch.object(threading.Thread, "start", side_effect=RuntimeError("cannot spawn")),
        pytest.raises(RuntimeError, match="cannot spawn"),
    ):
        harness.start()
    assert harness._thread is None and harness._loop is None
    with harness:
        assert harness.get_address("a")[1] > 0
    assert harness._thread is None and harness._loop is None


def test_sync_harness_joins_after_stop_error(monkeypatch: pytest.MonkeyPatch) -> None:
    harness = SyncSimulationHarness(config("a"))
    with pytest.raises(ValueError, match="application") as error, harness:
        worker = harness._thread
        monkeypatch.setattr(
            harness._harness.engine.devices.get("a").protocol,
            "on_stop",
            AsyncMock(side_effect=OSError("cleanup failed")),
        )
        raise ValueError("application")
    assert "cleanup failed" in str(error.value.__notes__)
    assert worker is not None and not worker.is_alive()
    assert harness._thread is None and harness._loop is None
    harness.stop()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX pseudo-terminal")
async def test_pty_link_provenance_and_registration_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "external"
    link = tmp_path / "alias"
    link.symlink_to(target)
    cfg = config("pt")
    cfg.devices[0].transport = TransportConfig(type="pty", options={"symlink": str(link)})
    engine = SimulationEngine(cfg)
    with pytest.raises(FileExistsError):
        await engine.start()
    assert link.readlink() == target
    link.unlink()
    with monkeypatch.context() as m:

        def cancel(*_args: Any) -> None:
            raise asyncio.CancelledError

        m.setattr(asyncio.get_running_loop(), "add_reader", cancel)
        with pytest.raises(asyncio.CancelledError):
            await engine.start()
    assert not link.is_symlink()
    async with engine:
        assert link.is_symlink()
        link.unlink()
        link.symlink_to(target)
    assert link.readlink() == target


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX pseudo-terminal")
@pytest.mark.parametrize("mode", ["serial", "pty"])
async def test_background_session_failure_releases_only_owned_descriptors(
    mode: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pty

    master, slave = pty.openpty()
    serial = os.ttyname(slave)
    link = tmp_path / "owned"
    options = {"port": serial} if mode == "serial" else {"symlink": str(link)}
    cfg = config("a", "b")
    cfg.devices[1].transport = TransportConfig(type=mode, options=options)
    engine = SimulationEngine(cfg)
    transport = engine.devices.get("b").transport
    captured: list[int] = []

    def interrupt() -> None:
        captured.extend(
            getattr(transport, field)
            for field in (["_fd"] if mode == "serial" else ["_master_fd", "_slave_fd"])
        )
        raise asyncio.CancelledError

    try:
        with monkeypatch.context() as m:
            m.setattr(transport, "_spawn_session", interrupt)
            with pytest.raises(asyncio.CancelledError):
                await engine.start()
        assert captured
        for fd in captured:
            with pytest.raises(OSError):
                os.fstat(fd)
        assert os.ttyname(slave) == serial and os.fstat(master)
        assert not link.is_symlink() and engine.devices.get("a").address is None
        async with engine:
            assert engine.is_running
        assert not link.is_symlink()
    finally:
        os.close(master)
        os.close(slave)


async def test_cancel_at_success_handoff() -> None:
    """A cancelled __aenter__ never transfers resource ownership to a caller."""
    engine = SimulationEngine(config("a"))
    addresses: list[TransportAddress] = []

    def cancel_on_commit(event: Event) -> None:
        if event.kind == "engine.started":
            addresses.append(engine.get_address("a"))
            start.cancel()

    engine.events.subscribe(cancel_on_commit)
    start = asyncio.create_task(engine.start())
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(start, 3)
    assert not engine.is_running and len(addresses) == 1
    assert_released(addresses)


async def test_cancelled_shutdown_keeps_failure_note(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = SimulationEngine(config("a"))
    barrier = Barrier()

    async def fail(_state: Any) -> None:
        await barrier.pause()
        raise OSError("secondary close error")

    await engine.start()
    monkeypatch.setattr(engine.devices.get("a").protocol, "on_stop", fail)
    task = asyncio.create_task(engine.stop())
    await barrier.wait()
    task.cancel()
    barrier.release.set()
    with pytest.raises(asyncio.CancelledError) as error:
        await task
    assert "secondary close error" in str(error.value.__notes__)
    monkeypatch.undo()
    await engine.stop()


async def test_cancel_before_start_child_runs_closes_recorder(tmp_path: Path) -> None:
    engine = SimulationEngine(config("a"))
    rec = TrafficRecorder(engine.events, tmp_path / "session.jsonl").start()
    task = asyncio.create_task(engine.start())
    asyncio.get_running_loop().call_soon(task.cancel)
    with pytest.raises(asyncio.CancelledError):
        await task
    assert rec._file is None and not engine.events._subscribers
    assert not engine.is_running and engine.devices.get("a").address is None


@pytest.mark.parametrize("queued", [False, True])
async def test_cancelled_handoff_preserves_previously_running_listener(queued: bool) -> None:
    engine = SimulationEngine(config("prior", "new"))
    address = await engine.lifecycle.start_device("prior")
    fresh: list[TransportAddress] = []

    def interrupt(event: Event) -> None:
        if event.kind == "engine.started":
            fresh.append(engine.get_address("new"))
            if queued:
                # Interrupt after allocation has returned but before the owner resumes.
                asyncio.get_running_loop().call_soon(owner.cancel)
            else:
                owner.cancel()

    engine.events.subscribe(interrupt)
    try:
        owner = asyncio.create_task(engine.start())
        other = asyncio.create_task(engine.start())
        for result in await asyncio.gather(owner, other, return_exceptions=True):
            assert isinstance(result, asyncio.CancelledError)
        assert engine.get_address("prior") == address
        assert not engine.is_running and len(fresh) == 1
        assert_released(fresh)
        _, writer = await asyncio.open_connection(*address.as_tuple())
        writer.close()
        await writer.wait_closed()
    finally:
        await engine.stop()


async def test_repeat_start_acquires_late_device_without_replacing_session() -> None:
    async with SimulationEngine(config("a")) as engine:
        address = engine.get_address("a")
        late = engine.add_device(config("late").devices[0])
        with patch.object(late.protocol, "on_start", side_effect=OSError), pytest.raises(OSError):
            await engine.start()
        assert engine.is_running and engine.get_address("a") == address
        assert not late.needs_cleanup
        addresses = await engine.start()
        assert addresses["a"] == address and late.is_running
        assert len(engine.events.history(kind="engine.started")) == 1
    assert_released(list(addresses.values()))


async def test_stop_all_cannot_join_its_current_callback() -> None:
    engine = SimulationEngine(config("a"))

    async def recurse(_state: object) -> None:
        await engine.lifecycle.stop_all()

    with (
        patch.object(engine.devices.get("a").protocol, "on_start", recurse),
        pytest.raises(RuntimeError, match="re-enter"),
    ):
        await asyncio.wait_for(engine.start(), timeout=3)
    assert not engine.is_running
    async with engine:
        assert engine.is_running


async def test_rejecting_task_factory_still_closes_recorder(tmp_path: Path) -> None:
    engine = SimulationEngine(config("a"))
    recorder = TrafficRecorder(engine.events, tmp_path / "trace.jsonl").start()
    # Reuse the same exception, as a failing scheduler may do on every attempt.
    error = RuntimeError("reject task")
    with patch("asyncio.create_task", side_effect=error), pytest.raises(RuntimeError) as caught:
        await engine.start()
    assert caught.value is error
    assert len(error.__notes__) == 1
    assert recorder._file is None and not engine.events._subscribers
    async with engine:
        assert engine.is_running


def test_sync_thread_started_before_start_raises() -> None:
    harness = SyncSimulationHarness(config("a"))
    started: list[threading.Thread] = []
    original = threading.Thread.start

    def interrupt(thread: threading.Thread) -> None:
        original(thread)
        started.append(thread)
        raise RuntimeError("after thread start")

    with (
        patch.object(threading.Thread, "start", interrupt),
        pytest.raises(RuntimeError, match="after thread"),
    ):
        harness.start()
    assert started and not any(t.is_alive() for t in started)
    assert harness._thread is None and harness._loop is None
    with harness:
        assert harness.get_address("a")[1] > 0


async def test_direct_bus_close_finalizes_detached_recorder_on_cancel(tmp_path: Path) -> None:
    bus, entered, draining = EventBus(), asyncio.Event(), Barrier()
    recorder = TrafficRecorder(bus, tmp_path / "direct.jsonl").start()
    handle = recorder._file

    async def subscriber(event: Event) -> None:
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            await draining.pause()

    bus.subscribe(subscriber)
    bus.emit("engine.started")
    await asyncio.wait_for(entered.wait(), 3)
    closing = asyncio.create_task(bus.close())
    await draining.wait()
    closing.cancel()
    draining.release.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(closing, 3)
    assert handle is not None and handle.closed and recorder._file is None
    assert not bus.pending_subscriber_tasks and not bus._subscribers


@pytest.mark.parametrize("failure", [ValueError, OSError])
async def test_connection_teardown_preserves_protocol_exception(failure: type[Exception]) -> None:
    device = SimulationEngine(config("a")).devices.get("a")
    conn = AsyncMock(spec=ClientConnection)
    conn.peer_address = "test"
    conn.connection_id = "one"
    with (
        patch.object(device.protocol, "on_connect", side_effect=failure("primary")),
        patch.object(device.protocol, "on_disconnect", side_effect=RuntimeError("secondary")),
        pytest.raises(failure, match="primary") as error,
    ):
        await device._handle_connection(conn)
    conn.close.assert_awaited_once()
    assert "secondary" in str(error.value.__notes__)


@pytest.mark.parametrize("fail", [False, True])
async def test_stop_during_peer_disconnect(fail: bool) -> None:
    engine = SimulationEngine(config("a"))
    device = engine.devices.get("a")
    barrier = Barrier()
    disconnect = device.transport.disconnect_all
    calls: list[str] = []

    async def finalize(*_args: object) -> None:
        calls.append("entered")
        assert device.in_callback
        await barrier.pause()
        calls.append("released")
        if fail:
            raise OSError("disconnect finalizer")

    async def draining(*, abrupt: bool = True) -> int:
        # The transport has cancelled the handler after the peer's EOF.
        barrier.release.set()
        return await disconnect(abrupt=abrupt)

    with (
        patch.object(device.protocol, "on_disconnect", finalize),
        patch.object(device.transport, "disconnect_all", draining),
    ):
        try:
            await engine.start()
            address = engine.get_address("a")
            _, writer = await asyncio.open_connection(*address.as_tuple())
            writer.close()
            await writer.wait_closed()
            await barrier.wait()
            if fail:
                with pytest.raises(ExceptionGroup) as caught:
                    await asyncio.wait_for(engine.stop(), 3)
                assert "disconnect finalizer" in repr(caught.value)
            else:
                await asyncio.wait_for(engine.stop(), 3)
            assert calls == ["entered", "released"]
            assert_released([address])
        finally:
            barrier.release.set()
            await engine.stop()
    assert not device.needs_cleanup


async def test_stream_drains_retrieve_completed_and_interrupted_failures() -> None:
    device = SimulationEngine(config("a")).devices.get("a")

    async def finished() -> None:
        raise ValueError("finished")

    async def pending() -> None:
        try:
            await barrier.pause()
        finally:
            raise RuntimeError("interrupted")

    barrier = Barrier()
    for key in ("first", "second"):
        task = asyncio.create_task(finished())
        device._stream_tasks[key] = task
        await asyncio.wait([task])
    with pytest.raises(ValueError, match="finished"):
        await device._cancel_stream("first")
    device._stream_tasks["third"] = asyncio.create_task(pending())
    await barrier.wait()
    with (
        patch.object(device.transport, "disconnect_all", return_value=2) as disconnect,
        pytest.raises(ExceptionGroup) as errors,
    ):
        await device.disconnect_all()
    assert [str(e) for e in errors.value.exceptions] == ["finished", "interrupted"]
    disconnect.assert_awaited_once()
    assert not device._stream_tasks


async def test_tcp_disconnect_attempts_every_writer_after_failure() -> None:
    cfg = config("a")
    cfg.devices[0].protocol_options["default_response"] = "OK"
    async with SimulationEngine(cfg) as engine:
        transport = engine.devices.get("a").transport
        assert isinstance(transport, AsyncioTcpTransport)
        clients = []
        try:
            for _ in range(2):
                reader, writer = await asyncio.open_connection(*engine.get_address("a").as_tuple())
                clients.append(writer)
                writer.write(b"PING\n")
                await writer.drain()
                assert await asyncio.wait_for(reader.readline(), 3) == b"OK\n"
            first, second = transport._active_connections.values()
            original = first.close

            async def broken(*, abrupt: bool = False) -> None:
                await original(abrupt=abrupt)
                raise RuntimeError("first close")

            with (
                patch.object(first, "close", broken),
                pytest.raises(RuntimeError, match="first close"),
            ):
                await transport.disconnect_all()
            assert second.is_closing
        finally:
            for writer in clients:
                writer.close()
                await writer.wait_closed()


async def test_single_session_reports_both_close_and_handler_errors() -> None:
    conn = AsyncMock(spec=ClientConnection)
    conn.close.side_effect = OSError("descriptor")
    barrier = Barrier()

    async def session() -> None:
        try:
            await barrier.pause()
        finally:
            raise RuntimeError("handler")

    task = asyncio.create_task(session())
    await barrier.wait()
    with pytest.raises(ExceptionGroup) as caught:
        await close_session(task, conn, abrupt=True)
    assert [str(e) for e in caught.value.exceptions] == ["descriptor", "handler"]
    assert task.done()


async def test_engine_stop_joins_direct_event_close(tmp_path: Path) -> None:
    engine = SimulationEngine()
    bus, entered, joined = engine.events, asyncio.Event(), asyncio.Event()
    draining = Barrier()
    recorder = TrafficRecorder(bus, tmp_path / "overlap.jsonl").start()
    handle = recorder._file
    assert handle is not None

    async def hold(event: Event) -> None:
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            await bus.close()  # Reentrant subscriber cleanup must not join itself.
            await draining.pause()

    bus.subscribe(hold)
    await engine.start()
    await asyncio.wait_for(entered.wait(), 3)
    closing = asyncio.create_task(bus.close())
    await draining.wait()
    original = bus.close

    async def join_close() -> None:
        joined.set()
        await original()
        assert handle.closed

    with patch.object(bus, "close", join_close):
        stopping = asyncio.create_task(engine.stop())
        await asyncio.wait_for(joined.wait(), 3)
        draining.release.set()
        await asyncio.wait_for(asyncio.gather(closing, stopping), 3)
    assert not bus.pending_subscriber_tasks and recorder._file is None


async def test_interrupted_registration_leaves_active_session_intact() -> None:
    async with SimulationEngine(config("a")) as engine:
        prior = engine.get_address("a")

        def reject(device: Any) -> None:
            assert device.address is None and not device.needs_cleanup
            raise asyncio.CancelledError

        # Registration has no await. Inject an interruption at the synchronous handoff.
        with (
            patch.object(engine.devices, "register", reject),
            pytest.raises(asyncio.CancelledError),
        ):
            engine.add_device(config("new").devices[0])
        assert engine.devices.ids() == ["a"]
        assert engine.get_address("a") == prior
        engine.add_device(config("new").devices[0])
        addresses = await engine.start()
        assert addresses["a"] == prior and "new" in addresses
    assert_released(list(addresses.values()))


async def test_subscriber_schedule_error_releases_unscheduled_coroutine() -> None:
    bus = EventBus()

    async def subscriber() -> None:
        pytest.fail("Rejected subscriber must never run")

    pending = subscriber()
    bus.subscribe(lambda _event: pending)
    with (
        patch("asyncio.ensure_future", side_effect=ValueError("rejected")),
        pytest.raises(ValueError, match="rejected"),
    ):
        bus.emit("unavailable")
    assert (
        inspect.iscoroutine(pending) and inspect.getcoroutinestate(pending) == inspect.CORO_CLOSED
    )
    await bus.close()


async def test_shutdown_excludes_controls_until_the_last_subscriber_finishes() -> None:
    engine = SimulationEngine(config("a"))
    device = engine.devices.get("a")
    runner = engine.scenarios
    entered, closing = asyncio.Event(), Barrier()
    observed: list[str] = []

    async def subscriber(event: Event) -> None:
        if event.kind != "engine.started":
            return
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            # Device shutdown has finished. The session still owns the registry.
            try:
                await engine.lifecycle.start_device("a")
            except RuntimeError:
                observed.append("rejected")
            await closing.pause()

    engine.events.subscribe(subscriber)
    await engine.start()
    await asyncio.wait_for(entered.wait(), 3)
    first = engine.get_address("a")
    stop = asyncio.create_task(engine.stop())
    try:
        await closing.wait()
        assert observed == ["rejected"] and not device.needs_cleanup
        with pytest.raises(RuntimeError, match="transition"):
            await device.start()
        with pytest.raises(RuntimeError, match="transition"):
            await engine.lifecycle.start_all()
        with pytest.raises(RuntimeError, match="transition"):
            await engine.lifecycle.restart_device("a")
        with pytest.raises(RuntimeError, match="lifecycle"):
            engine.devices.unregister("a")
        with pytest.raises(RuntimeError, match="transition"):
            await runner.run(ScenarioConfig(name="late"))
    finally:
        closing.release.set()
        await asyncio.wait_for(stop, 3)
    assert not engine.is_running and device.address is None
    assert_released([first])
    # An explicit per-device start is supported again after stop returns.
    second = await engine.lifecycle.start_device("a")
    await engine.stop()
    assert_released([second])


async def test_start_reserves_devices_across_callbacks_and_other_tasks() -> None:
    engine = SimulationEngine(config("a", "b"))
    first, second = engine.devices.all()
    paused = Barrier()

    async def hook(_state: object) -> None:
        await paused.pause()
        # This call runs in the startup task but does not own the transaction.
        await first.stop()

    with patch.object(second.protocol, "on_start", hook):
        start = asyncio.create_task(engine.start())
        try:
            await paused.wait()
            address = engine.get_address("a")
            with pytest.raises(RuntimeError, match="transition"):
                await first.stop()
            assert first.is_running
        finally:
            paused.release.set()
        with pytest.raises(RuntimeError, match="transition"):
            await asyncio.wait_for(start, 3)
    assert not engine.is_running and not first.needs_cleanup and not second.needs_cleanup
    assert_released([address])
    async with engine:
        assert first.is_running and second.is_running


async def test_failed_start_blocks_reacquisition_during_recorder_cleanup() -> None:
    engine = SimulationEngine(config("a"))
    device = engine.devices.get("a")
    closing = Barrier()
    with (
        patch.object(device.protocol, "on_start", side_effect=OSError("failed protocol")),
        patch.object(engine.events, "close", closing.pause),
    ):
        start = asyncio.create_task(engine.start())
        try:
            await closing.wait()
            assert not device.needs_cleanup
            with pytest.raises(RuntimeError, match="transition"):
                await engine.lifecycle.start_device("a")
            with pytest.raises(RuntimeError, match="transition"):
                await device.start()
        finally:
            closing.release.set()
        with pytest.raises(OSError, match="failed protocol"):
            await asyncio.wait_for(start, 3)
    async with engine:
        assert device.is_running


async def test_registered_device_has_one_controller_until_detached() -> None:
    first = SimulationEngine(config("a"))
    second = SimulationEngine()
    device = first.devices.get("a")
    with pytest.raises(ValueError, match="already belongs"):
        second.devices.register(device)
    assert first.devices.unregister("a") is device
    # Its configured services stay attached to the device. Return it to its
    # original registry after checking that removal releases the reservation.
    second.devices.register(device)
    assert second.devices.unregister("a") is device
    first.devices.register(device)
    async with first:
        address = first.get_address("a")
        assert device.is_running
    assert_released([address])
