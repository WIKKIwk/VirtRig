"""Device lifecycle control and transactional resource ownership."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from virtrig._cleanup import close_all, finish_cleanup, preserve_error
from virtrig.devices.base import VirtualDevice
from virtrig.registry import DeviceRegistry
from virtrig.transport.base import TransportAddress


class DeviceLifecycleManager:
    """Controls start, stop, restart, availability, refusal, and disconnection for devices."""

    def __init__(self, registry: DeviceRegistry) -> None:
        self._registry = registry
        self._lock = asyncio.Lock()
        self._owner: asyncio.Task[object] | None = None

    @property
    def in_control(self) -> bool:
        return self._owner is not None and self._owner is asyncio.current_task()

    @asynccontextmanager
    async def control(self, *, wait: bool = False) -> AsyncIterator[None]:
        """Exclude competing controls and registry changes during a transaction."""
        if self.in_control or any(d.in_callback for d in self._registry.all()):
            raise RuntimeError("Cannot re-enter lifecycle control from a device callback")
        if not wait and self._lock.locked():
            raise RuntimeError("A device lifecycle operation is already in progress")
        async with self._lock:
            self._owner = asyncio.current_task()
            self._registry._changing = True
            try:
                yield
            finally:
                self._registry._changing = False
                self._owner = None

    async def start_all(
        self, *, initialize: Callable[[], Awaitable[None]] | None = None
    ) -> dict[str, TransportAddress]:
        """Roll back only resources acquired in this call, including initialization."""
        async with self.control():
            owned: list[VirtualDevice] = []
            addresses: dict[str, TransportAddress] = {}
            try:
                for device in self._registry.all():
                    was_running = device.is_running
                    addr = await device.start()
                    if not was_running:
                        owned.append(device)
                    addresses[device.device_id] = addr
                if initialize is not None:
                    await initialize()
            except BaseException as exc:
                with preserve_error(exc):
                    await finish_cleanup(close_all(*(d.stop for d in reversed(owned))))
                raise
            return addresses

    async def stop_all(self, *, exclude: frozenset[VirtualDevice] = frozenset()) -> None:
        """Drain devices, optionally preserving owners from before a failed handoff."""
        async with self.control(wait=True):
            devices = (d for d in reversed(self._registry.all()) if d not in exclude)
            await finish_cleanup(close_all(*(d.stop for d in devices if d.needs_cleanup)))

    async def start_device(self, device_id: str) -> TransportAddress:
        async with self.control():
            device = self._registry.get(device_id)
            return await device.start()

    async def stop_device(self, device_id: str) -> None:
        async with self.control():
            device = self._registry.get(device_id)
            await device.stop()

    async def restart_device(self, device_id: str) -> TransportAddress:
        async with self.control():
            device = self._registry.get(device_id)
            await device.stop()
            return await device.start()

    async def set_available(
        self,
        device_id: str | None,
        available: bool,
        *,
        disconnect_existing: bool = True,
    ) -> None:
        async with self.control():
            targets = (
                [self._registry.get(device_id)] if device_id is not None else self._registry.all()
            )
            for device in targets:
                await device.set_available(available, disconnect_existing=disconnect_existing)

    async def set_refusing_connections(
        self,
        device_id: str | None,
        refusing: bool,
    ) -> None:
        async with self.control():
            targets = (
                [self._registry.get(device_id)] if device_id is not None else self._registry.all()
            )
            for device in targets:
                await device.set_refusing_connections(refusing)

    async def disconnect_clients(self, device_id: str | None = None, *, abrupt: bool = True) -> int:
        async with self.control():
            targets = (
                [self._registry.get(device_id)] if device_id is not None else self._registry.all()
            )
            total = 0
            for device in targets:
                total += await device.disconnect_all(abrupt=abrupt)
            return total

    def get_address(self, device_id: str) -> TransportAddress:
        device = self._registry.get(device_id)
        if device.address is None:
            raise RuntimeError(f"Device {device_id!r} is not currently running")
        return device.address
