"""External OS serial port attachment transport (zero external runtime dependencies).

Attaches VirtRig to an **existing, user-configured** OS serial endpoint so unmodified
applications can communicate through Level 2 or Level 3 OS-enumerated virtual ports:
- Linux ``dummy_hcd`` + ``configfs`` USB CDC ACM gadget side (``/dev/ttyGS0`` ->
  apps auto-discover ``/dev/ttyACM0`` with USB VID/PID/serial metadata)
- Linux ``tty0tty`` null-modem endpoint (``/dev/tnt0`` -> apps open ``/dev/tnt1``)
- POSIX external PTY pair (e.g., ``socat``)
- Windows user-installed WHQL-signed virtual COM pair (e.g., ``COM20`` <-> ``COM21``
  via SerialLoom, Eltima, FabulaTech, or HHD)

Security & resource ownership contract:
- Requires an explicit ``port`` path; never auto-probes or hijacks physical hardware.
- Never installs drivers, loads kernel modules, or unlinks external device nodes.
- Uses Python stdlib only (POSIX ``termios`` / ``os.open`` on Linux/macOS; Win32
  ``ctypes`` ``CreateFileW`` / ``SetCommState`` / ``SetCommTimeouts`` on Windows).
"""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import errno
import os
import re
import sys
import threading
from itertools import count
from typing import Any

from virtrig._cleanup import finish_cleanup, preserve_error, spawn
from virtrig.events import EventBus
from virtrig.transport.base import (
    ClientConnection,
    ConnectionHandler,
    Transport,
    TransportAddress,
    close_session,
)
from virtrig.transport.framing import FrameCodec

_WIN_COM_RE = re.compile(r"^(?:\\\\\.\\)?(COM[1-9][0-9]*)$", re.IGNORECASE)
_VALID_BYTESIZES = (5, 6, 7, 8)
_VALID_PARITIES = ("N", "E", "O")
_VALID_STOPBITS = (1, 2)


def normalize_windows_com_port(port: str) -> str:
    """Normalize ``COM10`` -> ``\\\\.\\COM10`` as required by Win32 ``CreateFileW``."""
    stripped = port.strip()
    match = _WIN_COM_RE.match(stripped)
    if match:
        return f"\\\\.\\{match.group(1).upper()}"
    return stripped


def _configure_posix_serial(
    fd: int,
    *,
    baudrate: int,
    bytesize: int,
    parity: str,
    stopbits: int,
) -> None:
    import termios
    import tty

    tty.setraw(fd)
    attrs = termios.tcgetattr(fd)
    cflag = attrs[2]
    cflag &= ~(termios.CSIZE | termios.PARENB | termios.PARODD | termios.CSTOPB)
    size_map = {
        5: termios.CS5,
        6: termios.CS6,
        7: termios.CS7,
        8: termios.CS8,
    }
    cflag |= size_map[bytesize] | termios.CREAD | termios.CLOCAL
    if parity == "E":
        cflag |= termios.PARENB
    elif parity == "O":
        cflag |= termios.PARENB | termios.PARODD
    if stopbits == 2:
        cflag |= termios.CSTOPB
    attrs[2] = cflag

    baud_const = getattr(termios, f"B{baudrate}", None)
    if isinstance(baud_const, int):
        attrs[4] = baud_const
        attrs[5] = baud_const

    termios.tcsetattr(fd, termios.TCSANOW, attrs)


class _Win32DCB(ctypes.Structure):
    _fields_ = [
        ("DCBlength", ctypes.c_uint32),
        ("BaudRate", ctypes.c_uint32),
        ("fFlags", ctypes.c_uint32),
        ("wReserved", ctypes.c_uint16),
        ("XonLim", ctypes.c_uint16),
        ("XoffLim", ctypes.c_uint16),
        ("ByteSize", ctypes.c_uint8),
        ("Parity", ctypes.c_uint8),
        ("StopBits", ctypes.c_uint8),
        ("XonChar", ctypes.c_char),
        ("XoffChar", ctypes.c_char),
        ("ErrorChar", ctypes.c_char),
        ("EofChar", ctypes.c_char),
        ("EvtChar", ctypes.c_char),
        ("wReserved1", ctypes.c_uint16),
    ]


