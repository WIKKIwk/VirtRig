"""Reusable real-network contract test suite for community-contributed protocol adapters.

Contributors implementing a new ``ProtocolAdapter`` can call ``verify_adapter_contract``
from a single ``pytest`` test to verify transport interoperability, fault injection
compatibility, OS-level connection refusal/recovery, and leak-free teardown.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from virtrig.config import DeviceConfig, EngineConfig, FaultRuleConfig
from virtrig.registry import ComponentRegistry
from virtrig.testing.harness import SimulationHarness

ClientExchange = Callable[[str, int], Awaitable[bytes]]


@dataclass(frozen=True, slots=True)
class AdapterContractCase:
    """Describes how to exercise a protocol adapter over a real local TCP connection."""

    device_config: DeviceConfig
    exchange: ClientExchange
    validate_response: Callable[[bytes], None]
    registry: ComponentRegistry | None = None
    seed: int = 42


async def verify_adapter_contract(case: AdapterContractCase) -> None:
    """Verify that a protocol adapter fulfills VirtRig's core runtime and fault contracts.

    Checks performed over real loopback TCP sockets:
    1. Ephemeral port startup and normal client-server protocol round-trip.
    2. Transport-layer ``delay`` fault injection and automatic recovery.
    3. Transport-layer ``disconnect`` fault and clean client reconnection.
    4. True OS-level ``connection_refused`` (genuine ``ConnectionRefusedError``) and port recovery.
    5. Clean shutdown, socket/port release, and zero leaked asyncio tasks.
    """
    dev_cfg = case.device_config.model_copy(deep=True)
    dev_cfg.transport.port = 0
    engine_cfg = EngineConfig(seed=case.seed, devices=[dev_cfg])

    tasks_before = len(asyncio.all_tasks())
    harness = SimulationHarness(engine_cfg, registry=case.registry)
    await harness.start()
    try:
        host, port = harness.get_address(dev_cfg.id)

        # 1. Baseline round-trip over real TCP
        baseline = await case.exchange(host, port)
        case.validate_response(baseline)

        # 2. Delay fault + automatic recovery
        await harness.inject_fault(
            FaultRuleConfig(
                id="contract-delay",
                device_id=dev_cfg.id,
                kind="delay",
                delay_ms=60,
                max_triggers=1,
            )
        )
        t0 = time.perf_counter()
        delayed = await case.exchange(host, port)
        elapsed = time.perf_counter() - t0
        case.validate_response(delayed)
        assert elapsed >= 0.045, f"Expected delay fault >= 45ms, observed {elapsed * 1000:.1f}ms"
        harness.assert_fault_triggered("contract-delay", min_times=1)

        # 3. Disconnect before response + clean recovery on next connection
        await harness.inject_fault(
            FaultRuleConfig(
                id="contract-disconnect",
                device_id=dev_cfg.id,
                kind="disconnect",
                disconnect_phase="before_response",
                max_triggers=1,
            )
        )
        failed_as_expected = False
        try:
            raw = await case.exchange(host, port)
            if not raw:
                failed_as_expected = True
        except (ConnectionError, OSError, asyncio.IncompleteReadError):
            failed_as_expected = True
        assert failed_as_expected, "Expected client exchange to fail or see EOF on disconnect fault"

        recovered_after_drop = await case.exchange(host, port)
        case.validate_response(recovered_after_drop)

        # 4. True OS-level connection refusal + same-port recovery
        await harness.inject_fault(
            FaultRuleConfig(
                id="contract-refused",
                device_id=dev_cfg.id,
                kind="connection_refused",
            )
        )
        refused = False
        try:
            _, writer = await asyncio.open_connection(host, port)
            writer.close()
            await writer.wait_closed()
        except ConnectionRefusedError:
            refused = True
        assert refused, "Expected genuine OS-level ConnectionRefusedError during connection_refused"

        await harness.remove_fault("contract-refused")
        recovered_after_refusal = await case.exchange(host, port)
        case.validate_response(recovered_after_refusal)
    finally:
        await harness.stop()

    await asyncio.sleep(0.02)
    assert len(asyncio.all_tasks()) <= tasks_before, "Detected leaked asyncio tasks after stop()"
