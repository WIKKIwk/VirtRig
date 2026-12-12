"""Declarative scenario execution engine with request triggers, assertions, and replay."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from virtrig.clock import Clock
from virtrig.config import (
    RequestTriggerConfig,
    ScenarioAssertionConfig,
    ScenarioConfig,
    ScenarioStepConfig,
)
from virtrig.events import Event, EventBus

if TYPE_CHECKING:
    from virtrig.engine import SimulationEngine


class ScenarioAssertionError(AssertionError):
    """Raised when a declarative scenario assertion fails."""


@dataclass(frozen=True, slots=True)
class ScenarioExecutionReport:
    """Summary of a completed scenario execution."""

    scenario_name: str
    steps_executed: int
    started_at: float
    finished_at: float
    actions: list[str] = field(default_factory=list)
    triggers_fired: dict[str, int] = field(default_factory=dict)
    assertions_passed: int = 0

    @property
    def elapsed_seconds(self) -> float:
        return self.finished_at - self.started_at


class ScenarioEngine:
    """Executes declarative failure, state, trigger, and recovery scenarios against an engine."""

    def __init__(
        self,
        *,
        engine: SimulationEngine,
        clock: Clock,
        event_bus: EventBus,
    ) -> None:
        self._engine = engine
        self._clock = clock
        self._event_bus = event_bus
        self._runs: dict[asyncio.Task[Any], asyncio.Future[None]] = {}

    async def run(self, scenario: ScenarioConfig) -> ScenarioExecutionReport:
        """Run all steps, request triggers, and declarative assertions in ``scenario``."""
        self._engine._check_stable()
        # Execute inline so first-step effects and manual-clock deadlines keep their timing.
        caller = asyncio.current_task()
        assert caller is not None
        finished = asyncio.get_running_loop().create_future()
        self._runs[caller] = finished
        try:
            return await self._execute(scenario)
        finally:
            del self._runs[caller]
            finished.set_result(None)

    async def stop(self) -> None:
        """Cancel each active run and join only its scenario scope."""
        runs = self._runs.copy()
        for task in runs:
            task.cancel()
        if runs:
            await asyncio.gather(*runs.values())

    async def _execute(self, scenario: ScenarioConfig) -> ScenarioExecutionReport:
        if scenario.seed is not None:
            self._engine.faults.reseed(scenario.seed)

        for dev_id, state_values in scenario.initial_states.items():
            device = self._engine.devices.get(dev_id)
            device.state.update(state_values, source="scenario")

        started_at = self._clock.now()
        self._event_bus.emit(
            "scenario.started",
            data={"name": scenario.name, "step_count": len(scenario.steps)},
        )

        triggers_fired: dict[str, int] = {t.id: 0 for t in scenario.triggers}
        executed_actions: list[str] = []
        assertions_passed = 0

        try:
            async with asyncio.TaskGroup() as triggers:
                unsubscribe = self._install_triggers(scenario, triggers_fired, triggers)
                try:
                    for idx, step in enumerate(scenario.steps, start=1):
                        await self._execute_step(scenario.name, idx, step)
                        executed_actions.append(step.action)
                        if step.action.startswith("assert_"):
                            assertions_passed += 1
                finally:
                    unsubscribe()
        except BaseExceptionGroup as group:
            # Preserve the existing public exception type for a single failed step.
            if len(group.exceptions) == 1:
                raise group.exceptions[0] from None
            raise
        for assertion in scenario.assertions:
            self._evaluate_assertion(assertion)
            assertions_passed += 1

        finished_at = self._clock.now()
        self._event_bus.emit(
            "scenario.completed",
            data={
                "name": scenario.name,
                "steps_executed": len(executed_actions),
                "assertions_passed": assertions_passed,
                "triggers_fired": dict(triggers_fired),
                "elapsed_seconds": finished_at - started_at,
            },
        )
        return ScenarioExecutionReport(
            scenario_name=scenario.name,
            steps_executed=len(executed_actions),
            started_at=started_at,
            finished_at=finished_at,
            actions=executed_actions,
            triggers_fired=triggers_fired,
            assertions_passed=assertions_passed,
        )

    def _install_triggers(
        self,
        scenario: ScenarioConfig,
        triggers_fired: dict[str, int],
        trigger_tasks: asyncio.TaskGroup,
    ) -> Callable[[], None]:
        if not scenario.triggers:
            return lambda: None

        compiled: list[tuple[RequestTriggerConfig, re.Pattern[str] | None, str | None]] = [
            (
                trig,
                re.compile(trig.match_payload) if trig.match_payload is not None else None,
                bytes.fromhex(trig.match_hex).hex() if trig.match_hex is not None else None,
            )
            for trig in scenario.triggers
        ]

        def _on_event(event: Event) -> None:
            if event.kind != "frame.received":
                return
            for trig, regex, hex_needle in compiled:
                if trig.device_id != event.device_id:
                    continue
                if trig.max_triggers is not None and triggers_fired[trig.id] >= trig.max_triggers:
                    continue
                req_num = event.data.get("request_number")
                if trig.on_request_number is not None and req_num != trig.on_request_number:
                    continue
                if regex is not None:
                    preview = str(event.data.get("preview", ""))
                    if regex.search(preview) is None:
                        continue
                if hex_needle is not None:
                    frame_hex = str(event.data.get("payload_hex") or event.data.get("hex") or "")
                    if hex_needle not in frame_hex:
                        continue

                triggers_fired[trig.id] += 1
                self._event_bus.emit(
                    "scenario.trigger_fired",
                    device_id=trig.device_id,
                    connection_id=event.connection_id,
                    data={
                        "scenario": scenario.name,
                        "trigger_id": trig.id,
                        "fire_count": triggers_fired[trig.id],
                    },
                )
                if trig.emit_event:
                    self._event_bus.emit(
                        trig.emit_event,
                        device_id=trig.device_id,
                        connection_id=event.connection_id,
                        data={"trigger_id": trig.id, "request_number": req_num},
                    )
                if trig.actions:
                    trigger_tasks.create_task(self._run_trigger_actions(scenario.name, trig))

        return self._event_bus.subscribe(_on_event)

    async def _run_trigger_actions(
        self,
        scenario_name: str,
        trigger: RequestTriggerConfig,
    ) -> None:
        for idx, action_step in enumerate(trigger.actions, start=1):
            await self._execute_step(f"{scenario_name}:{trigger.id}", idx, action_step)

    async def _execute_step(
        self,
        scenario_name: str,
        step_index: int,
        step: ScenarioStepConfig,
    ) -> None:
        self._event_bus.emit(
            "scenario.step",
            device_id=step.device_id,
            data={
                "scenario": scenario_name,
                "step_index": step_index,
                "action": step.action,
            },
        )

        if step.action == "wait":
            await self._clock.sleep(step.duration_ms / 1000.0)
        elif step.action == "wait_for_event":
            assert step.event_kind is not None
            preview_re = re.compile(step.match_preview) if step.match_preview else None

            def _matches(ev: Event) -> bool:
                if ev.kind != step.event_kind:
                    return False
                if step.device_id is not None and ev.device_id != step.device_id:
                    return False
                if preview_re is not None:
                    preview = str(ev.data.get("preview", ""))
                    hex_str = str(ev.data.get("payload_hex") or ev.data.get("hex") or "")
                    if preview_re.search(preview) is None and preview_re.search(hex_str) is None:
                        return False
                return True

            await self._event_bus.wait_for(
                _matches,
                timeout=step.timeout_ms / 1000.0,
                include_history=True,
            )
        elif step.action == "inject_fault":
            assert step.fault is not None
            await self._engine.inject_fault(step.fault)
        elif step.action == "remove_fault":
            assert step.fault_id is not None
            await self._engine.remove_fault(step.fault_id)
        elif step.action == "clear_faults":
            await self._engine.clear_faults(device_id=step.device_id)
        elif step.action == "set_state":
            assert step.device_id is not None
            device = self._engine.devices.get(step.device_id)
            device.state.update(step.state_updates, source="scenario")
        elif step.action == "set_unavailable":
            assert step.device_id is not None
            await self._engine.lifecycle.set_available(step.device_id, False)
        elif step.action == "set_available":
            assert step.device_id is not None
            await self._engine.lifecycle.set_available(step.device_id, True)
        elif step.action == "set_connection_refused":
            assert step.device_id is not None
            await self._engine.lifecycle.set_refusing_connections(step.device_id, True)
        elif step.action == "clear_connection_refused":
            assert step.device_id is not None
            await self._engine.lifecycle.set_refusing_connections(step.device_id, False)
        elif step.action == "disconnect_clients":
            await self._engine.lifecycle.disconnect_clients(step.device_id, abrupt=True)
        elif step.action == "assert_state":
            assert step.device_id is not None
            self._assert_state(step.device_id, step.expected_state)
        elif step.action == "assert_event_count":
            assert step.event_kind is not None
            self._assert_event_count(
                step.event_kind,
                device_id=step.device_id,
                match_preview=step.match_preview,
                min_count=step.min_count,
                max_count=step.max_count,
            )
        elif step.action == "assert_fault_triggered":
            assert step.fault_id is not None
            self._assert_fault_triggered(
                step.fault_id,
                min_count=step.min_count,
                max_count=step.max_count,
            )

    def _evaluate_assertion(self, assertion: ScenarioAssertionConfig) -> None:
        if assertion.kind == "state":
            assert assertion.device_id is not None
            self._assert_state(assertion.device_id, assertion.expected_state)
        elif assertion.kind == "event_count":
            assert assertion.event_kind is not None
            self._assert_event_count(
                assertion.event_kind,
                device_id=assertion.device_id,
                match_preview=assertion.match_preview,
                min_count=assertion.min_count,
                max_count=assertion.max_count,
            )
        elif assertion.kind == "fault_triggered":
            assert assertion.fault_id is not None
            self._assert_fault_triggered(
                assertion.fault_id,
                min_count=assertion.min_count,
                max_count=assertion.max_count,
            )
        elif assertion.kind == "protocol_interaction":
            self._assert_event_count(
                "frame.received",
                device_id=assertion.device_id,
                match_preview=assertion.match_preview,
                min_count=assertion.min_count,
                max_count=assertion.max_count,
            )

    def _assert_state(self, device_id: str, expected: dict[str, object]) -> None:
        actual = self._engine.devices.get(device_id).state.snapshot()
        for key, exp_val in expected.items():
            if actual.get(key) != exp_val:
                raise ScenarioAssertionError(
                    f"State assertion failed for device {device_id!r} key {key!r}: "
                    f"expected {exp_val!r}, got {actual.get(key)!r}"
                )

    def _assert_event_count(
        self,
        event_kind: str,
        *,
        device_id: str | None,
        match_preview: str | None,
        min_count: int,
        max_count: int | None,
    ) -> None:
        events = self._event_bus.history(kind=event_kind, device_id=device_id)
        if match_preview is not None:
            pattern = re.compile(match_preview)
            events = [
                ev
                for ev in events
                if (
                    pattern.search(str(ev.data.get("preview", ""))) is not None
                    or pattern.search(str(ev.data.get("payload_hex") or ev.data.get("hex") or ""))
                    is not None
                )
            ]
        count = len(events)
        if count < min_count:
            raise ScenarioAssertionError(
                f"Expected >= {min_count} event(s) of kind {event_kind!r} "
                f"(device_id={device_id!r}, match_preview={match_preview!r}), found {count}"
            )
        if max_count is not None and count > max_count:
            raise ScenarioAssertionError(
                f"Expected <= {max_count} event(s) of kind {event_kind!r} "
                f"(device_id={device_id!r}, match_preview={match_preview!r}), found {count}"
            )

    def _assert_fault_triggered(
        self,
        fault_id: str,
        *,
        min_count: int,
        max_count: int | None,
    ) -> None:
        count = self._engine.faults.trigger_count(fault_id)
        if count < min_count:
            raise ScenarioAssertionError(
                f"Expected fault {fault_id!r} to trigger >= {min_count} time(s), got {count}"
            )
        if max_count is not None and count > max_count:
            raise ScenarioAssertionError(
                f"Expected fault {fault_id!r} to trigger <= {max_count} time(s), got {count}"
            )