class _Win32CommTimeouts(ctypes.Structure):
    _fields_ = [
        ("ReadIntervalTimeout", ctypes.c_uint32),
        ("ReadTotalTimeoutMultiplier", ctypes.c_uint32),
        ("ReadTotalTimeoutConstant", ctypes.c_uint32),
        ("WriteTotalTimeoutMultiplier", ctypes.c_uint32),
        ("WriteTotalTimeoutConstant", ctypes.c_uint32),
    ]


def _configure_kernel32_prototypes(kernel32: Any) -> None:
    """Configure explicit 64-bit-safe ctypes prototypes on Win32 ``kernel32`` functions.

    Without explicit ``restype = ctypes.c_void_p`` on ``CreateFileW``, 64-bit Windows
    truncates ``HANDLE`` return values to 32-bit signed ``c_int``, breaking both
    ``INVALID_HANDLE_VALUE`` checks and handles above 2^31.
    """
    kernel32.CreateFileW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    kernel32.CreateFileW.restype = ctypes.c_void_p

    kernel32.GetCommState.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.GetCommState.restype = ctypes.c_int

    kernel32.SetCommState.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.SetCommState.restype = ctypes.c_int

    kernel32.SetCommTimeouts.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.SetCommTimeouts.restype = ctypes.c_int

    kernel32.ReadFile.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_void_p,
    ]
    kernel32.ReadFile.restype = ctypes.c_int

    kernel32.WriteFile.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_void_p,
    ]
    kernel32.WriteFile.restype = ctypes.c_int

    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int

    kernel32.GetLastError.argtypes = []
    kernel32.GetLastError.restype = ctypes.c_uint32

    cancel_io_ex = getattr(kernel32, "CancelIoEx", None)
    if cancel_io_ex is not None:
        cancel_io_ex.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        cancel_io_ex.restype = ctypes.c_int


class _PosixSerialConnection(ClientConnection):
    """Logical serial session backed by a POSIX serial file descriptor."""

    def __init__(
        self,
        *,
        connection_id: str,
        peer_path: str,
        fd: int,
        reader: asyncio.StreamReader,
        framer: FrameCodec,
    ) -> None:
        self._connection_id = connection_id
        self._peer_path = peer_path
        self._fd = fd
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
                    n = os.write(self._fd, view[written:])
                    if n == 0:
                        raise OSError("Serial port write returned 0 bytes")
                    written += n
                except BlockingIOError:
                    await asyncio.sleep(0.001)

    async def close(self, *, abrupt: bool = False) -> None:
        if self._closed:
            return
        self._closed = True
        self._reader.feed_eof()


class _Win32SerialConnection(ClientConnection):
    """Logical serial session backed by a Win32 COM handle."""

    def __init__(
        self,
        *,
        connection_id: str,
        peer_path: str,
        handle: int,
        reader: asyncio.StreamReader,
        framer: FrameCodec,
    ) -> None:
        self._connection_id = connection_id
        self._peer_path = peer_path
        self._handle = handle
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
            # Cancellation does not stop a native write. Join it before CloseHandle.
            await finish_cleanup(asyncio.to_thread(self._write_sync, data))

    def _write_sync(self, data: bytes) -> None:
        windll = getattr(ctypes, "windll", None)
        assert windll is not None
        kernel32 = windll.kernel32
        written = ctypes.c_uint32(0)
        ok = kernel32.WriteFile(
            ctypes.c_void_p(self._handle),
            data,
            len(data),
            ctypes.byref(written),
            None,
        )
        if not ok:
            raise OSError(f"Win32 WriteFile failed on {self._peer_path}")

    async def close(self, *, abrupt: bool = False) -> None:
        if self._closed:
            return
        self._closed = True
        self._reader.feed_eof()


