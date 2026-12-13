"""Built-in pytest11 plugin providing automatic virtual device startup and cleanup."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import ExitStack
from pathlib import Path
from typing import Any, TypeVar

import pytest

from virtrig._cleanup import close_all, finish_cleanup
from virtrig.config import EngineConfig
from virtrig.devices import build_modbus_tcp_device_config, build_mt_sics_scale_config
from virtrig.registry import ComponentRegistry
from virtrig.testing.harness import SimulationHarness
from virtrig.testing.sync_harness import SyncSimulationHarness

_F = TypeVar("_F", bound=Callable[..., Any])


def _async_fixture(fn: _F) -> _F:
    """Register async fixtures via pytest_asyncio.fixture when installed (Mode.STRICT safe)."""
    try:
        import pytest_asyncio

        return pytest_asyncio.fixture(fn)  # type: ignore[return-value]
    except ImportError:  # pragma: no cover - environments without pytest-asyncio
        return pytest.fixture(fn)  # type: ignore[return-value]


@pytest.fixture
def virtrig_sync() -> Iterator[Callable[..., SyncSimulationHarness]]:
    """Synchronous fixture factory starting VirtRig devices with automatic cleanup.

    Works in plain ``pytest`` without requiring ``pytest-asyncio``.
    """
    started: list[SyncSimulationHarness] = []

    def _start(
        config: EngineConfig | str | Path,
        *,
        registry: ComponentRegistry | None = None,
        ephemeral_ports: bool = True,
    ) -> SyncSimulationHarness:
        harness = SyncSimulationHarness(
            config,
            registry=registry,
            ephemeral_ports=ephemeral_ports,
        ).start()
        started.append(harness)
        return harness

    try:
        yield _start
    finally:
        with ExitStack() as cleanup:
            for harness in started:
                cleanup.callback(harness.stop)


@_async_fixture
async def virtrig_harness() -> AsyncIterator[Callable[..., Any]]:
    """Async fixture factory starting VirtRig devices with automatic teardown.

    Compatible with both ``pytest-asyncio`` ``Mode.STRICT`` and ``Mode.AUTO``.
    """
    started: list[SimulationHarness] = []

    async def _start(
        config: EngineConfig | str | Path,
        *,
        registry: ComponentRegistry | None = None,
        ephemeral_ports: bool = True,
    ) -> SimulationHarness:
        harness = SimulationHarness(
            config,
            registry=registry,
            ephemeral_ports=ephemeral_ports,
        )
        await harness.start()
        started.append(harness)
        return harness

    try:
        yield _start
    finally:
        await finish_cleanup(close_all(*(harness.stop for harness in reversed(started))))


@_async_fixture
async def virtrig_modbus_plc() -> AsyncIterator[tuple[SimulationHarness, str, int]]:
    """Ready-to-use virtual Modbus TCP PLC on an ephemeral port with automatic cleanup."""
    cfg = EngineConfig(
        devices=[
            build_modbus_tcp_device_config(
                "plc",
                unit_ids=[1],
                coil_count=16,
                discrete_input_count=16,
                input_register_count=16,
                holding_register_count=16,
            )
        ]
    )
    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address("plc")
        yield harness, host, port


@_async_fixture
async def virtrig_mt_sics_scale() -> AsyncIterator[tuple[SimulationHarness, str, int]]:
    """Ready-to-use virtual MT-SICS weighing scale on an ephemeral port with automatic cleanup."""
    cfg = EngineConfig(
        devices=[
            build_mt_sics_scale_config(
                "scale",
                unit="g",
                precision=2,
                max_capacity=3000.0,
                initial_gross_weight=0.0,
                initial_stable=True,
            )
        ]
    )
    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address("scale")
        yield harness, host, port
