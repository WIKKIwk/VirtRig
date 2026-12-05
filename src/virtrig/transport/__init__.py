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
    RawFramer,
    build_frame_codec,
)
from virtrig.transport.tcp import AsyncioTcpTransport, TcpClientConnection

__all__ = [
    "AsyncioTcpTransport",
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
    "RawFramer",
    "TcpClientConnection",
    "Transport",
    "TransportAddress",
    "build_frame_codec",
]
