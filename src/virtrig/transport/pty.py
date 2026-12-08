"""POSIX pseudo-terminal (PTY) transport built purely on the Python standard library.

Supported platforms: Linux and macOS (POSIX).
Explicitly unsupported on Windows due to Windows kernel-mode virtual COM driver
signing (WHQL) constraints; use ``tcp`` transport with ``modbus_rtu`` framing or
Linux/WSL containers on Windows.
"""

from __future__ import annotations

import asyncio
import contextlib
import errno
import os
import sys
from itertools import count
from pathlib import Path
from typing import Any

from virtrig.events import EventBus
from virtrig.transport.base import (
    ClientConnection,
    ConnectionHandler,
    Transport,
    TransportAddress,
)
from virtrig.transport.framing import FrameCodec


class PtyClientConnection(ClientConnection):
    """Logical serial session backed by a POSIX PTY master file descriptor."""

    def __init__(
        self,
        *,
        connection_id: str,
        peer_path: str,
        master_fd: int,
        reader: asyncio.StreamReader,
        framer: FrameCodec,
    ) -> None:
        self._connection_id = connection_id
        self._peer_path = peer_path
        self._master_fd = master_fd
        self._reader = reader
        self._framer = framer
        self._write_lock = asyncio.Lock()
        self._closed = False

    @property
    def connection_id(self) -> str:
        return self._connection_id

    @property
    def peer_address(self) -> str:
        return self._peer_path

    @property
    def is_closing(self) -> bool:
        return self._closed

    async def read_frame(self) -> bytes | None:
        if self._closed:
            return None
        return await self._framer.read_frame(self._reader)

    async def send_bytes(self, data: bytes) -> None:
        if not data:
            return
        async with self._write_lock:
            if self._closed:
                return
            view = memoryview(data)
            written = 0
            while written < len(data):
                if self._closed:
                    return
                try:
                    n = os.write(self._master_fd, view[written:])
                    if n == 0:
                        raise OSError("PTY master write returned 0 bytes")
                    written += n
                except BlockingIOError:
                    await asyncio.sleep(0.001)

    async def close(self, *, abrupt: bool = False) -> None:
        if self._closed:
            return
        self._closed = True
        self._reader.feed_eof()


