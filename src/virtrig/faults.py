"""Deterministic, reproducible fault injection engine and extensible fault models."""

from __future__ import annotations

import random
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from virtrig.clock import Clock, SystemClock
from virtrig.config import FaultRuleConfig
from virtrig.events import EventBus
from virtrig.state import DeviceStateStore


@dataclass(slots=True)
class FaultContext:
    """Execution context passed to fault evaluation for an incoming frame."""

    device_id: str
    connection_id: str
    request_number: int
    request_frame: bytes
    state: DeviceStateStore
    rng: random.Random
    clock: Clock


@dataclass(slots=True)
class FaultPlan:
    """Aggregated deterministic actions to apply around a request/response cycle."""

    triggered_rule_ids: list[str] = field(default_factory=list)
    delay_seconds: float = 0.0
    drop_response: bool = False
    disconnect_before_response: bool = False
    disconnect_after_response: bool = False
    state_updates: dict[str, Any] = field(default_factory=dict)
    protocol_error_rule: FaultRuleConfig | None = None
    malformed_rule: FaultRuleConfig | None = None
    partial_rule: FaultRuleConfig | None = None


class FaultModel(ABC):
    """Extension hook for custom user-contributed fault behaviors."""

    @abstractmethod
    def apply(self, ctx: FaultContext, plan: FaultPlan) -> None:
        """Mutate ``plan`` (or ``ctx.state``) when this fault triggers."""


