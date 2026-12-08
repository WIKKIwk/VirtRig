"""Linux SocketCAN (``AF_CAN``) transport built purely on the Python standard library.

Supported platform: Linux (mainline ``vcan`` / ``vxcan`` kernel subsystem).
Security & least-privilege policy:
- Connects ONLY to an already-existing, user-configured SocketCAN interface.
- Never runs ``modprobe``, ``ip link add``, or elevates privileges.
- Refuses non-virtual physical CAN adapters (e.g., ``can0``) by default unless
  ``allow_physical=True`` is explicitly set, preventing accidental frame injection
  onto physical vehicles or industrial machinery.
"""

from __future__ import annotations

import asyncio
import contextlib
import errno
import socket
import struct
import sys
from collections.abc import Sequence
from dataclasses import dataclass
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

# Linux <linux/if_arp.h> & <linux/if.h> constants
ARPHRD_CAN = 280
IFF_UP = 0x1

# Linux <linux/can.h> & <linux/can/raw.h> constants
CAN_MTU = 16
CANFD_MTU = 72
CAN_MAX_DLEN = 8
CANFD_MAX_DLEN = 64

CAN_EFF_FLAG = 0x80000000
CAN_RTR_FLAG = 0x40000000
CAN_ERR_FLAG = 0x20000000
CAN_SFF_MASK = 0x000007FF
CAN_EFF_MASK = 0x1FFFFFFF

CANFD_BRS = 0x01
CANFD_ESI = 0x02
CANFD_FDF = 0x04

SOL_CAN_RAW = getattr(socket, "SOL_CAN_RAW", 101)
CAN_RAW_FILTER = getattr(socket, "CAN_RAW_FILTER", 1)
CAN_RAW_RECV_OWN_MSGS = getattr(socket, "CAN_RAW_RECV_OWN_MSGS", 4)
CAN_RAW_FD_FRAMES = getattr(socket, "CAN_RAW_FD_FRAMES", 5)

CAN_FD_VALID_LENGTHS: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16, 20, 24, 32, 48, 64)

_CAN_FRAME_STRUCT = struct.Struct("=IB3x8s")
_CANFD_FRAME_STRUCT = struct.Struct("=IBB2x64s")
_CAN_FILTER_STRUCT = struct.Struct("=II")


@dataclass(frozen=True, slots=True)
class CanFrame:
    """Decoded Linux SocketCAN Classical CAN (2.0) or CAN FD frame."""

    arbitration_id: int
    data: bytes
    is_extended: bool = False
    is_remote: bool = False
    is_error: bool = False
    is_fd: bool = False
    bitrate_switch: bool = False
    error_state_indicator: bool = False


@dataclass(frozen=True, slots=True)
class SocketCanInterfaceInfo:
    """Read-only sysfs summary of a Linux SocketCAN network interface."""

    name: str
    is_virtual: bool
    is_up: bool
    mtu: int
    operstate: str

    @property
    def supports_can_fd(self) -> bool:
        return self.mtu >= CANFD_MTU


