"""Real local TCP server transport built on standard-library asyncio."""

from __future__ import annotations

import asyncio
import contextlib
import sys
from itertools import count

from virtrig.events import EventBus
from virtrig.transport.base import (
    ClientConnection,
    ConnectionHandler,
    Transport,
    TransportAddress,
)
from virtrig.transport.framing import FrameCodec


class TcpClientConnection(ClientConnection):
    """Wraps an asyncio StreamReader/StreamWriter pair with serialized writes."""

    def __init__(
        self,
        connection_id: str,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        framer: FrameCodec,
    ) -> None:
        self._connection_id = connection_id
        self._reader = reader
        self._writer = writer
        self._framer = framer
        self._write_lock = asyncio.Lock()
        peer = writer.get_extra_info("peername")
        self._peer_address = f"{peer[0]}:{peer[1]}" if isinstance(peer, tuple) else str(peer)
        self._closed = False

    @property
    def connection_id(self) -> str:
        return self._connection_id

    @property
    def peer_address(self) -> str:
        return self._peer_address

    @property
    def is_closing(self) -> bool:
        return self._closed or self._writer.is_closing()

    async def read_frame(self) -> bytes | None:
        return await self._framer.read_frame(self._reader)

    async def send_bytes(self, data: bytes) -> None:
        async with self._write_lock:
            if self.is_closing:
                return
            self._writer.write(data)
            await self._writer.drain()

    async def close(self, *, abrupt: bool = False) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if abrupt:
                self._writer.transport.abort()
            else:
                self._writer.close()
                with contextlib.suppress(ConnectionError, OSError, asyncio.CancelledError):
                    await self._writer.wait_closed()
        except Exception:
            pass


class AsyncioTcpTransport(Transport):
    """Asyncio TCP socket transport supporting ephemeral ports, refusal, and clean teardown."""

    def __init__(
        self,
        *,
        device_id: str,
        host: str,
        port: int,
        framer: FrameCodec,
        event_bus: EventBus | None = None,
        available: bool = True,
    ) -> None:
        self._device_id = device_id
        self._host = host
        self._port = port
        self._framer = framer
        self._event_bus = event_bus
        self._available = available
        self._refusing_connections = False

        self._server: asyncio.AbstractServer | None = None
        self._bound_address: TransportAddress | None = None
        self._reserved_address: TransportAddress | None = None
        self._handler: ConnectionHandler | None = None
        self._conn_seq = count(1)
        self._active_connections: dict[str, TcpClientConnection] = {}
        self._connection_tasks: set[asyncio.Task[None]] = set()
        self._lifecycle_lock = asyncio.Lock()

    @property
    def address(self) -> TransportAddress | None:
        return self._bound_address or self._reserved_address

    @property
    def available(self) -> bool:
        return self._available and not self._refusing_connections

    @property
    def refusing_connections(self) -> bool:
        return self._refusing_connections

    @property
    def active_connection_count(self) -> int:
        return len(self._active_connections)

    async def start(self, on_connection: ConnectionHandler) -> TransportAddress:
        async with self._lifecycle_lock:
            if self._server is not None and self._bound_address is not None:
                return self._bound_address

            self._handler = on_connection
            self._refusing_connections = False
            addr = await self._bind_listener(self._host, self._port)
            self._reserved_address = addr
            return addr

    async def _bind_listener(self, host: str, port: int) -> TransportAddress:
        stream_limit = max(65536, self._framer.max_frame_bytes + 1024)
        reuse_address = sys.platform != "win32"
        self._server = await asyncio.start_server(
            self._handle_client,
            host=host,
            port=port,
            limit=stream_limit,
            reuse_address=reuse_address,
        )
        sockets = self._server.sockets
        if not sockets:
            raise RuntimeError(f"TCP transport for {self._device_id!r} failed to bind any socket")
        sockname = sockets[0].getsockname()
        self._bound_address = TransportAddress(host=str(sockname[0]), port=int(sockname[1]))
        return self._bound_address

    async def _close_listener_and_connections(self, *, abrupt: bool) -> None:
        if self._server is not None:
            self._server.close()

        # Cancel active connection tasks FIRST so sleeping delays/timeouts/streams exit promptly.
        tasks = list(self._connection_tasks)
        for task in tasks:
            if not task.done():
                task.cancel()

        await self.disconnect_all(abrupt=abrupt)

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._connection_tasks.clear()
        self._active_connections.clear()

        if self._server is not None:
            await self._server.wait_closed()
            self._server = None
        self._bound_address = None

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            self._refusing_connections = False
            await self._close_listener_and_connections(abrupt=False)
            self._reserved_address = None

    async def set_available(self, available: bool, *, disconnect_existing: bool = True) -> None:
        previous = self._available
        self._available = available
        if not available and disconnect_existing:
            await self.disconnect_all(abrupt=True)
        if previous != available and self._event_bus is not None:
            self._event_bus.emit(
                "device.available" if available else "device.unavailable",
                device_id=self._device_id,
                data={"available": available},
            )

    async def set_refusing_connections(self, refusing: bool) -> None:
        """Stop the listening socket to produce true OS-level ``ConnectionRefusedError``,
        or re-bind the previously assigned ``(host, port)`` on recovery.
        """
        async with self._lifecycle_lock:
            if refusing == self._refusing_connections:
                return
            if refusing:
                if self._bound_address is not None:
                    self._reserved_address = self._bound_address
                self._refusing_connections = True
                await self._close_listener_and_connections(abrupt=True)
                if self._event_bus is not None:
                    self._event_bus.emit(
                        "device.connection_refused",
                        device_id=self._device_id,
                        data={
                            "refusing": True,
                            "address": str(self._reserved_address)
                            if self._reserved_address
                            else None,
                        },
                    )
            else:
                target = self._reserved_address or TransportAddress(self._host, self._port)
                await self._bind_listener(target.host, target.port)
                self._refusing_connections = False
                if self._event_bus is not None:
                    self._event_bus.emit(
                        "device.connection_refused_cleared",
                        device_id=self._device_id,
                        data={"refusing": False, "address": str(self._bound_address)},
                    )

    async def disconnect_all(self, *, abrupt: bool = True) -> int:
        connections = list(self._active_connections.values())
        for conn in connections:
            await conn.close(abrupt=abrupt)
        return len(connections)

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        conn_id = f"{self._device_id}-conn-{next(self._conn_seq)}"
        conn = TcpClientConnection(conn_id, reader, writer, self._framer)

        if not self._available:
            if self._event_bus is not None:
                self._event_bus.emit(
                    "connection.rejected",
                    device_id=self._device_id,
                    connection_id=conn_id,
                    data={"peer": conn.peer_address, "reason": "device_unavailable"},
                )
            await conn.close(abrupt=True)
            return

        current_task = asyncio.current_task()
        if current_task is not None:
            self._connection_tasks.add(current_task)
        self._active_connections[conn_id] = conn

        try:
            if self._handler is not None:
                await self._handler(conn)
        except asyncio.CancelledError:
            pass
        finally:
            self._active_connections.pop(conn_id, None)
            await conn.close(abrupt=False)
            if current_task is not None:
                self._connection_tasks.discard(current_task)
