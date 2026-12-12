"""Top-level headless SimulationEngine coordinating devices, faults, scenarios, and events."""

from __future__ import annotations

import asyncio
import weakref
from functools import partial
from pathlib import Path
from types import TracebackType

from virtrig._cleanup import close_all, finish_cleanup, preserve_error, spawn, start_cleanup
from virtrig.clock import Clock, SystemClock
from virtrig.config import DeviceConfig, EngineConfig, FaultRuleConfig, ScenarioConfig
from virtrig.devices.base import VirtualDevice
from virtrig.events import EventBus
from virtrig.faults import FaultInjectionEngine
from virtrig.lifecycle import DeviceLifecycleManager
from virtrig.registry import ComponentRegistry, DeviceRegistry
from virtrig.scenarios import ScenarioEngine, ScenarioExecutionReport
from virtrig.transport.base import TransportAddress


class SimulationEngine:
    """Headless orchestrator for multi-device virtual hardware simulations."""

    def __init__(
        self,
        config: EngineConfig | None = None,
        *,
        registry: ComponentRegistry | None = None,
        clock: Clock | None = None,
    ) -> None:
        self.config = config or EngineConfig()
        self.clock: Clock = clock or SystemClock()
        self.events = EventBus(clock=self.clock)
        self.components = registry or ComponentRegistry.with_defaults()
        self.faults = FaultInjectionEngine(
            seed=self.config.seed,
            clock=self.clock,
            event_bus=self.events,
        )
        self.devices = DeviceRegistry()
        self.lifecycle = DeviceLifecycleManager(self.devices)
        self._scenarios: weakref.ReferenceType[ScenarioEngine] | None = None
        self._scenarios_by_name: dict[str, ScenarioConfig] = {
            s.name: s for s in self.config.scenarios
        }
        self._started = False
        self._starting: asyncio.Future[dict[str, TransportAddress]] | None = None
        self._startup_task: asyncio.Task[dict[str, TransportAddress]] | None = None
        self._stopping: asyncio.Task[None] | None = None

        for device_cfg in self.config.devices:
            self.add_device(device_cfg)

        for fault_cfg in self.config.faults:
            self.faults.add_rule(fault_cfg)

    @property
    def scenarios(self) -> ScenarioEngine:
        """Share the runner across active runs without keeping idle devices in a cycle."""
        runner = self._scenarios() if self._scenarios is not None else None
        if runner is None:
            # A running scenario or a caller retaining the runner keeps its engine
            # alive. In the other direction a strong reference retains every store
            # (including its native lock) until a cyclic GC pass.
            runner = ScenarioEngine(engine=self, clock=self.clock, event_bus=self.events)
            self._scenarios = weakref.ref(runner)
        return runner

    @classmethod
    def from_file(
        cls,
        path: str | Path,
        *,
        registry: ComponentRegistry | None = None,
        clock: Clock | None = None,
    ) -> SimulationEngine:
        """Instantiate a SimulationEngine directly from a YAML or JSON file."""
        return cls(EngineConfig.from_file(path), registry=registry, clock=clock)

    @property
    def is_running(self) -> bool:
        return self._started

    def add_device(self, config: DeviceConfig) -> VirtualDevice:
        """Build and register a virtual device from ``DeviceConfig``."""
        self._check_stable()
        self.devices.check_mutable()
        device = self.components.build_device(
            config,
            faults=self.faults,
            clock=self.clock,
            event_bus=self.events,
        )
        self.devices.register(device)
        return device

    def _check_stable(self) -> None:
        if self._starting is not None or self._stopping is not None:
            raise RuntimeError("Engine lifecycle transition in progress")

    def _check_caller(self) -> None:
        if (
            self.lifecycle.in_control
            or self.events.in_subscriber
            or any(d.in_callback for d in self.devices.all())
        ):
            raise RuntimeError("Engine lifecycle calls from its own callbacks are unsupported")

    async def start(self) -> dict[str, TransportAddress]:
        """Share a single start. Only the initiating caller owns its cancellation."""
        self._check_caller()
        if self._stopping is not None:
            raise RuntimeError("Cannot start while the engine is stopping")
        if self._starting is not None:
            return dict(await asyncio.shield(self._starting))
        with self.devices._access.transition():
            return await self._start_once()

    async def _start_once(self) -> dict[str, TransportAddress]:
        session_active = self._started
        prior = frozenset(d for d in self.devices.all() if d.is_running)
        if session_active and len(prior) == len(self.devices):
            return {d.device_id: self.get_address(d.device_id) for d in self.devices.all()}

        initialized = False

        async def initialize() -> None:
            nonlocal initialized
            await self._sync_lifecycle_faults()
            if not session_active:
                self._started = True
                try:
                    self.events.emit(
                        "engine.started",
                        data={"devices": {d.device_id: str(d.address) for d in self.devices.all()}},
                    )
                except BaseException:
                    self._started = False
                    raise
            initialized = True

        # The allocation task may finish just before the initiating caller is
        # cancelled. Publish the result to joiners only after that handoff.
        self._starting = asyncio.get_running_loop().create_future()
        try:
            self._startup_task = spawn(
                self.lifecycle.start_all(initialize=initialize, _engine=True)
            )
            addresses = await self._startup_task
        except BaseException as exc:
            # A cancellation can arrive between the child committing and the
            # caller accepting its result. Only unwind this call's acquisitions.
            if initialized:
                self._started = session_active
                with preserve_error(exc):
                    await finish_cleanup(self.lifecycle.stop_all(exclude=prior, _engine=True))
            if not session_active:
                with preserve_error(exc):
                    if initialized:
                        self.events.emit("engine.stopped")
                with preserve_error(exc):
                    await finish_cleanup(self.events.close())
            if isinstance(exc, asyncio.CancelledError):
                self._starting.cancel()
            else:
                self._starting.set_exception(exc)
                # The initiator observes the error even if all joiners left.
                self._starting.exception()
            raise
        else:
            self._starting.set_result(dict(addresses))
            return addresses
        finally:
            self._startup_task = None
            self._starting = None

    async def stop(self) -> None:
        """Join one shutdown, waiting for rollback even if the caller is cancelled."""
        self._check_caller()
        # Device control stays reserved through scenario and event finalizers.
        with self.devices._access.transition():
            if self._stopping is None:
                self._stopping = await start_cleanup(self._stop_once())
            task = self._stopping
            try:
                await finish_cleanup(task)
            finally:
                if self._stopping is task:
                    self._stopping = None

    async def _stop_once(self) -> None:
        if self._starting is not None:
            if self._startup_task is not None:
                self._startup_task.cancel()
            await asyncio.gather(self._starting, return_exceptions=True)
        was_running, self._started = self._started, False

        async def close_events() -> None:
            try:
                if was_running:
                    self.events.emit("engine.stopped")
            finally:
                await self.events.close()

        await close_all(
            self.scenarios.stop, partial(self.lifecycle.stop_all, _engine=True), close_events
        )

    async def inject_fault(self, rule: FaultRuleConfig) -> None:
        """Add or replace a fault rule and apply immediate lifecycle faults if needed."""
        self._check_stable()
        async with self.lifecycle.control():
            self.faults.add_rule(rule)
            if rule.enabled and rule.kind == "unavailable":
                targets = self._target_devices(rule.device_id)
                for dev in targets:
                    await dev.set_available(False, disconnect_existing=True)
                    self.faults.record_lifecycle_trigger(rule, device_id=dev.device_id)
            elif rule.enabled and rule.kind == "connection_refused":
                targets = self._target_devices(rule.device_id)
                for dev in targets:
                    await dev.set_refusing_connections(True)
                    self.faults.record_lifecycle_trigger(rule, device_id=dev.device_id)

    async def remove_fault(self, fault_id: str) -> bool:
        """Remove a fault rule and restore availability/listener if no blocking rule remains."""
        self._check_stable()
        async with self.lifecycle.control():
            removed = self.faults.remove_rule(fault_id)
            if removed:
                await self._sync_lifecycle_faults(restore_cleared=True)
            return removed

    async def clear_faults(self, *, device_id: str | None = None) -> int:
        """Clear fault rules and restore availability/listener for affected devices."""
        self._check_stable()
        async with self.lifecycle.control():
            count = self.faults.clear_rules(device_id=device_id)
            await self._sync_lifecycle_faults(restore_cleared=True, target_device_id=device_id)
            return count

    async def run_scenario(self, scenario: str | ScenarioConfig) -> ScenarioExecutionReport:
        """Execute a named scenario from config or an explicit ``ScenarioConfig``."""
        self._check_stable()
        if isinstance(scenario, str):
            if scenario not in self._scenarios_by_name:
                known = ", ".join(sorted(self._scenarios_by_name)) or "(none)"
                raise KeyError(f"Unknown scenario {scenario!r}. Configured scenarios: {known}")
            cfg = self._scenarios_by_name[scenario]
        else:
            cfg = scenario
        return await self.scenarios.run(cfg)

    def get_address(self, device_id: str) -> TransportAddress:
        return self.lifecycle.get_address(device_id)

    def _target_devices(self, device_id: str | None) -> list[VirtualDevice]:
        if device_id is not None:
            return [self.devices.get(device_id)]
        return self.devices.all()

    async def _sync_lifecycle_faults(
        self,
        *,
        restore_cleared: bool = False,
        target_device_id: str | None = None,
    ) -> None:
        all_rules = self.faults.list_rules()
        unavailable_rules = [r for r in all_rules if r.kind == "unavailable" and r.enabled]
        refused_rules = [r for r in all_rules if r.kind == "connection_refused" and r.enabled]

        devices = (
            [self.devices.get(target_device_id)]
            if target_device_id is not None and target_device_id in self.devices
            else self.devices.all()
        )
        for device in devices:
            matching_refused = [r for r in refused_rules if r.device_id in (None, device.device_id)]
            if matching_refused:
                if not device.refusing_connections:
                    await device.set_refusing_connections(True)
                    for rule in matching_refused:
                        self.faults.record_lifecycle_trigger(rule, device_id=device.device_id)
            elif restore_cleared and device.refusing_connections:
                await device.set_refusing_connections(False)

            matching_unavail = [
                r for r in unavailable_rules if r.device_id in (None, device.device_id)
            ]
            if matching_unavail:
                if device.transport.available:
                    await device.set_available(False, disconnect_existing=True)
                    for rule in matching_unavail:
                        self.faults.record_lifecycle_trigger(rule, device_id=device.device_id)
            elif restore_cleared and not device.transport.available:
                await device.set_available(True)

    async def __aenter__(self) -> SimulationEngine:
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        with preserve_error(exc_val):
            await self.stop()