def encode_can_frame(frame: CanFrame) -> bytes:
    """Encode a :class:`CanFrame` into raw Linux ``struct can_frame`` or ``canfd_frame`` bytes."""
    max_id = CAN_EFF_MASK if frame.is_extended else CAN_SFF_MASK
    if frame.arbitration_id < 0 or frame.arbitration_id > max_id:
        kind = "29-bit extended" if frame.is_extended else "11-bit standard"
        raise ValueError(f"CAN arbitration_id 0x{frame.arbitration_id:X} out of {kind} range")

    can_id = frame.arbitration_id
    if frame.is_extended:
        can_id |= CAN_EFF_FLAG
    if frame.is_remote:
        if frame.is_fd:
            raise ValueError("CAN FD frames do not support RTR (is_remote=True)")
        can_id |= CAN_RTR_FLAG
    if frame.is_error:
        can_id |= CAN_ERR_FLAG

    if frame.is_fd:
        if len(frame.data) > CANFD_MAX_DLEN:
            raise ValueError(f"CAN FD payload length {len(frame.data)} exceeds {CANFD_MAX_DLEN}")
        if len(frame.data) not in CAN_FD_VALID_LENGTHS:
            raise ValueError(
                f"CAN FD payload length {len(frame.data)} must be one of {CAN_FD_VALID_LENGTHS}"
            )
        flags = CANFD_FDF
        if frame.bitrate_switch:
            flags |= CANFD_BRS
        if frame.error_state_indicator:
            flags |= CANFD_ESI
        padded = frame.data.ljust(CANFD_MAX_DLEN, b"\x00")
        return _CANFD_FRAME_STRUCT.pack(can_id, len(frame.data), flags, padded)

    if len(frame.data) > CAN_MAX_DLEN:
        raise ValueError(f"Classical CAN payload length {len(frame.data)} exceeds {CAN_MAX_DLEN}")
    padded = frame.data.ljust(CAN_MAX_DLEN, b"\x00")
    return _CAN_FRAME_STRUCT.pack(can_id, len(frame.data), padded)


def decode_can_frame(raw: bytes) -> CanFrame:
    """Decode raw 16-byte ``struct can_frame`` or 72-byte ``struct canfd_frame`` bytes."""
    if len(raw) == CAN_MTU:
        raw_id, dlc, payload = _CAN_FRAME_STRUCT.unpack(raw)
        if dlc > CAN_MAX_DLEN:
            raise ValueError(f"Invalid Classical CAN DLC {dlc} (max {CAN_MAX_DLEN})")
        is_extended = bool(raw_id & CAN_EFF_FLAG)
        arb_id = raw_id & (CAN_EFF_MASK if is_extended else CAN_SFF_MASK)
        return CanFrame(
            arbitration_id=arb_id,
            data=payload[:dlc],
            is_extended=is_extended,
            is_remote=bool(raw_id & CAN_RTR_FLAG),
            is_error=bool(raw_id & CAN_ERR_FLAG),
            is_fd=False,
        )
    if len(raw) == CANFD_MTU:
        raw_id, length, flags, payload = _CANFD_FRAME_STRUCT.unpack(raw)
        if length > CANFD_MAX_DLEN:
            raise ValueError(f"Invalid CAN FD length {length} (max {CANFD_MAX_DLEN})")
        is_extended = bool(raw_id & CAN_EFF_FLAG)
        arb_id = raw_id & (CAN_EFF_MASK if is_extended else CAN_SFF_MASK)
        return CanFrame(
            arbitration_id=arb_id,
            data=payload[:length],
            is_extended=is_extended,
            is_remote=False,
            is_error=bool(raw_id & CAN_ERR_FLAG),
            is_fd=True,
            bitrate_switch=bool(flags & CANFD_BRS),
            error_state_indicator=bool(flags & CANFD_ESI),
        )
    raise ValueError(
        f"Unexpected SocketCAN frame length {len(raw)} bytes (expected {CAN_MTU} or {CANFD_MTU})"
    )


def _read_sysfs_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def discover_socketcan_interfaces(
    *,
    sys_net_root: Path = Path("/sys/class/net"),
    sys_virtual_root: Path = Path("/sys/devices/virtual/net"),
) -> list[SocketCanInterfaceInfo]:
    """Discover Linux SocketCAN interfaces (``ARPHRD_CAN == 280``) via read-only sysfs."""
    if not sys_net_root.is_dir():
        return []

    found: list[SocketCanInterfaceInfo] = []
    for entry in sorted(sys_net_root.iterdir(), key=lambda p: p.name):
        if_type = _read_sysfs_text(entry / "type")
        if if_type != str(ARPHRD_CAN):
            continue
        flags_raw = _read_sysfs_text(entry / "flags") or "0x0"
        try:
            flags_val = int(flags_raw, 0)
        except ValueError:
            flags_val = 0
        mtu_raw = _read_sysfs_text(entry / "mtu") or str(CAN_MTU)
        try:
            mtu_val = int(mtu_raw)
        except ValueError:
            mtu_val = CAN_MTU
        operstate = _read_sysfs_text(entry / "operstate") or "unknown"
        is_virtual = (sys_virtual_root / entry.name).exists() or entry.name.startswith(
            ("vcan", "vxcan")
        )
        found.append(
            SocketCanInterfaceInfo(
                name=entry.name,
                is_virtual=is_virtual,
                is_up=bool(flags_val & IFF_UP),
                mtu=mtu_val,
                operstate=operstate,
            )
        )
    return found


