"""Real local TCP server transport built on standard-library asyncio."""

from __future__ import annotations

import asyncio
import logging
import sys
import weakref
from functools import partial
from itertools import count

from virtrig._cleanup import close_all, finish_cleanup, preserve_error, spawn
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
        if abrupt:
            self._writer.transport.abort()
            return
        try:
            self._writer.close()
            async with asyncio.timeout(1.0):
                await self._writer.wait_closed()
        except (TimeoutError, OSError):
            self._writer.transport.abort()
        except BaseException as exc:
            with preserve_error(exc):
                self._writer.transport.abort()
            raise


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
        stream_limit = max(64, self._framer.max_frame_bytes + 64)
        reuse_address = sys.platform != "win32"

        def accepted(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            # Register ownership synchronously. A task cancelled before its first
            # instruction cannot run a finally block to close an accepted socket.
            listener = server_ref()
            if listener is None or self._server is not listener or not listener.is_serving():
                writer.transport.abort()
                return
            conn_id = f"{self._device_id}-conn-{next(self._conn_seq)}"
            conn = TcpClientConnection(conn_id, reader, writer, self._framer)
            self._active_connections[conn_id] = conn
            try:
                task = spawn(self._handle_client(conn))
            except BaseException:
                self._active_connections.pop(conn_id, None)
                writer.transport.abort()
                raise
            self._connection_tasks.add(task)
            task.add_done_callback(self._connection_done)

        server = await asyncio.start_server(
            accepted,
            host=host,
            port=port,
            limit=stream_limit,
            reuse_address=reuse_address,
            start_serving=False,
        )
        # The server owns its protocol factory. The callback must not keep
        # that server and the entire event history alive after close.
        server_ref = weakref.ref(server)
        self._server = server
        try:
            sockets = server.sockets
            if not sockets:
                raise RuntimeError(f"TCP transport for {self._device_id!r} failed to bind")
            sockname = sockets[0].getsockname()
            self._bound_address = TransportAddress(host=str(sockname[0]), port=int(sockname[1]))
            await server.start_serving()
            return self._bound_address
        except BaseException as exc:
            with preserve_error(exc):
                await finish_cleanup(self._close_listener_and_connections(abrupt=True))
            raise

    def _connection_done(self, task: asyncio.Task[None]) -> None:
        self._connection_tasks.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            logging.getLogger(__name__).error("TCP connection failed", exc_info=error)

    async def _close_listener_and_connections(self, *, abrupt: bool) -> None:
        server = self._server
        tasks = list(self._connection_tasks)

        async def close_listener() -> None:
            if server is not None:
                server.close()
            self._server = None
            self._bound_address = None

        async def disconnect() -> None:
            for task in tasks:
                task.cancel()
            await self.disconnect_all(abrupt=abrupt)

        async def join() -> None:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            self._connection_tasks.difference_update(tasks)
            self._active_connections.clear()
            failures = [error for error in results if isinstance(error, Exception)]
            if failures:
                raise ExceptionGroup("TCP connection cleanup failed", failures)

        async def wait_closed() -> None:
            if server is not None and self._server is None:
                await server.wait_closed()

        await close_all(close_listener, disconnect, join, wait_closed)

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            self._refusing_connections = False
            self._reserved_address = None
            try:
                await finish_cleanup(self._close_listener_and_connections(abrupt=False))
            finally:
                self._handler = None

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
                await finish_cleanup(self._close_listener_and_connections(abrupt=True))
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
                if self._reserved_address is None:
                    self._refusing_connections = False
                    return
                target = self._reserved_address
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
        await close_all(*(partial(conn.close, abrupt=abrupt) for conn in connections))
        return len(connections)

    async def _handle_client(self, conn: TcpClientConnection) -> None:
        try:
            if not self._available:
                if self._event_bus is not None:
                    self._event_bus.emit(
                        "connection.rejected",
                        device_id=self._device_id,
                        connection_id=conn.connection_id,
                        data={"peer": conn.peer_address, "reason": "device_unavailable"},
                    )
                await conn.close(abrupt=True)
                return
            if self._handler is not None:
                await self._handler(conn)
        finally:
            self._active_connections.pop(conn.connection_id, None)
            await conn.close(abrupt=False)
