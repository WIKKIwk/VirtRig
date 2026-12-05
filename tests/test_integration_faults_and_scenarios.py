"""Real-network integration tests covering every fault model, recovery, and scenarios."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest

from virtrig.clock import ManualClock
from virtrig.config import (
    EngineConfig,
    FaultRuleConfig,
    FramingConfig,
    ScenarioConfig,
    ScenarioStepConfig,
)
from virtrig.devices import build_generic_tcp_device_config
from virtrig.testing import SimulationHarness


def _basic_device_config() -> EngineConfig:
    return EngineConfig(
        seed=42,
        devices=[
            build_generic_tcp_device_config(
                "dev-1",
                framing=FramingConfig(mode="delimiter", delimiter="\r\n"),
                initial_state={"status": "OK", "temp": 20.0},
                rules=[
                    {"match": "PING", "response": "PONG"},
                    {"match": "STATUS?", "response": "STATUS={status} TEMP={temp}"},
                ],
                default_response="ERR",
            )
        ],
    )


async def test_fault_delay_and_timeout_and_drop_response() -> None:
    async with SimulationHarness(_basic_device_config()) as harness:
        host, port = harness.get_address("dev-1")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            # 1) Delay fault
            await harness.inject_fault(
                FaultRuleConfig(
                    id="delay-1",
                    device_id="dev-1",
                    kind="delay",
                    delay_ms=100,
                    max_triggers=1,
                )
            )
            t0 = time.perf_counter()
            writer.write(b"PING\r\n")
            await writer.drain()
            assert await reader.readline() == b"PONG\r\n"
            assert (time.perf_counter() - t0) >= 0.08
            harness.assert_fault_triggered("delay-1", min_times=1)

            # 2) Timeout fault (client times out before device finishes hanging)
            await harness.inject_fault(
                FaultRuleConfig(
                    id="timeout-1",
                    device_id="dev-1",
                    kind="timeout",
                    timeout_ms=1000,
                    max_triggers=1,
                )
            )
            writer.write(b"PING\r\n")
            await writer.drain()
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(reader.readline(), timeout=0.1)

            # 3) Drop response on a fresh connection, then next request succeeds
            writer.close()
            await writer.wait_closed()
            await harness.clear_faults()
            await harness.inject_fault(
                FaultRuleConfig(
                    id="drop-1",
                    device_id="dev-1",
                    kind="drop_response",
                    max_triggers=1,
                )
            )
            reader, writer = await asyncio.open_connection(host, port)
            writer.write(b"PING\r\n")
            await writer.drain()
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(reader.readline(), timeout=0.1)

            # Next request recovers automatically because max_triggers=1
            writer.write(b"PING\r\n")
            await writer.drain()
            assert await reader.readline() == b"PONG\r\n"
            harness.assert_fault_triggered("drop-1", min_times=1)
        finally:
            writer.close()
            await writer.wait_closed()


async def test_fault_disconnect_before_and_after_response_with_recovery() -> None:
    async with SimulationHarness(_basic_device_config()) as harness:
        host, port = harness.get_address("dev-1")

        # Disconnect before response
        await harness.inject_fault(
            FaultRuleConfig(
                id="disc-before",
                device_id="dev-1",
                kind="disconnect",
                disconnect_phase="before_response",
                max_triggers=1,
            )
        )
        r1, w1 = await asyncio.open_connection(host, port)
        w1.write(b"PING\r\n")
        await w1.drain()
        assert await r1.readline() == b""
        w1.close()
        await w1.wait_closed()

        # Disconnect after response
        await harness.inject_fault(
            FaultRuleConfig(
                id="disc-after",
                device_id="dev-1",
                kind="disconnect",
                disconnect_phase="after_response",
                max_triggers=1,
            )
        )
        r2, w2 = await asyncio.open_connection(host, port)
        w2.write(b"PING\r\n")
        await w2.drain()
        assert await r2.readline() == b"PONG\r\n"
        assert await r2.readline() == b""
        w2.close()
        await w2.wait_closed()

        # Full recovery on third connection
        r3, w3 = await asyncio.open_connection(host, port)
        try:
            w3.write(b"PING\r\n")
            await w3.drain()
            assert await r3.readline() == b"PONG\r\n"
        finally:
            w3.close()
            await w3.wait_closed()


async def test_fault_malformed_partial_and_state_change() -> None:
    async with SimulationHarness(_basic_device_config()) as harness:
        host, port = harness.get_address("dev-1")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            # 1) Malformed payload (replace)
            await harness.inject_fault(
                FaultRuleConfig(
                    id="bad-payload",
                    device_id="dev-1",
                    kind="malformed_payload",
                    malformed_mode="replace",
                    malformed_payload="CORRUPT!!\r\n",
                    max_triggers=1,
                )
            )
            writer.write(b"PING\r\n")
            await writer.drain()
            assert await reader.readline() == b"CORRUPT!!\r\n"

            # 2) Partial chunked response (client reassembles complete frame)
            await harness.inject_fault(
                FaultRuleConfig(
                    id="chunked",
                    device_id="dev-1",
                    kind="partial_response",
                    partial_chunk_size=2,
                    partial_delay_ms=25,
                    max_triggers=1,
                )
            )
            t0 = time.perf_counter()
            writer.write(b"PING\r\n")
            await writer.drain()
            assert await reader.readline() == b"PONG\r\n"
            assert (time.perf_counter() - t0) >= 0.04

            # 3) State-change fault mutates device state before protocol reply
            await harness.inject_fault(
                FaultRuleConfig(
                    id="overheat",
                    device_id="dev-1",
                    kind="state_change",
                    match_payload="STATUS",
                    state_updates={"status": "OVERHEAT", "temp": 95.5},
                    max_triggers=1,
                )
            )
            writer.write(b"STATUS?\r\n")
            await writer.drain()
            assert await reader.readline() == b"STATUS=OVERHEAT TEMP=95.5\r\n"

            # 4) Truncated partial response + disconnect
            await harness.inject_fault(
                FaultRuleConfig(
                    id="partial-trunc",
                    device_id="dev-1",
                    kind="partial_response",
                    partial_chunk_size=2,
                    partial_delay_ms=5,
                    partial_truncate_to=3,
                    max_triggers=1,
                )
            )
            await harness.inject_fault(
                FaultRuleConfig(
                    id="close-after-trunc",
                    device_id="dev-1",
                    kind="disconnect",
                    disconnect_phase="after_response",
                    max_triggers=1,
                )
            )
            writer.write(b"PING\r\n")
            await writer.drain()
            # Only 3 bytes ("PON") arrive before EOF!
            assert await reader.read() == b"PON"
        finally:
            writer.close()
            await writer.wait_closed()


async def test_fault_temporary_unavailability_and_recovery() -> None:
    async with SimulationHarness(_basic_device_config()) as harness:
        host, port = harness.get_address("dev-1")

        r1, w1 = await asyncio.open_connection(host, port)
        w1.write(b"PING\r\n")
        await w1.drain()
        assert await r1.readline() == b"PONG\r\n"

        # Inject 'unavailable' fault -> active client disconnected, new connections rejected.
        await harness.inject_fault(
            FaultRuleConfig(id="outage", device_id="dev-1", kind="unavailable")
        )
        assert await r1.readline() == b""
        w1.close()
        await w1.wait_closed()

        r2, w2 = await asyncio.open_connection(host, port)
        try:
            assert await r2.read(16) == b""
        except ConnectionResetError:
            pass
        finally:
            w2.close()
            await w2.wait_closed()

        await harness.wait_for_event("connection.rejected", device_id="dev-1", timeout=2.0)

        # Remove 'unavailable' fault -> automatic recovery.
        assert await harness.remove_fault("outage") is True
        r3, w3 = await asyncio.open_connection(host, port)
        try:
            w3.write(b"PING\r\n")
            await w3.drain()
            assert await r3.readline() == b"PONG\r\n"
        finally:
            w3.close()
            await w3.wait_closed()


async def test_declarative_scenario_with_manual_clock() -> None:
    clock = ManualClock(initial_time=0.0)
    scenario = ScenarioConfig(
        name="deterministic-outage",
        seed=5,
        steps=[
            ScenarioStepConfig(
                action="set_state",
                device_id="dev-1",
                state_updates={"status": "DEGRADED"},
            ),
            ScenarioStepConfig(action="wait", duration_ms=500),
            ScenarioStepConfig(action="set_unavailable", device_id="dev-1"),
            ScenarioStepConfig(action="wait", duration_ms=1000),
            ScenarioStepConfig(action="set_available", device_id="dev-1"),
            ScenarioStepConfig(
                action="set_state",
                device_id="dev-1",
                state_updates={"status": "RECOVERED"},
            ),
        ],
    )

    async with SimulationHarness(_basic_device_config(), clock=clock) as harness:
        task = asyncio.create_task(harness.run_scenario(scenario))
        await asyncio.sleep(0)
        assert harness.get_state("dev-1")["status"] == "DEGRADED"

        await clock.advance(0.5)
        assert harness.engine.devices.get("dev-1").available is False

        await clock.advance(1.0)
        report = await task
        assert report.steps_executed == 6
        assert report.elapsed_seconds == pytest.approx(1.5)
        assert harness.engine.devices.get("dev-1").available is True
        assert harness.get_state("dev-1")["status"] == "RECOVERED"


async def test_failure_recovery_example_profile_scenario() -> None:
    profile = Path(__file__).parent.parent / "examples" / "failure_recovery" / "profile.yaml"
    async with SimulationHarness(profile, ephemeral_ports=True) as harness:
        report = await harness.run_scenario("outage_and_recovery")
        assert report.scenario_name == "outage_and_recovery"
        assert report.steps_executed == 7
        assert harness.get_state("temp-controller")["status"] == "RECOVERED"
        assert harness.engine.devices.get("temp-controller").available is True