class PosixPtyTransport(Transport):
    """POSIX PTY transport exposing a real OS device node (``/dev/pts/N``, ``/dev/ttysNNN``).

    Does NOT emulate electrical RS-232/RS-485 properties (baud timing, parity
    framing errors, RTS/CTS line toggles, or Modbus RTU t3.5 silence windows).
    """

    def __init__(
        self,
        *,
        device_id: str,
        framer: FrameCodec,
        symlink: str | None = None,
        event_bus: EventBus | None = None,
        available: bool = True,
    ) -> None:
        if sys.platform == "win32":
            raise RuntimeError(
                "PosixPtyTransport is only supported on POSIX systems (Linux/macOS). "
                "Virtual COM ports on Windows require signed kernel drivers (WHQL); "
                "use transport type 'tcp' (e.g., Modbus RTU-over-TCP) or Linux/WSL instead."
            )
        if symlink is not None and (not isinstance(symlink, str) or not symlink.strip()):
            raise ValueError(
                "PosixPtyTransport option 'symlink' must be a non-empty string when provided"
            )
        self._device_id = device_id
        self._framer = framer
        self._symlink_target = Path(symlink.strip()) if symlink is not None else None
        self._created_symlink = False
        self._event_bus = event_bus
        self._available = available

        self._master_fd: int | None = None
        self._slave_fd: int | None = None
        self._slave_path: str | None = None
        self._bound_address: TransportAddress | None = None
        self._handler: ConnectionHandler | None = None
        self._reader: asyncio.StreamReader | None = None
        self._active_conn: PtyClientConnection | None = None
        self._session_task: asyncio.Task[None] | None = None
        self._conn_seq = count(1)
        self._lifecycle_lock = asyncio.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def slave_path(self) -> str | None:
        """Return the OS-allocated PTY slave device path (e.g., ``/dev/ttys004``)."""
        return self._slave_path

    @property
    def symlink_path(self) -> str | None:
        """Return the configured symlink path if created, else None."""
        return str(self._symlink_target) if self._created_symlink and self._symlink_target else None

    @property
    def address(self) -> TransportAddress | None:
        return self._bound_address

    @property
    def available(self) -> bool:
        return self._available

    @property
    def active_connection_count(self) -> int:
        return 1 if self._active_conn is not None and not self._active_conn.is_closing else 0

    def metadata(self) -> dict[str, Any]:
        meta = super().metadata()
        meta["slave_path"] = self._slave_path
        meta["symlink_path"] = self.symlink_path
        return meta

    async def start(self, on_connection: ConnectionHandler) -> TransportAddress:
        if sys.platform == "win32":
            raise RuntimeError("PosixPtyTransport is not supported on Windows")

        import pty
        import tty

        async with self._lifecycle_lock:
            if self._master_fd is not None and self._bound_address is not None:
                return self._bound_address

            self._handler = on_connection
            self._loop = asyncio.get_running_loop()

            master_fd, slave_fd = pty.openpty()
            created_symlink = False
            try:
                tty.setraw(slave_fd)
                os.set_blocking(master_fd, False)
                slave_path = os.ttyname(slave_fd)

                display_path = slave_path
                if self._symlink_target is not None:
                    self._symlink_target.parent.mkdir(parents=True, exist_ok=True)
                    if self._symlink_target.is_symlink():
                        self._symlink_target.unlink()
                    elif self._symlink_target.exists():
                        raise FileExistsError(
                            f"Refusing to overwrite existing non-symlink path "
                            f"{self._symlink_target} for PTY device {self._device_id!r}"
                        )
                    os.symlink(slave_path, self._symlink_target)
                    created_symlink = True
                    display_path = str(self._symlink_target)
            except Exception:
                if created_symlink and self._symlink_target is not None:
                    with contextlib.suppress(OSError):
                        if self._symlink_target.is_symlink():
                            self._symlink_target.unlink()
                with contextlib.suppress(OSError):
                    os.close(master_fd)
                with contextlib.suppress(OSError):
                    os.close(slave_fd)
                raise

            self._master_fd = master_fd
            self._slave_fd = slave_fd
            self._slave_path = slave_path
            self._created_symlink = created_symlink

            self._bound_address = TransportAddress(host=display_path, port=0)
            self._loop.add_reader(master_fd, self._on_master_readable)
            self._spawn_session()
            return self._bound_address

    def _spawn_session(self) -> None:
        if self._master_fd is None or self._bound_address is None or self._handler is None:
            return
        stream_limit = max(64, self._framer.max_frame_bytes + 64)
        self._reader = asyncio.StreamReader(limit=stream_limit)
        conn_id = f"{self._device_id}-pty-{next(self._conn_seq)}"
        conn = PtyClientConnection(
            connection_id=conn_id,
            peer_path=self._bound_address.host,
            master_fd=self._master_fd,
            reader=self._reader,
            framer=self._framer,
        )
        self._active_conn = conn
        self._session_task = asyncio.create_task(self._run_session(conn))

    async def _run_session(self, conn: PtyClientConnection) -> None:
        try:
            if self._handler is not None:
                await self._handler(conn)
        except asyncio.CancelledError:
            pass
        finally:
            await conn.close(abrupt=False)
            if self._active_conn is conn:
                self._active_conn = None

    def _on_master_readable(self) -> None:
        if self._master_fd is None:
            return
        while True:
            try:
                chunk = os.read(self._master_fd, 4096)
            except BlockingIOError:
                break
            except OSError as exc:
                if exc.errno in (errno.EIO, errno.EBADF):
                    if (
                        self._active_conn is not None
                        and not self._active_conn.is_closing
                        and self._reader is not None
                    ):
                        self._reader.feed_eof()
                    if self._loop is not None:
                        with contextlib.suppress(Exception):
                            self._loop.remove_reader(self._master_fd)
                break
            if not chunk:
                break
            if (
                self._available
                and self._active_conn is not None
                and not self._active_conn.is_closing
                and self._reader is not None
            ):
                self._reader.feed_data(chunk)

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            # Remove reader BEFORE feeding EOF/closing so queued callbacks cannot
            # call StreamReader.feed_data() after feed_eof().
            if self._master_fd is not None and self._loop is not None:
                with contextlib.suppress(Exception):
                    self._loop.remove_reader(self._master_fd)

            task = self._session_task
            self._session_task = None
            if task is not None and not task.done():
                task.cancel()

            if self._active_conn is not None:
                await self._active_conn.close(abrupt=False)
                self._active_conn = None

            if task is not None:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

            if self._master_fd is not None:
                with contextlib.suppress(OSError):
                    os.close(self._master_fd)
                self._master_fd = None

            if self._slave_fd is not None:
                with contextlib.suppress(OSError):
                    os.close(self._slave_fd)
                self._slave_fd = None

            if self._created_symlink and self._symlink_target is not None:
                with contextlib.suppress(OSError):
                    if self._symlink_target.is_symlink():
                        self._symlink_target.unlink()
                self._created_symlink = False

            self._reader = None
            self._slave_path = None
            self._bound_address = None

    async def set_available(self, available: bool, *, disconnect_existing: bool = True) -> None:
        previous = self._available
        self._available = available
        if not available and disconnect_existing:
            await self.disconnect_all(abrupt=True)
        elif available and self._master_fd is not None and self._active_conn is None:
            self._spawn_session()
        if previous != available and self._event_bus is not None:
            self._event_bus.emit(
                "device.available" if available else "device.unavailable",
                device_id=self._device_id,
                data={"available": available},
            )

    async def disconnect_all(self, *, abrupt: bool = True) -> int:
        if self._active_conn is None:
            return 0
        conn = self._active_conn
        self._active_conn = None
        await conn.close(abrupt=abrupt)
        task = self._session_task
        self._session_task = None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        return 1
