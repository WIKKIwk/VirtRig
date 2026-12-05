"""Tests for extended declarative YAML scenarios, triggers, assertions, and invalid configs."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError

from virtrig.config import (
    EngineConfig,
    FaultRuleConfig,
    FramingConfig,
    ScenarioAssertionConfig,
    ScenarioConfig,
    ScenarioStepConfig,
)
from virtrig.devices import build_generic_tcp_device_config
from virtrig.scenarios import ScenarioAssertionError
from virtrig.testing import SimulationHarness

WEIGHING_SCENARIO_YAML = (
    Path(__file__).parent.parent / "examples" / "scenarios" / "weighing_line_scenario.yaml"
)


async def test_declarative_yaml_scenario_with_triggers_faults_and_assertions() -> None:
    """Executes the multi-device YAML scenario against real TCP clients and verifies assertions."""
    async with SimulationHarness(WEIGHING_SCENARIO_YAML, ephemeral_ports=True) as harness:
        scale_host, scale_port = harness.get_address("checkweigher")
        printer_host, printer_port = harness.get_address("label-printer")

        scenario_task = asyncio.create_task(
            harness.run_scenario("reactive_weighing_and_fault_recovery")
        )
        await asyncio.sleep(0.02)

        # 1) Client samples MT-SICS scale -> fires YAML request trigger "station.weight_sampled"
        sr, sw = await asyncio.open_connection(scale_host, scale_port)
        try:
            sw.write(b"S\r\n")
            await sw.drain()
            weight_line = await asyncio.wait_for(sr.readuntil(b"\r\n"), timeout=2.0)
            assert weight_line == b"S S      450.5 g\r\n"
        finally:
            sw.close()
            await sw.wait_closed()

        # Wait until scenario has injected the printer disconnect fault
        await harness.wait_for_event("fault.added", device_id="label-printer", timeout=2.0)

        # 2) First print attempt hits the one-shot disconnect fault; client reconnects & succeeds
        pr1, pw1 = await asyncio.open_connection(printer_host, printer_port)
        pw1.write(b"PRINT BOX-450.5g\r\n")
        await pw1.drain()
        assert await pr1.readline() == b""
        pw1.close()
        await pw1.wait_closed()

        pr2, pw2 = await asyncio.open_connection(printer_host, printer_port)
        try:
            pw2.write(b"PRINT BOX-450.5g\r\n")
            await pw2.drain()
            assert await pr2.readline() == b"PRINTED BOX-450.5g\r\n"
        finally:
            pw2.close()
            await pw2.wait_closed()

        report = await asyncio.wait_for(scenario_task, timeout=3.0)
        assert report.scenario_name == "reactive_weighing_and_fault_recovery"
        assert report.triggers_fired["scale-read-triggers-plc-ready"] == 1
        assert report.assertions_passed == 4


async def test_declarative_scenario_assertion_failure_raises_clear_error() -> None:
    cfg = EngineConfig(
        devices=[
            build_generic_tcp_device_config("d1", initial_state={"mode": "IDLE"}),
        ],
        scenarios=[
            ScenarioConfig(
                name="failing-assertion",
                assertions=[
                    ScenarioAssertionConfig(
                        kind="state",
                        device_id="d1",
                        expected_state={"mode": "ACTIVE"},
                    )
                ],
            )
        ],
    )
    async with SimulationHarness(cfg) as harness:
        with pytest.raises(ScenarioAssertionError, match="expected 'ACTIVE', got 'IDLE'"):
            await harness.run_scenario("failing-assertion")


async def test_deterministic_replay_produces_identical_fault_sequence_across_runs() -> None:
    """Running the same seeded configuration twice produces identical randomized fault outcomes."""

    async def run_fixed_replay(seed: int) -> list[bytes]:
        cfg = EngineConfig(
            seed=seed,
            devices=[
                build_generic_tcp_device_config(
                    "replay-dev",
                    framing=FramingConfig(mode="fixed_length", fixed_length=8),
                    rules=[{"match": "PING0000", "response": "PONG0000"}],
                )
            ],
            faults=[
                FaultRuleConfig(
                    id="rand-corrupt",
                    device_id="replay-dev",
                    kind="malformed_payload",
                    probability=0.5,
                    malformed_mode="corrupt_bytes",
                )
            ],
        )
        outputs: list[bytes] = []
        async with SimulationHarness(cfg) as harness:
            host, port = harness.get_address("replay-dev")
            reader, writer = await asyncio.open_connection(host, port)
            try:
                for _ in range(12):
                    writer.write(b"PING0000")
                    await writer.drain()
                    outputs.append(await asyncio.wait_for(reader.readexactly(8), timeout=1.0))
            finally:
                writer.close()
                await writer.wait_closed()
        return outputs

    run_a = await run_fixed_replay(seed=777)
    run_b = await run_fixed_replay(seed=777)
    run_c = await run_fixed_replay(seed=888)
    assert run_a == run_b
    assert run_a != run_c


def test_invalid_configurations_are_rejected_with_clear_validation_errors() -> None:
    # Unknown device referenced in fault rule
    with pytest.raises(ValidationError, match="unknown device_id 'ghost'"):
        EngineConfig(
            devices=[build_generic_tcp_device_config("real-dev")],
            faults=[FaultRuleConfig(id="f1", device_id="ghost", kind="delay", delay_ms=10)],
        )

    # Unknown device referenced in scenario step
    with pytest.raises(ValidationError, match="unknown device_id 'missing'"):
        EngineConfig(
            devices=[build_generic_tcp_device_config("real-dev")],
            scenarios=[
                ScenarioConfig(
                    name="bad",
                    steps=[ScenarioStepConfig(action="set_unavailable", device_id="missing")],
                )
            ],
        )

    # Invalid regex in match_payload
    with pytest.raises(ValidationError, match="Invalid match_payload regex"):
        FaultRuleConfig(id="bad-re", kind="delay", match_payload="[unclosed")

    # Invalid max_count < min_count
    with pytest.raises(ValidationError, match="max_count must be >= min_count"):
        ScenarioStepConfig(
            action="assert_event_count", event_kind="frame.received", min_count=3, max_count=1
        )
