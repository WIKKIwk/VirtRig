"""Integration Testing SDK for writing deterministic real-network hardware tests."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import Any

from virtrig.clock import Clock
from virtrig.config import EngineConfig, FaultRuleConfig, ScenarioConfig
from virtrig.engine import SimulationEngine
from virtrig.events import Event
from virtrig.registry import ComponentRegistry
from virtrig.scenarios import ScenarioExecutionReport


class SimulationHarness:
    """Async test harness managing SimulationEngine lifecycle, faults, and assertions."""

    def __init__(
        self,
        config: EngineConfig | str | Path,
        *,
        registry: ComponentRegistry | None = None,
        clock: Clock | None = None,
        ephemeral_ports: bool = False,
    ) -> None:
        if isinstance(config, (str, Path)):
            loaded = EngineConfig.from_file(config)
        else:
            loaded = config.model_copy(deep=True)

        if ephemeral_ports:
            for dev in loaded.devices:
                if dev.transport.type == "tcp":
                    dev.transport.port = 0

        self.engine = SimulationEngine(loaded, registry=registry, clock=clock)

    async def start(self) -> SimulationHarness:
        await self.engine.start()
        return self

    async def stop(self) -> None:
        await self.engine.stop()

    def get_address(self, device_id: str) -> tuple[str, int]:
        """Return the bound ``(host, port)`` tuple for ``device_id``."""
        return self.engine.get_address(device_id).as_tuple()

    def get_state(self, device_id: str) -> dict[str, Any]:
        """Return a snapshot of the device's current state."""
        return self.engine.devices.get(device_id).state.snapshot()

    def set_state(self, device_id: str, values: dict[str, Any]) -> None:
        """Update device state directly from test code."""
        self.engine.devices.get(device_id).state.update(values, source="test")

    async def inject_fault(self, rule: FaultRuleConfig) -> None:
        await self.engine.inject_fault(rule)

    async def remove_fault(self, fault_id: str) -> bool:
        return await self.engine.remove_fault(fault_id)

    async def clear_faults(self, *, device_id: str | None = None) -> int:
        return await self.engine.clear_faults(device_id=device_id)

    async def set_available(self, device_id: str, available: bool) -> None:
        await self.engine.lifecycle.set_available(device_id, available)

    async def set_refusing_connections(self, device_id: str, refusing: bool) -> None:
        await self.engine.lifecycle.set_refusing_connections(device_id, refusing)

    async def disconnect_clients(self, device_id: str | None = None) -> int:
        return await self.engine.lifecycle.disconnect_clients(device_id, abrupt=True)

    async def run_scenario(self, scenario: str | ScenarioConfig) -> ScenarioExecutionReport:
        return await self.engine.run_scenario(scenario)

    def events(self, *, kind: str | None = None, device_id: str | None = None) -> list[Event]:
        return self.engine.events.history(kind=kind, device_id=device_id)

    async def wait_for_event(
        self,
        kind: str,
        *,
        device_id: str | None = None,
        predicate: Callable[[Event], bool] | None = None,
        timeout: float = 5.0,  # noqa: ASYNC109
        include_history: bool = True,
    ) -> Event:
        def _match(ev: Event) -> bool:
            if ev.kind != kind:
                return False
            if device_id is not None and ev.device_id != device_id:
                return False
            return predicate(ev) if predicate is not None else True

        return await self.engine.events.wait_for(
            _match,
            timeout=timeout,
            include_history=include_history,
        )

    def assert_fault_triggered(self, fault_id: str, *, min_times: int = 1) -> None:
        """Assert that ``fault_id`` triggered at least ``min_times``."""
        count = self.engine.faults.trigger_count(fault_id)
        if count < min_times:
            raise AssertionError(
                f"Expected fault {fault_id!r} to trigger >= {min_times} time(s), "
                f"but triggered {count} time(s)."
            )

    def assert_event_occurred(
        self,
        kind: str,
        *,
        device_id: str | None = None,
        min_count: int = 1,
    ) -> list[Event]:
        """Assert that at least ``min_count`` events of ``kind`` occurred."""
        matched = self.events(kind=kind, device_id=device_id)
        if len(matched) < min_count:
            raise AssertionError(
                f"Expected >= {min_count} event(s) of kind {kind!r} "
                f"(device_id={device_id!r}), found {len(matched)}."
            )
        return matched

    async def __aenter__(self) -> SimulationHarness:
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.engine.__aexit__(exc_type, exc_val, exc_tb)