def pack_can_filters(filters: Sequence[dict[str, int]]) -> bytes:
    """Validate and pack ``CAN_RAW_FILTER`` entries (``can_id``, ``can_mask``) to C structs."""
    if isinstance(filters, (str, bytes, bytearray)) or not isinstance(filters, Sequence):
        raise ValueError(
            "CAN filters must be a non-empty list of mappings containing 'can_id' and 'can_mask'"
        )
    if not filters:
        raise ValueError("CAN filters list must not be empty when specified")
    chunks: list[bytes] = []
    for idx, item in enumerate(filters):
        if not isinstance(item, dict) or "can_id" not in item or "can_mask" not in item:
            raise ValueError(
                f"CAN filters entry at index {idx} must be a dict with 'can_id' and 'can_mask'"
            )
        raw_id = item["can_id"]
        raw_mask = item["can_mask"]
        if (
            isinstance(raw_id, bool)
            or not isinstance(raw_id, int)
            or isinstance(raw_mask, bool)
            or not isinstance(raw_mask, int)
        ):
            raise ValueError(
                f"CAN filters entry at index {idx} 'can_id' and 'can_mask' must be integers"
            )
        if raw_id < 0 or raw_id > 0xFFFFFFFF or raw_mask < 0 or raw_mask > 0xFFFFFFFF:
            raise ValueError(f"CAN filters entry at index {idx} values must fit in uint32")
        chunks.append(_CAN_FILTER_STRUCT.pack(raw_id, raw_mask))
    return b"".join(chunks)


class SocketCanConnection(ClientConnection):
    """Frame-preserving SocketCAN session backed by an ``AF_CAN`` raw socket."""

    def __init__(
        self,
        *,
        connection_id: str,
        interface: str,
        sock: socket.socket,
        queue: asyncio.Queue[bytes | None],
        can_fd: bool,
    ) -> None:
        self._connection_id = connection_id
        self._interface = interface
        self._sock = sock
        self._queue = queue
        self._can_fd = can_fd
        self._write_lock = asyncio.Lock()
        self._closed = False

    @property
    def connection_id(self) -> str:
        return self._connection_id

    @property
    def peer_address(self) -> str:
        return f"socketcan://{self._interface}"

    @property
    def is_closing(self) -> bool:
        return self._closed

    async def read_frame(self) -> bytes | None:
        if self._closed:
            return None
        return await self._queue.get()

    async def send_bytes(self, data: bytes) -> None:
        if not data:
            return
        expected_sizes = (CAN_MTU, CANFD_MTU) if self._can_fd else (CAN_MTU,)
        if len(data) not in expected_sizes:
            raise ValueError(
                f"SocketCAN send requires exact frame size in {expected_sizes}, got {len(data)}"
            )
        async with self._write_lock:
            if self._closed:
                return
            while True:
                if self._closed:
                    return
                try:
                    self._sock.send(data)
                    return
                except BlockingIOError:
                    await asyncio.sleep(0.001)

    async def close(self, *, abrupt: bool = False) -> None:
        if self._closed:
            return
        self._closed = True
        with contextlib.suppress(asyncio.QueueFull):
            self._queue.put_nowait(None)