def _parse_int_option(name: str, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Invalid serial {name} {value!r}; must be an integer")
    return value


class SerialPortTransport(Transport):
    """Attach VirtRig to an existing user-configured OS serial port (POSIX or Windows COMx)."""

    def __init__(
        self,
        *,
        device_id: str,
        port: str,
        framer: FrameCodec,
        baudrate: int = 115200,
        bytesize: int = 8,
        parity: str = "N",
        stopbits: int = 1,
        event_bus: EventBus | None = None,
        available: bool = True,
    ) -> None:
        if not isinstance(port, str) or not port.strip():
            raise ValueError(
                "SerialPortTransport requires an explicit transport option 'port' "
                "(non-empty string, e.g., '/dev/ttyGS0', '/dev/tnt0', or 'COM20')."
            )
        baudrate_int = _parse_int_option("baudrate", baudrate)
        if baudrate_int <= 0:
            raise ValueError(f"Invalid serial baudrate {baudrate_int!r}; must be > 0")
        bytesize_int = _parse_int_option("bytesize", bytesize)
        if bytesize_int not in _VALID_BYTESIZES:
            raise ValueError(
                f"Invalid serial bytesize {bytesize_int!r}; must be one of {_VALID_BYTESIZES}"
            )
        if not isinstance(parity, str) or parity.upper() not in _VALID_PARITIES:
            raise ValueError(f"Invalid serial parity {parity!r}; must be one of {_VALID_PARITIES}")
        parity_norm = parity.upper()
        stopbits_int = _parse_int_option("stopbits", stopbits)
        if stopbits_int not in _VALID_STOPBITS:
            raise ValueError(
                f"Invalid serial stopbits {stopbits_int!r}; must be one of {_VALID_STOPBITS}"
            )

        self._device_id = device_id
        self._port = port.strip()
        self._framer = framer
        self._baudrate = baudrate_int
        self._bytesize = bytesize_int
        self._parity = parity_norm
        self._stopbits = stopbits_int
        self._event_bus = event_bus
        self._available = available

        self._fd: int | None = None
        self._win_handle: int | None = None
        self._win_stop_event: threading.Event | None = None
        self._win_thread: threading.Thread | None = None

        self._bound_address: TransportAddress | None = None
        self._handler: ConnectionHandler | None = None
        self._reader: asyncio.StreamReader | None = None
        self._active_conn: ClientConnection | None = None
        self._session_task: asyncio.Task[None] | None = None
        self._conn_seq = count(1)
        self._lifecycle_lock = asyncio.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def port(self) -> str:
        return self._port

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
        meta["port"] = self._port
        meta["baudrate"] = self._baudrate
        meta["bytesize"] = self._bytesize
        meta["parity"] = self._parity
        meta["stopbits"] = self._stopbits
        return meta

    async def start(self, on_connection: ConnectionHandler) -> TransportAddress:
        async with self._lifecycle_lock:
            if self._bound_address is not None:
                return self._bound_address
            if self._win_handle is not None:
                raise RuntimeError("Serial port requires cleanup before restart")

            self._handler = on_connection
            self._loop = asyncio.get_running_loop()

            try:
                if sys.platform == "win32":
                    self._start_windows()
                else:
                    self._start_posix()

                self._bound_address = TransportAddress(host=self._port, port=0)
                self._spawn_session()
                if sys.platform == "win32":
                    self._start_windows_reader_thread()
                return self._bound_address
            except BaseException as exc:
                with preserve_error(exc):
                    await finish_cleanup(self._stop_locked())
                raise

    def _start_posix(self) -> None:
        flags = os.O_RDWR | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(self._port, flags)
        try:
            os.set_blocking(fd, False)
            _configure_posix_serial(
                fd,
                baudrate=self._baudrate,
                bytesize=self._bytesize,
                parity=self._parity,
                stopbits=self._stopbits,
            )
        except BaseException as exc:
            with preserve_error(exc):
                os.close(fd)
            raise
        self._fd = fd
        assert self._loop is not None
        self._loop.add_reader(fd, self._on_posix_readable)

    def _start_windows(self) -> None:
        windll = getattr(ctypes, "windll", None)
        assert windll is not None
        kernel32 = windll.kernel32
        _configure_kernel32_prototypes(kernel32)
        win_path = normalize_windows_com_port(self._port)
        generic_rw = 0xC0000000
        open_existing = 3
        invalid_handle = ctypes.c_void_p(-1).value
        handle = kernel32.CreateFileW(win_path, generic_rw, 0, None, open_existing, 0, None)
        if handle in (None, 0, -1, invalid_handle):
            err = kernel32.GetLastError()
            raise OSError(
                f"Failed to open Windows serial port {self._port!r} ({win_path}, "
                f"Win32 error={err}). Ensure the user-configured virtual COM port exists "
                f"and is not already open in another process."
            )
        self._win_handle = int(handle)
        try:
            dcb = _Win32DCB()
            dcb.DCBlength = ctypes.sizeof(_Win32DCB)
            if not kernel32.GetCommState(ctypes.c_void_p(handle), ctypes.byref(dcb)):
                raise OSError(f"GetCommState failed for {self._port!r}")
            dcb.BaudRate = self._baudrate
            dcb.ByteSize = self._bytesize
            dcb.Parity = {"N": 0, "O": 1, "E": 2}[self._parity]
            dcb.StopBits = 0 if self._stopbits == 1 else 2
            dcb.fFlags = 0x00000001  # fBinary=1, no software/hardware flow control
            if not kernel32.SetCommState(ctypes.c_void_p(handle), ctypes.byref(dcb)):
                raise OSError(f"SetCommState failed for {self._port!r}")

            # Use ReadTotalTimeoutConstant only (ReadIntervalTimeout=0) to avoid the
            # Windows inbox usbser.sys ReadIntervalTimeout premature-zero-read quirk.
            timeouts = _Win32CommTimeouts(0, 0, 50, 0, 1000)
            if not kernel32.SetCommTimeouts(ctypes.c_void_p(handle), ctypes.byref(timeouts)):
                raise OSError(f"SetCommTimeouts failed for {self._port!r}")
        except BaseException as exc:
            with preserve_error(exc):
                if not kernel32.CloseHandle(ctypes.c_void_p(handle)):
                    raise OSError("CloseHandle failed during serial setup") from exc
                self._win_handle = None
            raise

    def _start_windows_reader_thread(self) -> None:
        stop_event = threading.Event()
        self._win_stop_event = stop_event
        thread = threading.Thread(
            target=self._windows_read_loop,
            args=(stop_event,),
            name=f"virtrig-serial-{self._device_id}",
            daemon=True,
        )
        self._win_thread = thread
        thread.start()

    def _windows_read_loop(self, stop_event: threading.Event) -> None:
        windll = getattr(ctypes, "windll", None)
        assert windll is not None
        kernel32 = windll.kernel32
        buf = ctypes.create_string_buffer(4096)
        nread = ctypes.c_uint32(0)
        while not stop_event.is_set() and self._win_handle is not None:
            ok = kernel32.ReadFile(
                ctypes.c_void_p(self._win_handle),
                buf,
                4096,
                ctypes.byref(nread),
                None,
            )
            if not ok:
                break
            if nread.value > 0:
                chunk = buf.raw[: nread.value]
                if self._loop is not None and not self._loop.is_closed():
                    self._loop.call_soon_threadsafe(self._deliver_windows_chunk, stop_event, chunk)

    def _deliver_windows_chunk(self, source: threading.Event, chunk: bytes) -> None:
        if source is self._win_stop_event and not source.is_set():
            self._deliver_chunk(chunk)

    def _deliver_chunk(self, chunk: bytes) -> None:
        if (
            self._available
            and self._active_conn is not None
            and not self._active_conn.is_closing
            and self._reader is not None
        ):
            self._reader.feed_data(chunk)

    def _spawn_session(self) -> None:
        if self._bound_address is None or self._handler is None:
            return
        stream_limit = max(64, self._framer.max_frame_bytes + 64)
        self._reader = asyncio.StreamReader(limit=stream_limit)
        conn_id = f"{self._device_id}-serial-{next(self._conn_seq)}"
        conn: ClientConnection
        if sys.platform == "win32":
            assert self._win_handle is not None
            conn = _Win32SerialConnection(
                connection_id=conn_id,
                peer_path=self._port,
                handle=self._win_handle,
                reader=self._reader,
                framer=self._framer,
            )
        else:
            assert self._fd is not None
            conn = _PosixSerialConnection(
                connection_id=conn_id,
                peer_path=self._port,
                fd=self._fd,
                reader=self._reader,
                framer=self._framer,
            )
        self._active_conn = conn
        self._session_task = spawn(self._run_session(conn))

    async def _run_session(self, conn: ClientConnection) -> None:
        try:
            if self._handler is not None:
                await self._handler(conn)
        except asyncio.CancelledError:
            pass
        finally:
            await conn.close(abrupt=False)
            if self._active_conn is conn:
                self._active_conn = None

    def _on_posix_readable(self) -> None:
        if self._fd is None:
            return
        while True:
            try:
                chunk = os.read(self._fd, 4096)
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
                            self._loop.remove_reader(self._fd)
                break
            if not chunk:
                break
            self._deliver_chunk(chunk)

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            await finish_cleanup(self._stop_locked())

    async def _stop_locked(self) -> None:
        fd, self._fd = self._fd, None
        self._bound_address = None
        self._handler = None
        if self._win_stop_event is not None:
            self._win_stop_event.set()
        windll = getattr(ctypes, "windll", None)
        try:
            if fd is not None and self._loop is not None:
                self._loop.remove_reader(fd)
            if self._win_handle is not None and windll is not None:
                # Interrupt native reads and writes before waiting on either worker.
                windll.kernel32.CancelIoEx(ctypes.c_void_p(self._win_handle), None)
        finally:
            try:
                await self.disconnect_all(abrupt=False)
            finally:
                if fd is not None:
                    os.close(fd)
                if self._win_thread is not None and self._win_thread.ident is not None:
                    await asyncio.to_thread(self._win_thread.join, 2.0)
                    if self._win_thread.is_alive():
                        raise TimeoutError(
                            "Serial reader still active, retry stop before restarting"
                        )
                self._win_thread = None
                self._win_stop_event = None
                if self._win_handle is not None and windll is not None:
                    if not windll.kernel32.CloseHandle(ctypes.c_void_p(self._win_handle)):
                        raise OSError("CloseHandle failed for virtual serial port")
                    self._win_handle = None
                self._reader = None
                self._loop = None

    async def set_available(self, available: bool, *, disconnect_existing: bool = True) -> None:
        previous = self._available
        self._available = available
        if not available and disconnect_existing:
            await self.disconnect_all(abrupt=True)
        elif (
            available
            and (self._fd is not None or self._win_handle is not None)
            and self._active_conn is None
        ):
            self._spawn_session()
        if previous != available and self._event_bus is not None:
            self._event_bus.emit(
                "device.available" if available else "device.unavailable",
                device_id=self._device_id,
                data={"available": available},
            )

    async def disconnect_all(self, *, abrupt: bool = True) -> int:
        conn, self._active_conn = self._active_conn, None
        task, self._session_task = self._session_task, None
        if conn is not None or task is not None:
            await finish_cleanup(close_session(task, conn, abrupt=abrupt))
        return int(conn is not None)
