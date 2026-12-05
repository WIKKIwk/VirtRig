"""Unit tests for core engine components (clock, state, events, config, faults, adapter)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from virtrig.clock import ManualClock
from virtrig.config import EngineConfig, FaultRuleConfig, FramingConfig, ScenarioStepConfig
from virtrig.events import EventBus
from virtrig.faults import FaultInjectionEngine
from virtrig.protocols.generic_tcp import GenericTcpAdapter, GenericTcpOptions, GenericTcpRule
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext


async def test_manual_clock_deterministic_wakeups() -> None:
    clock = ManualClock(initial_time=10.0)
    order: list[str] = []

    async def sleeper(label: str, seconds: float) -> None:
        await clock.sleep(seconds)
        order.append(f"{label}@{clock.now():.1f}")

    t1 = asyncio.create_task(sleeper("b", 2.0))
    t2 = asyncio.create_task(sleeper("a", 0.5))
    await asyncio.sleep(0)
    assert clock.pending_sleepers == 2

    await clock.advance(0.5)
    assert order == ["a@10.5"]
    assert clock.pending_sleepers == 1

    await clock.advance(1.5)
    await asyncio.gather(t1, t2)
    assert order == ["a@10.5", "b@12.0"]
    assert clock.pending_sleepers == 0


async def test_manual_clock_rejects_negative_advance() -> None:
    clock = ManualClock()
    with pytest.raises(ValueError, match="backwards"):
        await clock.advance(-1.0)


async def test_event_bus_history_filtering_and_wait_for() -> None:
    clock = ManualClock(initial_time=1.0)
    bus = EventBus(clock=clock)
    received: list[str] = []
    unsub = bus.subscribe(lambda ev: received.append(ev.kind))

    bus.emit("device.started", device_id="d1")
    bus.emit("frame.received", device_id="d2")
    assert received == ["device.started", "frame.received"]
    assert len(bus.history(device_id="d1")) == 1
    assert len(bus.history(kind="frame.received")) == 1

    unsub()
    waiter = asyncio.create_task(bus.wait_for(lambda ev: ev.kind == "fault.triggered", timeout=1.0))
    await asyncio.sleep(0)
    bus.emit("fault.triggered", device_id="d1", data={"fault_id": "f1"})
    ev = await waiter
    assert ev.data["fault_id"] == "f1"
    assert received == ["device.started", "frame.received"]


def test_device_state_store_mutations_and_reset() -> None:
    bus = EventBus()
    store = DeviceStateStore("dev-1", initial_state={"temp": 20.0, "count": 0}, event_bus=bus)
    store.set("status", "OK")
    assert store.increment("count", 2) == 2
    assert store.snapshot() == {"temp": 20.0, "count": 2, "status": "OK"}
    assert store.delete("status") is True
    assert store.delete("missing") is False

    store.reset()
    assert store.snapshot() == {"temp": 20.0, "count": 0}
    kinds = [ev.kind for ev in bus.history(device_id="dev-1")]
    assert "state.changed" in kinds
    assert "state.deleted" in kinds
    assert "state.reset" in kinds


def test_config_loads_yaml_and_json_and_validates_errors(tmp_path: Path) -> None:
    json_file = tmp_path / "profile.json"
    json_file.write_text(
        json.dumps(
            {
                "seed": 12,
                "devices": [
                    {
                        "id": "dev-a",
                        "protocol": "generic_tcp",
                        "framing": {"mode": "fixed_length", "fixed_length": 4},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    cfg = EngineConfig.from_file(json_file)
    assert cfg.seed == 12
    assert cfg.devices[0].framing is not None
    assert cfg.devices[0].framing.fixed_length == 4

    with pytest.raises(ValidationError):
        FramingConfig(mode="fixed_length", fixed_length=None)

    with pytest.raises(ValidationError):
        EngineConfig(
            devices=[
                {"id": "dup"},  # type: ignore[list-item]
                {"id": "dup"},  # type: ignore[list-item]
            ]
        )

    with pytest.raises(ValidationError):
        ScenarioStepConfig(action="inject_fault")


def test_fault_engine_seed_reproducibility() -> None:
    """Identical RNG seeds produce bit-for-bit identical probabilities, jitter, and corruption."""
    rule_prob = FaultRuleConfig(
        id="prob-delay",
        device_id="dev-1",
        kind="delay",
        probability=0.5,
        delay_ms=100.0,
        jitter_ms=40.0,
    )
    rule_corrupt = FaultRuleConfig(
        id="corrupt",
        device_id="dev-1",
        kind="malformed_payload",
        malformed_mode="corrupt_bytes",
    )

    def run_sequence(seed: int) -> tuple[list[float], list[bytes]]:
        engine = FaultInjectionEngine(seed=seed)
        engine.add_rule(rule_prob)
        engine.add_rule(rule_corrupt)
        store = DeviceStateStore("dev-1")
        delays: list[float] = []
        corrupted: list[bytes] = []
        for idx in range(1, 15):
            plan = engine.evaluate(
                device_id="dev-1",
                connection_id="c1",
                request_number=idx,
                request_frame=b"READ?",
                state=store,
            )
            delays.append(plan.delay_seconds)
            if plan.malformed_rule is not None:
                corrupted.append(engine.corrupt_response(b"TEMP=23.4\r\n", plan.malformed_rule))
        return delays, corrupted

    seq_a = run_sequence(seed=1337)
    seq_b = run_sequence(seed=1337)
    seq_c = run_sequence(seed=9999)

    assert seq_a == seq_b
    assert seq_a != seq_c


async def test_generic_tcp_adapter_text_binary_and_state() -> None:
    adapter = GenericTcpAdapter(
        GenericTcpOptions(
            rules=[
                GenericTcpRule(
                    match=r"^SET (?P<mode>[A-Z]+) (?P<val>\d+)$",
                    match_type="regex",
                    response="MODE={mode} VAL={val}",
                ),
                GenericTcpRule(
                    match_hex="0102",
                    match_type="prefix",
                    response_hex="aabbcc",
                    increment_state={"bin_hits": 1},
                ),
            ],
            default_response="UNKNOWN:{request}",
        )
    )
    state = DeviceStateStore("d1", initial_state={"bin_hits": 0})
    ctx = ConnectionContext(connection_id="c1", device_id="d1", peer_address="127.0.0.1:5000")

    r1 = await adapter.handle_frame(b"SET AUTO 42", state, ctx)
    assert r1.payload == b"MODE=AUTO VAL=42"
    assert state.get("mode") == "AUTO"
    assert state.get("val") == 42

    r2 = await adapter.handle_frame(b"\x01\x02\x99", state, ctx)
    assert r2.payload == b"\xaa\xbb\xcc"
    assert state.get("bin_hits") == 1

    r3 = await adapter.handle_frame(b"FOO", state, ctx)
    assert r3.payload == b"UNKNOWN:FOO"
