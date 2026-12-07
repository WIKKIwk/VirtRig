"""Transport layer abstractions and built-in TCP + framing implementations."""

from virtrig.transport.base import (
    ClientConnection,
    ConnectionContext,
    ConnectionHandler,
    Transport,
    TransportAddress,
)
from virtrig.transport.framing import (
    DelimiterFramer,
    FixedLengthFramer,
    FrameCodec,
    FrameTooLargeError,
    FramingError,
    LengthPrefixFramer,
    ModbusMbapFramer,
    ModbusRtuFramer,
    RawFramer,
    build_frame_codec,
)
from virtrig.transport.pty import PosixPtyTransport, PtyClientConnection
from virtrig.transport.serial_port import SerialPortTransport, normalize_windows_com_port
from virtrig.transport.socketcan import (
    CanFrame,
    SocketCanConnection,
    SocketCanInterfaceInfo,
    SocketCanTransport,
    decode_can_frame,
    discover_socketcan_interfaces,
    encode_can_frame,
    pack_can_filters,
)
from virtrig.transport.tcp import AsyncioTcpTransport, TcpClientConnection

__all__ = [
    "AsyncioTcpTransport",
    "CanFrame",
    "ClientConnection",
    "ConnectionContext",
    "ConnectionHandler",
    "DelimiterFramer",
    "FixedLengthFramer",
    "FrameCodec",
    "FrameTooLargeError",
    "FramingError",
    "LengthPrefixFramer",
    "ModbusMbapFramer",
    "ModbusRtuFramer",
    "PosixPtyTransport",
    "PtyClientConnection",
    "RawFramer",
    "SerialPortTransport",
    "SocketCanConnection",
    "SocketCanInterfaceInfo",
    "SocketCanTransport",
    "TcpClientConnection",
    "Transport",
    "TransportAddress",
    "build_frame_codec",
    "decode_can_frame",
    "discover_socketcan_interfaces",
    "encode_can_frame",
    "normalize_windows_com_port",
    "pack_can_filters",
]
