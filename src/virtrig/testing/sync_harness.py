"""Synchronous wrapper around SimulationHarness for plain sync scripts and pytest tests."""

from __future__ import annotations

import asyncio
import sys
import threading
from collections.abc import Coroutine
from concurrent.futures import Future
from pathlib import Path
from types import TracebackType
from typing import Any, TypeVar

from virtrig._cleanup import preserve_error
from virtrig.config import EngineConfig, FaultRuleConfig, ScenarioConfig
from virtrig.events import Event
from virtrig.registry import ComponentRegistry
from virtrig.scenarios import ScenarioExecutionReport
from virtrig.testing.harness import SimulationHarness

_T = TypeVar("_T")


class SyncSimulationHarness:
    """Runs a ``SimulationHarness`` on a dedicated background asyncio thread.

    Enables synchronous Python applications and plain ``pytest`` test suites
    (without ``pytest-asyncio``) to start virtual devices, inject faults, and
    guarantee clean socket/thread teardown via a ``with`` block.
    """

    def __init__(
        self,
        config: EngineConfig | str | Path,
        *,
        registry: ComponentRegistry | None = None,
        ephemeral_ports: bool = True,
    ) -> None:
        self._harness = SimulationHarness(
            config,
            registry=registry,
            ephemeral_ports=ephemeral_ports,
        )
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._started = False
        self._transition = threading.RLock()
        self._worker_error: BaseException | None = None

    def _run_coro(self, coro: Coroutine[Any, Any, _T], *, timeout: float = 10.0) -> _T:
        loop = self._loop
        try:
            if loop is None or not loop.is_running():
                raise RuntimeError("SyncSimulationHarness has not been started")
            if threading.current_thread() is self._thread:
                raise RuntimeError("Cannot block the simulation worker on its own event loop")
            future = asyncio.run_coroutine_threadsafe(coro, loop)
        except BaseException:
            coro.close()
            raise
        try:
            return future.result(timeout=timeout)
        except BaseException:
            future.cancel()
            raise

    def _loop_runner(self, ready: Future[asyncio.AbstractEventLoop]) -> None:
        try:
            # Runner also finalizes pending tasks, async generators and executor threads.
            with asyncio.Runner(loop_factory=asyncio.new_event_loop) as runner:
                loop = runner.get_loop()

                def signal_ready() -> None:
                    if ready.set_running_or_notify_cancel():
                        ready.set_result(loop)
                    else:
                        loop.stop()

                loop.call_soon(signal_ready)
                loop.run_forever()
        except BaseException as exc:
            if not ready.done():
                ready.set_exception(exc)
            else:
                self._worker_error = exc

    def start(self) -> SyncSimulationHarness:
        if threading.current_thread() is self._thread:
            raise RuntimeError("Cannot start the sync harness from its own worker")
        with self._transition:
            if self._started:
                return self
            if self._thread is not None:
                raise RuntimeError("Previous simulation worker requires cleanup")
            ready: Future[asyncio.AbstractEventLoop] = Future()
            thread = threading.Thread(
                target=self._loop_runner,
                args=(ready,),
                name="virtrig-sync-harness",
                daemon=True,
            )
            self._thread = thread
            try:
                thread.start()
                self._loop = ready.result(timeout=5.0)
                self._run_coro(self._harness.start())
                self._started = True
            except BaseException as exc:
                if not ready.cancel() and self._loop is None and ready.exception() is None:
                    self._loop = ready.result()
                with preserve_error(exc):
                    self.stop()
                raise
            return self

    def stop(self) -> None:
        if threading.current_thread() is self._thread:
            raise RuntimeError("Cannot stop the sync harness from its own worker")
        with self._transition:
            loop = self._loop
            self._started = False
            try:
                if loop is not None and loop.is_running():
                    self._run_coro(self._harness.stop())
            finally:
                with preserve_error(sys.exception()):
                    self._join_worker()

    def _join_worker(self) -> None:
        loop = self._loop
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)
        if self._thread is not None and self._thread.ident is not None:
            self._thread.join(timeout=5.0)
            if self._thread.is_alive():
                raise TimeoutError("Simulation worker did not stop. Retry stop before restarting.")
        self._thread = None
        self._loop = None
        error, self._worker_error = self._worker_error, None
        if error is not None:
            raise error

    def get_address(self, device_id: str) -> tuple[str, int]:
        return self._harness.get_address(device_id)

    def get_state(self, device_id: str) -> dict[str, Any]:
        if self._started and self._loop is not None:

            async def _read() -> dict[str, Any]:
                return self._harness.get_state(device_id)

            return self._run_coro(_read())
        return self._harness.get_state(device_id)

    def set_state(self, device_id: str, values: dict[str, Any]) -> None:
        async def _apply() -> None:
            self._harness.set_state(device_id, values)

        self._run_coro(_apply())

    def inject_fault(self, rule: FaultRuleConfig) -> None:
        self._run_coro(self._harness.inject_fault(rule))

    def remove_fault(self, fault_id: str) -> bool:
        return self._run_coro(self._harness.remove_fault(fault_id))

    def clear_faults(self, *, device_id: str | None = None) -> int:
        return self._run_coro(self._harness.clear_faults(device_id=device_id))

    def set_available(self, device_id: str, available: bool) -> None:
        self._run_coro(self._harness.set_available(device_id, available))

    def set_refusing_connections(self, device_id: str, refusing: bool) -> None:
        self._run_coro(self._harness.set_refusing_connections(device_id, refusing))

    def disconnect_clients(self, device_id: str | None = None) -> int:
        return self._run_coro(self._harness.disconnect_clients(device_id))

    def run_scenario(self, scenario: str | ScenarioConfig) -> ScenarioExecutionReport:
        return self._run_coro(self._harness.run_scenario(scenario))

    def events(self, *, kind: str | None = None, device_id: str | None = None) -> list[Event]:
        if self._started and self._loop is not None:

            async def _read_events() -> list[Event]:
                return self._harness.events(kind=kind, device_id=device_id)

            return self._run_coro(_read_events())
        return self._harness.events(kind=kind, device_id=device_id)

    def assert_fault_triggered(self, fault_id: str, *, min_times: int = 1) -> None:
        if self._started and self._loop is not None:

            async def _check() -> None:
                self._harness.assert_fault_triggered(fault_id, min_times=min_times)

            self._run_coro(_check())
            return
        self._harness.assert_fault_triggered(fault_id, min_times=min_times)

    def assert_event_occurred(
        self,
        kind: str,
        *,
        device_id: str | None = None,
        min_count: int = 1,
    ) -> list[Event]:
        if self._started and self._loop is not None:

            async def _check_events() -> list[Event]:
                return self._harness.assert_event_occurred(
                    kind,
                    device_id=device_id,
                    min_count=min_count,
                )

            return self._run_coro(_check_events())
        return self._harness.assert_event_occurred(
            kind,
            device_id=device_id,
            min_count=min_count,
        )

    def __enter__(self) -> SyncSimulationHarness:
        return self.start()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        with preserve_error(exc_val):
            self.stop()