class SocketCanTransport(Transport):
    """Linux SocketCAN transport attaching strictly to an existing virtual CAN interface.

    Does NOT create network interfaces, load kernel modules, or simulate electrical
    CAN bus physics (differential signaling, bit timing, or transceiver bus-off silicon).
    """

    def __init__(
        self,
        *,
        device_id: str,
        interface: str,
        can_fd: bool = False,
        filters: Sequence[dict[str, int]] | None = None,
        allow_physical: bool = False,
        recv_own_msgs: bool = False,
        event_bus: EventBus | None = None,
        available: bool = True,
        max_queue_frames: int = 1024,
    ) -> None:
        if not isinstance(interface, str) or not interface.strip():
            raise ValueError(
                "SocketCanTransport requires a non-empty string transport option 'interface' "
                "(e.g., 'vcan0')"
            )
        for flag_name, flag_val in (
            ("can_fd", can_fd),
            ("allow_physical", allow_physical),
            ("recv_own_msgs", recv_own_msgs),
        ):
            if not isinstance(flag_val, bool):
                raise ValueError(
                    f"SocketCanTransport option {flag_name!r} must be a boolean, got {flag_val!r}"
                )
        if isinstance(max_queue_frames, bool) or not isinstance(max_queue_frames, int):
            raise ValueError(
                f"SocketCanTransport option 'max_queue_frames' must be an integer, "
                f"got {max_queue_frames!r}"
            )
        self._packed_filters = pack_can_filters(filters) if filters is not None else None
        self._device_id = device_id
        self._interface = interface.strip()
        self._can_fd = can_fd
        self._allow_physical = allow_physical
        self._recv_own_msgs = recv_own_msgs
        self._event_bus = event_bus
        self._available = available
        self._max_queue_frames = max(16, max_queue_frames)

        self._sock: socket.socket | None = None
        self._bound_address: TransportAddress | None = None
        self._handler: ConnectionHandler | None = None
        self._queue: asyncio.Queue[bytes | None] | None = None
        self._active_conn: SocketCanConnection | None = None
        self._session_task: asyncio.Task[None] | None = None
        self._conn_seq = count(1)
        self._lifecycle_lock = asyncio.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def interface(self) -> str:
        return self._interface

    @property
    def can_fd(self) -> bool:
        return self._can_fd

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
        meta["interface"] = self._interface
        meta["can_fd"] = self._can_fd
        meta["allow_physical"] = self._allow_physical
        return meta

    def _validate_linux_interface(self) -> SocketCanInterfaceInfo:
        if sys.platform != "linux" or not hasattr(socket, "AF_CAN"):
            raise RuntimeError(
                "SocketCanTransport requires Linux with kernel SocketCAN (socket.AF_CAN). "
                "macOS and Windows lack a native OS SocketCAN stack."
            )
        interfaces = {info.name: info for info in discover_socketcan_interfaces()}
        if self._interface not in interfaces:
            raise OSError(
                f"SocketCAN interface {self._interface!r} not found in /sys/class/net "
                f"(type={ARPHRD_CAN}). VirtRig does not create interfaces automatically; "
                f"create it explicitly first, e.g.:\n"
                f"  sudo modprobe vcan && sudo ip link add dev {self._interface} type vcan "
                f"&& sudo ip link set up {self._interface}"
            )
        info = interfaces[self._interface]
        if not info.is_virtual and not self._allow_physical:
            raise PermissionError(
                f"Refusing to attach to non-virtual physical CAN interface {self._interface!r} "
                f"(set transport.options.allow_physical: true only if explicitly authorized)."
            )
        if not info.is_up:
            raise OSError(
                f"SocketCAN interface {self._interface!r} is DOWN (operstate={info.operstate}). "
                f"Bring it up first: sudo ip link set up {self._interface}"
            )
        if self._can_fd and not info.supports_can_fd:
            raise OSError(
                f"SocketCAN interface {self._interface!r} has MTU {info.mtu} (< {CANFD_MTU}) "
                f"and does not support CAN FD frames."
            )
        return info

    async def start(self, on_connection: ConnectionHandler) -> TransportAddress:
        async with self._lifecycle_lock:
            if self._sock is not None and self._bound_address is not None:
                return self._bound_address

            self._validate_linux_interface()
            self._handler = on_connection
            self._loop = asyncio.get_running_loop()

            af_can: int = getattr(socket, "AF_CAN", 29)
            can_raw: int = getattr(socket, "CAN_RAW", 1)
            sock = socket.socket(af_can, socket.SOCK_RAW, can_raw)
            try:
                if self._can_fd:
                    sock.setsockopt(SOL_CAN_RAW, CAN_RAW_FD_FRAMES, 1)
                if self._packed_filters is not None:
                    sock.setsockopt(SOL_CAN_RAW, CAN_RAW_FILTER, self._packed_filters)
                if self._recv_own_msgs:
                    sock.setsockopt(SOL_CAN_RAW, CAN_RAW_RECV_OWN_MSGS, 1)
                sock.bind((self._interface,))
                sock.setblocking(False)
            except Exception:
                with contextlib.suppress(OSError):
                    sock.close()
                raise

            self._sock = sock
            self._bound_address = TransportAddress(host=f"socketcan://{self._interface}", port=0)
            self._loop.add_reader(sock.fileno(), self._on_readable)
            self._spawn_session()
            return self._bound_address

    def _spawn_session(self) -> None:
        if self._sock is None or self._handler is None:
            return
        self._queue = asyncio.Queue(maxsize=self._max_queue_frames)
        conn_id = f"{self._device_id}-can-{next(self._conn_seq)}"
        conn = SocketCanConnection(
            connection_id=conn_id,
            interface=self._interface,
            sock=self._sock,
            queue=self._queue,
            can_fd=self._can_fd,
        )
        self._active_conn = conn
        self._session_task = asyncio.create_task(self._run_session(conn))

    async def _run_session(self, conn: SocketCanConnection) -> None:
        try:
            if self._handler is not None:
                await self._handler(conn)
        except asyncio.CancelledError:
            pass
        finally:
            await conn.close(abrupt=False)
            if self._active_conn is conn:
                self._active_conn = None

    def _on_readable(self) -> None:
        if self._sock is None:
            return
        recv_size = CANFD_MTU if self._can_fd else CAN_MTU
        while True:
            try:
                raw = self._sock.recv(recv_size)
            except BlockingIOError:
                break
            except OSError as exc:
                if exc.errno in (errno.ENETDOWN, errno.ENODEV, errno.EBADF):
                    if self._queue is not None:
                        with contextlib.suppress(asyncio.QueueFull):
                            self._queue.put_nowait(None)
                    if self._loop is not None:
                        with contextlib.suppress(Exception):
                            self._loop.remove_reader(self._sock.fileno())
                break
            if not raw:
                break
            if (
                self._available
                and self._active_conn is not None
                and not self._active_conn.is_closing
                and self._queue is not None
            ):
                with contextlib.suppress(asyncio.QueueFull):
                    self._queue.put_nowait(raw)

    async def stop(self) -> None:
        async with self._lifecycle_lock:
            if self._sock is not None and self._loop is not None:
                with contextlib.suppress(Exception):
                    self._loop.remove_reader(self._sock.fileno())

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

            if self._sock is not None:
                with contextlib.suppress(OSError):
                    self._sock.close()
                self._sock = None

            self._queue = None
            self._bound_address = None

    async def set_available(self, available: bool, *, disconnect_existing: bool = True) -> None:
        previous = self._available
        self._available = available
        if not available and disconnect_existing:
            await self.disconnect_all(abrupt=True)
        elif available and self._sock is not None and self._active_conn is None:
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
