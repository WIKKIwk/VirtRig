"""Resource ownership checks for sessions, inspector connections and IPP children."""

from __future__ import annotations

import asyncio
import gc
import importlib.util
import socket
import subprocess
import sys
import threading
import weakref
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from virtrig import DeviceConfig, EngineConfig, SimulationEngine, TransportConfig
from virtrig.config import ScenarioConfig
from virtrig.printing import (
    IppPrinterConfig,
    IppProviderInfo,
    MediaConfig,
    PrintJob,
    PrintJobInspectorServer,
    PrintJobStore,
    SecurityLimits,
    VirtualIppPrinter,
    detect_ippeveprinter,
    get_printer_store,
)
from virtrig.printing.inspector import _InspectorHTTPServer


def job(name: str, size: int) -> PrintJob:
    return PrintJob(name, "shared", "zpl", "test", MediaConfig.preset("50x70"), bytes(size))


def test_retention_limit_includes_the_last_job() -> None:
    limit = 1024 * 1024
    store = PrintJobStore(SecurityLimits(max_store_bytes=limit))
    store.add(job("fits", limit))
    store.add(job("over", limit + 1))
    assert store.total_bytes == limit
    assert store.rejected_count == 1 and store.evicted_count == 0
    assert store.get("over") is None and store.get("fits") is not None
    store.add(job("last", 1))
    assert store.total_bytes == 1 and store.evicted_count == 1


@pytest.mark.skipif(importlib.util.find_spec("PIL") is None, reason="requires printing extra")
async def test_lookup_only_returns_a_unique_active_owner() -> None:
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="shared", protocol="zpl_printer", transport=TransportConfig(type="tcp", port=0)
            )
        ]
    )
    first, second = SimulationEngine(cfg), SimulationEngine(cfg)
    assert get_printer_store("shared") is None
    async with first:
        saved = get_printer_store("shared")
        assert saved is not None
        saved.add(job("kept", 20))
        with (
            patch.object(second.devices.get("shared").transport, "start", side_effect=OSError),
            pytest.raises(OSError),
        ):
            await second.start()
        assert get_printer_store("shared") is saved
        async with second:
            assert get_printer_store("shared") is None
        assert get_printer_store("shared") is saved
    assert get_printer_store("shared") is None
    assert saved.get("kept") is not None


@pytest.mark.skipif(
    importlib.util.find_spec("PIL") is None or sys.implementation.name != "cpython",
    reason="requires printing and CPython reference counting",
)
def test_discarded_session_releases_store_before_cyclic_collection() -> None:
    async def use() -> tuple[
        weakref.ReferenceType[SimulationEngine], weakref.ReferenceType[PrintJobStore]
    ]:
        device = DeviceConfig(
            id="unused", protocol="zpl_printer", transport=TransportConfig(type="tcp", port=0)
        )
        engine = SimulationEngine(EngineConfig(devices=[device]))
        async with engine:
            store = get_printer_store("unused")
            assert store is not None
            runner = engine.scenarios
            assert runner is engine.scenarios
            await runner.run(ScenarioConfig(name="idle"))
        return weakref.ref(engine), weakref.ref(store)

    enabled = gc.isenabled()
    gc.disable()
    try:
        owner_ref, store_ref = asyncio.run(use())
        assert owner_ref() is None and store_ref() is None
    finally:
        if enabled:
            gc.enable()


def test_inspector_closes_incomplete_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    accepted = threading.Event()
    workers: list[threading.Thread] = []
    original = _InspectorHTTPServer.process_request_thread

    def handle(server: _InspectorHTTPServer, *args: Any) -> None:
        workers.append(threading.current_thread())
        accepted.set()
        original(server, *args)

    monkeypatch.setattr(_InspectorHTTPServer, "process_request_thread", handle)
    server = PrintJobInspectorServer(PrintJobStore())
    with server:
        port = server.port
        assert server.start().port == port
        with socket.create_connection(("127.0.0.1", port), timeout=3) as client:
            client.sendall(b"GET / HTTP/1.1\r\n")
            assert accepted.wait(3)
            server.stop()
            assert all(not worker.is_alive() for worker in workers)
    with server:
        assert server.port > 0


def test_inspector_start_failure_returns_port() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    inspector = PrintJobInspectorServer(PrintJobStore(), port=port)
    with (
        patch.object(threading.Thread, "start", side_effect=RuntimeError),
        pytest.raises(RuntimeError),
    ):
        inspector.start()
    with inspector:
        assert inspector.port == port


def simulated_ipp() -> VirtualIppPrinter:
    printer = VirtualIppPrinter()
    printer._provider = IppProviderInfo(True, sys.executable, None, None, sys.platform)
    return printer


def test_ipp_popen_failure_releases_log_and_spool() -> None:
    printer = simulated_ipp()
    with (
        patch("subprocess.Popen", side_effect=OSError("spawn")),
        pytest.raises(OSError, match="spawn"),
    ):
        printer.start()
    assert printer._tmpdir is None and printer._log_fh is None and printer._proc is None
    printer.stop()


@pytest.mark.parametrize("phase", ["child", "worker"])
def test_ipp_interrupted_start_reaps_real_child(
    phase: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    printer = simulated_ipp()
    children: list[subprocess.Popen[str]] = []
    paths: list[Path] = []

    def spawn(**_kwargs: Any) -> None:
        assert printer._tmpdir is not None
        paths.append(Path(printer._tmpdir.name))
        # Hold the child at a pipe read without a time-dependent startup delay.
        child = subprocess.Popen(
            [sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE, text=True
        )
        children.append(child)
        printer._proc = child
        if phase == "child":
            raise asyncio.CancelledError

    monkeypatch.setattr(printer, "_spawn_ippeveprinter", spawn)
    try:
        with (
            patch.object(threading.Thread, "start", side_effect=asyncio.CancelledError),
            pytest.raises(asyncio.CancelledError),
        ):
            printer.start()
        assert len(children) == 1 and children[0].returncode is not None
        assert not paths[0].exists()
        assert printer._ingest_thread is None
        assert printer._tmpdir is None and printer._proc is None
    finally:
        printer.stop()
        for child in children:
            if child.stdin:
                child.stdin.close()
            if child.poll() is None:
                child.kill()
                child.wait(timeout=3)


def test_ipp_keeps_foreign_listener() -> None:
    with socket.socket() as owner:
        owner.bind(("127.0.0.1", 0))
        owner.listen(1)
        printer = VirtualIppPrinter(IppPrinterConfig(port=owner.getsockname()[1]))
        printer._provider = IppProviderInfo(True, sys.executable, None, None, sys.platform)
        with patch("subprocess.Popen") as popen, pytest.raises(OSError):
            printer.start()
        popen.assert_not_called()
        with socket.create_connection(owner.getsockname(), timeout=2):
            assert printer._tmpdir is None


@pytest.mark.skipif(not detect_ippeveprinter().available, reason="requires upstream ippeveprinter")
def test_live_ipp_restart_and_recovery_are_idempotent() -> None:
    printer = VirtualIppPrinter()
    with printer:
        before = printer._proc
        port = printer.port
        printer.start()
        printer.set_unavailable(False)
        assert before is not None and printer._proc is before
        printer.set_unavailable(True)
        assert before.returncode is not None
        printer.set_unavailable(False)
        after = printer._proc
        assert printer.port == port and after is not None and after is not before
        assert printer.is_running and printer._ingest_thread is not None
        worker = printer._ingest_thread
    assert after.returncode is not None and not worker.is_alive()
    printer.stop()
    with printer:
        assert printer.is_running
