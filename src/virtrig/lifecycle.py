"""Device lifecycle manager guaranteeing clean startup, control, and leak-free shutdown."""

from __future__ import annotations

import asyncio
import logging

from virtrig.devices.base import VirtualDevice
from virtrig.registry import DeviceRegistry
from virtrig.transport.base import TransportAddress

_LOGGER = logging.getLogger("virtrig.lifecycle")


class DeviceLifecycleManager:
    """Controls start, stop, restart, availability, refusal, and disconnection for devices."""

    def __init__(self, registry: DeviceRegistry) -> None:
        self._registry = registry

    async def start_all(self) -> dict[str, TransportAddress]:
        """Start all registered devices; roll back cleanly if any device fails to bind."""
        started: list[VirtualDevice] = []
        addresses: dict[str, TransportAddress] = {}
        try:
            for device in self._registry.all():
                addr = await device.start()
                started.append(device)
                addresses[device.device_id] = addr
        except Exception:
            for dev in reversed(started):
                await dev.stop()
            raise
        return addresses

    async def stop_all(self) -> None:
        """Stop all registered devices and log any unexpected shutdown errors."""
        devices = list(reversed(self._registry.all()))
        if not devices:
            return
        results = await asyncio.gather(*(dev.stop() for dev in devices), return_exceptions=True)
        for dev, result in zip(devices, results, strict=True):
            if isinstance(result, Exception):
                _LOGGER.error("Error stopping device %s: %s", dev.device_id, result)

    async def start_device(self, device_id: str) -> TransportAddress:
        device = self._registry.get(device_id)
        return await device.start()

    async def stop_device(self, device_id: str) -> None:
        device = self._registry.get(device_id)
        await device.stop()

    async def restart_device(self, device_id: str) -> TransportAddress:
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
        targets = [self._registry.get(device_id)] if device_id is not None else self._registry.all()
        for device in targets:
            await device.set_available(available, disconnect_existing=disconnect_existing)

    async def set_refusing_connections(
        self,
        device_id: str | None,
        refusing: bool,
    ) -> None:
        targets = [self._registry.get(device_id)] if device_id is not None else self._registry.all()
        for device in targets:
            await device.set_refusing_connections(refusing)

    async def disconnect_clients(self, device_id: str | None = None, *, abrupt: bool = True) -> int:
        targets = [self._registry.get(device_id)] if device_id is not None else self._registry.all()
        total = 0
        for device in targets:
            total += await device.disconnect_all(abrupt=abrupt)
        return total

    def get_address(self, device_id: str) -> TransportAddress:
        device = self._registry.get(device_id)
        if device.address is None:
            raise RuntimeError(f"Device {device_id!r} is not currently running")
        return device.address
