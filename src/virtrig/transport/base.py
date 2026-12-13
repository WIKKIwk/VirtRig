"""Abstract transport interfaces for VirtRig virtual devices."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from virtrig._cleanup import close_all


@dataclass(frozen=True, slots=True)
class TransportAddress:
    """Bound endpoint address for a running transport."""

    host: str
    port: int

    def as_tuple(self) -> tuple[str, int]:
        return (self.host, self.port)

    def __str__(self) -> str:
        if self.port == 0 and (
            self.host.startswith("/")
            or "://" in self.host
            or self.host.upper().startswith(("COM", "\\\\.\\COM"))
        ):
            return self.host
        return f"{self.host}:{self.port}"


@dataclass(frozen=True, slots=True)
class ConnectionContext:
    """Metadata describing an active client connection."""

    connection_id: str
    device_id: str
    peer_address: str
    request_count: int = 0


class ClientConnection(ABC):
    """Abstract bidirectional byte stream representing one connected client."""

    @property
    @abstractmethod
    def connection_id(self) -> str:
        """Unique identifier for this connection."""

    @property
    @abstractmethod
    def peer_address(self) -> str:
        """Human-readable remote endpoint address."""

    @abstractmethod
    async def read_frame(self) -> bytes | None:
        """Read the next complete frame or return None on clean EOF."""

    @abstractmethod
    async def send_bytes(self, data: bytes) -> None:
        """Write raw bytes to the client stream and flush."""

    @abstractmethod
    async def close(self, *, abrupt: bool = False) -> None:
        """Close the client connection gracefully or abruptly."""

    @property
    @abstractmethod
    def is_closing(self) -> bool:
        """Return True if the connection is already closed or closing."""


ConnectionHandler = Callable[[ClientConnection], Awaitable[None]]


async def close_session(
    task: asyncio.Task[None] | None, connection: ClientConnection | None, *, abrupt: bool
) -> None:
    """Drain a single-session transport even when its task never ran."""
    if task is not None:
        task.cancel()

    async def disconnect() -> None:
        if connection is not None:
            await connection.close(abrupt=abrupt)

    async def join() -> None:
        if task is not None:
            (result,) = await asyncio.gather(task, return_exceptions=True)
            if isinstance(result, Exception):
                raise result

    await close_all(disconnect, join)


class Transport(ABC):
    """Abstract server-side transport owned by a VirtualDevice."""

    @property
    @abstractmethod
    def address(self) -> TransportAddress | None:
        """Return the bound address once started, or None if stopped."""

    @property
    @abstractmethod
    def available(self) -> bool:
        """Return True if the transport currently accepts client connections."""

    @property
    def refusing_connections(self) -> bool:
        """Return True if the OS listener has been stopped to produce connection refusal."""
        return False

    @property
    @abstractmethod
    def active_connection_count(self) -> int:
        """Return the number of currently active client connections."""

    @abstractmethod
    async def start(self, on_connection: ConnectionHandler) -> TransportAddress:
        """Start listening for client connections and return the bound address."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop listening and close all active connections cleanly."""

    @abstractmethod
    async def set_available(self, available: bool, *, disconnect_existing: bool = True) -> None:
        """Toggle device availability (rejecting new connections after accept when unavailable)."""

    async def set_refusing_connections(self, refusing: bool) -> None:
        """Stop/restart the OS listener so clients receive true OS-level connection refusal."""
        raise NotImplementedError(
            f"Transport {type(self).__name__} does not support OS-level connection refusal"
        )

    @abstractmethod
    async def disconnect_all(self, *, abrupt: bool = True) -> int:
        """Close all currently active client connections. Returns number closed."""

    def metadata(self) -> dict[str, Any]:
        """Return diagnostic metadata for observability."""
        addr = self.address
        return {
            "address": str(addr) if addr else None,
            "available": self.available,
            "refusing_connections": self.refusing_connections,
            "active_connections": self.active_connection_count,
        }
