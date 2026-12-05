"""Top-level headless SimulationEngine coordinating devices, faults, scenarios, and events."""

from __future__ import annotations

from pathlib import Path
from types import TracebackType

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
        self.scenarios = ScenarioEngine(engine=self, clock=self.clock, event_bus=self.events)
        self._scenarios_by_name: dict[str, ScenarioConfig] = {
            s.name: s for s in self.config.scenarios
        }
        self._started = False

        for device_cfg in self.config.devices:
            self.add_device(device_cfg)

        for fault_cfg in self.config.faults:
            self.faults.add_rule(fault_cfg)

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
        device = self.components.build_device(
            config,
            faults=self.faults,
            clock=self.clock,
            event_bus=self.events,
        )
        self.devices.register(device)
        return device

    async def start(self) -> dict[str, TransportAddress]:
        """Start all registered virtual devices and apply initial lifecycle faults."""
        addresses = await self.lifecycle.start_all()
        self._started = True
        await self._sync_lifecycle_faults()
        self.events.emit(
            "engine.started",
            data={"devices": {dev_id: str(addr) for dev_id, addr in addresses.items()}},
        )
        return addresses

    async def stop(self) -> None:
        """Stop all running devices and clean up pending event tasks."""
        await self.lifecycle.stop_all()
        if self._started:
            self._started = False
            self.events.emit("engine.stopped")
        await self.events.close()

    async def inject_fault(self, rule: FaultRuleConfig) -> None:
        """Add or replace a fault rule and apply immediate lifecycle faults if needed."""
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
        removed = self.faults.remove_rule(fault_id)
        if removed:
            await self._sync_lifecycle_faults(restore_cleared=True)
        return removed

    async def clear_faults(self, *, device_id: str | None = None) -> int:
        """Clear fault rules and restore availability/listener for affected devices."""
        count = self.faults.clear_rules(device_id=device_id)
        await self._sync_lifecycle_faults(restore_cleared=True, target_device_id=device_id)
        return count

    async def run_scenario(self, scenario: str | ScenarioConfig) -> ScenarioExecutionReport:
        """Execute a named scenario from config or an explicit ``ScenarioConfig``."""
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
        await self.stop()