class FaultInjectionEngine:
    """Manages active fault rules and evaluates them deterministically using a seeded RNG."""

    def __init__(
        self,
        *,
        seed: int = 0,
        clock: Clock | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self._seed = seed
        self._rng = random.Random(seed)
        self._clock: Clock = clock or SystemClock()
        self._event_bus = event_bus
        self._rules: dict[str, FaultRuleConfig] = {}
        self._trigger_counts: dict[str, int] = {}
        self._custom_models: dict[str, FaultModel] = {}

    @property
    def seed(self) -> int:
        return self._seed

    @property
    def rng(self) -> random.Random:
        return self._rng

    def reseed(self, seed: int) -> None:
        """Reset the deterministic RNG stream to ``seed``."""
        self._seed = seed
        self._rng = random.Random(seed)

    def add_rule(self, rule: FaultRuleConfig) -> None:
        """Add or replace a fault rule by ID and reset its trigger counter."""
        self._rules[rule.id] = rule
        self._trigger_counts[rule.id] = 0
        if self._event_bus is not None:
            self._event_bus.emit(
                "fault.added",
                device_id=rule.device_id,
                data={"fault_id": rule.id, "kind": rule.kind, "layer": rule.fault_layer},
            )

    def register_custom_model(self, rule_id: str, model: FaultModel) -> None:
        """Attach a custom FaultModel plugin to an existing or future rule ID."""
        self._custom_models[rule_id] = model

    def remove_rule(self, rule_id: str) -> bool:
        """Remove an active fault rule by ID while preserving its trigger count history."""
        removed = self._rules.pop(rule_id, None)
        self._custom_models.pop(rule_id, None)
        if removed is not None and self._event_bus is not None:
            self._event_bus.emit(
                "fault.removed",
                device_id=removed.device_id,
                data={
                    "fault_id": rule_id,
                    "kind": removed.kind,
                    "layer": removed.fault_layer,
                },
            )
        return removed is not None

    def clear_rules(self, *, device_id: str | None = None) -> int:
        """Remove all rules (or only rules targeting ``device_id``)."""
        if device_id is None:
            count = len(self._rules)
            self._rules.clear()
            self._custom_models.clear()
            if self._event_bus is not None and count:
                self._event_bus.emit("fault.cleared", data={"count": count})
            return count

        to_remove = [rid for rid, r in self._rules.items() if r.device_id == device_id]
        for rid in to_remove:
            self.remove_rule(rid)
        return len(to_remove)

    def list_rules(self, *, device_id: str | None = None) -> list[FaultRuleConfig]:
        """Return currently registered fault rules."""
        rules = list(self._rules.values())
        if device_id is not None:
            rules = [r for r in rules if r.device_id in (None, device_id)]
        return rules

    def trigger_count(self, rule_id: str) -> int:
        """Return how many times a rule has fired."""
        return self._trigger_counts.get(rule_id, 0)

    def record_lifecycle_trigger(self, rule: FaultRuleConfig, *, device_id: str) -> None:
        """Record a trigger for transport-lifecycle faults (unavailable / connection_refused)."""
        self._trigger_counts[rule.id] = self._trigger_counts.get(rule.id, 0) + 1
        if self._event_bus is not None:
            self._event_bus.emit(
                "fault.triggered",
                device_id=device_id,
                data={
                    "fault_id": rule.id,
                    "kind": rule.kind,
                    "layer": rule.fault_layer,
                    "trigger_count": self._trigger_counts[rule.id],
                },
            )

    def evaluate(
        self,
        *,
        device_id: str,
        connection_id: str,
        request_number: int,
        request_frame: bytes,
        state: DeviceStateStore,
    ) -> FaultPlan:
        """Evaluate all matching active fault rules deterministically for one request."""
        plan = FaultPlan()
        ctx = FaultContext(
            device_id=device_id,
            connection_id=connection_id,
            request_number=request_number,
            request_frame=request_frame,
            state=state,
            rng=self._rng,
            clock=self._clock,
        )

        for rule in list(self._rules.values()):
            if not self._matches_rule(rule, ctx):
                continue

            self._trigger_counts[rule.id] = self._trigger_counts.get(rule.id, 0) + 1
            plan.triggered_rule_ids.append(rule.id)

            if rule.id in self._custom_models:
                self._custom_models[rule.id].apply(ctx, plan)
            else:
                self._apply_builtin_rule(rule, plan)

            if self._event_bus is not None:
                self._event_bus.emit(
                    "fault.triggered",
                    device_id=device_id,
                    connection_id=connection_id,
                    data={
                        "fault_id": rule.id,
                        "kind": rule.kind,
                        "layer": rule.fault_layer,
                        "request_number": request_number,
                        "trigger_count": self._trigger_counts[rule.id],
                    },
                )

        return plan

    def corrupt_response(self, wire_bytes: bytes, rule: FaultRuleConfig) -> bytes:
        """Deterministically produce a malformed response payload per ``rule``."""
        if rule.malformed_mode == "replace":
            if rule.malformed_payload_hex is not None:
                return bytes.fromhex(rule.malformed_payload_hex)
            if rule.malformed_payload is not None:
                return rule.malformed_payload.encode("utf-8")
            return b"\xff\xfe\xfd\x00MALFORMED"

        if rule.malformed_mode == "truncate":
            if rule.truncate_bytes <= 0:
                return b""
            if rule.truncate_bytes >= len(wire_bytes):
                return wire_bytes[: max(0, len(wire_bytes) - 1)]
            return wire_bytes[: rule.truncate_bytes]

        # Default: "corrupt_bytes" — flip 1..min(4, len) deterministic byte positions.
        if not wire_bytes:
            return b"\xff"
        mutated = bytearray(wire_bytes)
        flip_count = min(len(mutated), max(1, min(4, len(mutated) // 2 or 1)))
        for _ in range(flip_count):
            pos = self._rng.randrange(0, len(mutated))
            mask = self._rng.randint(1, 255)
            mutated[pos] ^= mask
        return bytes(mutated)

    def _matches_rule(self, rule: FaultRuleConfig, ctx: FaultContext) -> bool:
        if not rule.enabled:
            return False
        if rule.kind in {"unavailable", "connection_refused"}:
            # Handled at transport/lifecycle level rather than per-frame.
            return False
        if rule.device_id is not None and rule.device_id != ctx.device_id:
            return False
        if rule.on_request_number is not None and ctx.request_number != rule.on_request_number:
            return False
        if rule.min_request_number is not None and ctx.request_number < rule.min_request_number:
            return False
        if (
            rule.max_triggers is not None
            and self._trigger_counts.get(rule.id, 0) >= rule.max_triggers
        ):
            return False
        if rule.match_hex is not None:
            needle = bytes.fromhex(rule.match_hex)
            if needle not in ctx.request_frame:
                return False
        if rule.match_payload is not None:
            decoded = ctx.request_frame.decode("utf-8", errors="replace")
            if re.search(rule.match_payload, decoded) is None:
                return False
        return not (rule.probability < 1.0 and self._rng.random() >= rule.probability)

    def _apply_builtin_rule(self, rule: FaultRuleConfig, plan: FaultPlan) -> None:
        if rule.kind == "delay":
            jitter = 0.0
            if rule.jitter_ms > 0:
                jitter = self._rng.uniform(-rule.jitter_ms, rule.jitter_ms)
            delay_ms = max(0.0, rule.delay_ms + jitter)
            plan.delay_seconds += delay_ms / 1000.0
        elif rule.kind == "timeout":
            plan.delay_seconds += rule.timeout_ms / 1000.0
            plan.drop_response = True
        elif rule.kind == "drop_response":
            plan.drop_response = True
        elif rule.kind == "disconnect":
            if rule.disconnect_phase == "after_response":
                plan.disconnect_after_response = True
            else:
                plan.disconnect_before_response = True
        elif rule.kind == "malformed_payload":
            plan.malformed_rule = rule
        elif rule.kind == "protocol_error":
            plan.protocol_error_rule = rule
        elif rule.kind == "partial_response":
            plan.partial_rule = rule
        elif rule.kind == "state_change":
            plan.state_updates.update(rule.state_updates)
