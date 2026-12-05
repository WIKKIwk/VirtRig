"""Configurable wire framing codecs separating TCP byte streams into discrete frames."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import Literal

from virtrig.config import FramingConfig


class FramingError(Exception):
    """Raised when incoming wire data violates the configured framing rules."""


class FrameTooLargeError(FramingError):
    """Raised when an incoming frame exceeds ``max_frame_bytes``."""


class FrameCodec(ABC):
    """Encodes and decodes discrete frames over an ``asyncio.StreamReader``."""

    def __init__(self, max_frame_bytes: int = 65536) -> None:
        self.max_frame_bytes = max_frame_bytes

    @abstractmethod
    async def read_frame(self, reader: asyncio.StreamReader) -> bytes | None:
        """Read one complete frame from ``reader``, or return ``None`` on clean EOF."""

    @abstractmethod
    def encode_frame(self, payload: bytes) -> bytes:
        """Encode a response payload into wire bytes according to this framing strategy."""


class DelimiterFramer(FrameCodec):
    """Splits a byte stream on a configurable delimiter (e.g., ``\\n`` or ``\\r\\n``)."""

    def __init__(
        self,
        delimiter: bytes = b"\n",
        *,
        include_delimiter: bool = False,
        max_frame_bytes: int = 65536,
    ) -> None:
        super().__init__(max_frame_bytes=max_frame_bytes)
        if not delimiter:
            raise ValueError("Delimiter must be non-empty")
        self.delimiter = delimiter
        self.include_delimiter = include_delimiter

    async def read_frame(self, reader: asyncio.StreamReader) -> bytes | None:
        try:
            raw = await reader.readuntil(self.delimiter)
        except asyncio.IncompleteReadError as exc:
            if not exc.partial:
                return None
            # Trailing bytes before EOF without delimiter.
            if len(exc.partial) > self.max_frame_bytes:
                raise FrameTooLargeError(
                    f"Frame length {len(exc.partial)} exceeds max {self.max_frame_bytes}"
                ) from exc
            return bytes(exc.partial)
        except asyncio.LimitOverrunError as exc:
            raise FrameTooLargeError(
                f"Delimiter not found within max_frame_bytes ({self.max_frame_bytes})"
            ) from exc

        if len(raw) > self.max_frame_bytes + len(self.delimiter):
            raise FrameTooLargeError(f"Frame length {len(raw)} exceeds max {self.max_frame_bytes}")
        if self.include_delimiter:
            return raw
        return raw[: -len(self.delimiter)]

    def encode_frame(self, payload: bytes) -> bytes:
        if self.include_delimiter and payload.endswith(self.delimiter):
            return payload
        return payload + self.delimiter


class LengthPrefixFramer(FrameCodec):
    """Frames messages with an unsigned 1-, 2-, or 4-byte length header."""

    def __init__(
        self,
        length_field_bytes: Literal[1, 2, 4] = 2,
        *,
        byteorder: Literal["big", "little"] = "big",
        max_frame_bytes: int = 65536,
    ) -> None:
        super().__init__(max_frame_bytes=max_frame_bytes)
        self.length_field_bytes = length_field_bytes
        self.byteorder = byteorder

    async def read_frame(self, reader: asyncio.StreamReader) -> bytes | None:
        try:
            header = await reader.readexactly(self.length_field_bytes)
        except asyncio.IncompleteReadError as exc:
            if not exc.partial:
                return None
            raise FramingError("Unexpected EOF while reading length prefix") from exc

        length = int.from_bytes(header, byteorder=self.byteorder, signed=False)
        if length > self.max_frame_bytes:
            raise FrameTooLargeError(
                f"Declared frame length {length} exceeds max {self.max_frame_bytes}"
            )
        if length == 0:
            return b""
        try:
            return await reader.readexactly(length)
        except asyncio.IncompleteReadError as exc:
            raise FramingError(
                f"Unexpected EOF while reading frame body (expected {length} bytes, "
                f"got {len(exc.partial)})"
            ) from exc

    def encode_frame(self, payload: bytes) -> bytes:
        max_encodable = (1 << (8 * self.length_field_bytes)) - 1
        if len(payload) > max_encodable:
            raise FrameTooLargeError(
                f"Payload length {len(payload)} cannot fit in {self.length_field_bytes}-byte prefix"
            )
        header = len(payload).to_bytes(
            self.length_field_bytes, byteorder=self.byteorder, signed=False
        )
        return header + payload


class FixedLengthFramer(FrameCodec):
    """Reads and writes constant-size binary or ASCII frames."""

    def __init__(self, fixed_length: int, *, max_frame_bytes: int = 65536) -> None:
        if fixed_length < 1:
            raise ValueError("fixed_length must be >= 1")
        super().__init__(max_frame_bytes=max(max_frame_bytes, fixed_length))
        self.fixed_length = fixed_length

    async def read_frame(self, reader: asyncio.StreamReader) -> bytes | None:
        try:
            return await reader.readexactly(self.fixed_length)
        except asyncio.IncompleteReadError as exc:
            if not exc.partial:
                return None
            raise FramingError(
                f"Unexpected EOF in fixed-length frame (expected {self.fixed_length}, "
                f"got {len(exc.partial)})"
            ) from exc

    def encode_frame(self, payload: bytes) -> bytes:
        return payload


class ModbusMbapFramer(FrameCodec):
    """Frames Modbus TCP ADUs using the 7-byte MBAP header (MODBUS TCP/IP Guide V1.0b).

    Wire layout:
        - Bytes 0..1: Transaction Identifier (big-endian uint16)
        - Bytes 2..3: Protocol Identifier (0x0000 for Modbus)
        - Bytes 4..5: Length (big-endian uint16 = 1 byte Unit ID + PDU bytes)
        - Bytes 6..6+Length-1: Unit Identifier + PDU
    """

    def __init__(self, *, max_frame_bytes: int = 260) -> None:
        # Per MODBUS Application Protocol V1.1b3: max ADU over TCP is 260 bytes (7 MBAP + 253 PDU).
        super().__init__(max_frame_bytes=max(max_frame_bytes, 260))

    async def read_frame(self, reader: asyncio.StreamReader) -> bytes | None:
        try:
            prefix = await reader.readexactly(6)
        except asyncio.IncompleteReadError as exc:
            if not exc.partial:
                return None
            raise FramingError(
                f"Unexpected EOF reading Modbus MBAP header (got {len(exc.partial)} of 6 bytes)"
            ) from exc

        remaining_length = int.from_bytes(prefix[4:6], byteorder="big", signed=False)
        if remaining_length < 2:
            raise FramingError(
                f"Invalid Modbus MBAP length field: {remaining_length} (minimum is 2 bytes)"
            )
        total_length = 6 + remaining_length
        if total_length > self.max_frame_bytes:
            raise FrameTooLargeError(
                f"Modbus TCP ADU length {total_length} exceeds max {self.max_frame_bytes}"
            )

        try:
            body = await reader.readexactly(remaining_length)
        except asyncio.IncompleteReadError as exc:
            raise FramingError(
                f"Unexpected EOF reading Modbus PDU (expected {remaining_length} bytes, "
                f"got {len(exc.partial)})"
            ) from exc

        return prefix + body

    def encode_frame(self, payload: bytes) -> bytes:
        return payload


class RawFramer(FrameCodec):
    """Pass-through framing returning available socket chunks directly."""

    async def read_frame(self, reader: asyncio.StreamReader) -> bytes | None:
        chunk = await reader.read(self.max_frame_bytes)
        if not chunk:
            return None
        return chunk

    def encode_frame(self, payload: bytes) -> bytes:
        return payload


def build_frame_codec(config: FramingConfig) -> FrameCodec:
    """Construct a built-in ``FrameCodec`` from a validated ``FramingConfig``."""
    if config.mode == "delimiter":
        return DelimiterFramer(
            delimiter=config.resolved_delimiter(),
            include_delimiter=config.include_delimiter,
            max_frame_bytes=config.max_frame_bytes,
        )
    if config.mode == "length_prefix":
        return LengthPrefixFramer(
            length_field_bytes=config.length_field_bytes,
            byteorder=config.byteorder,
            max_frame_bytes=config.max_frame_bytes,
        )
    if config.mode == "fixed_length":
        assert config.fixed_length is not None
        return FixedLengthFramer(
            fixed_length=config.fixed_length,
            max_frame_bytes=config.max_frame_bytes,
        )
    if config.mode == "modbus_mbap":
        return ModbusMbapFramer(max_frame_bytes=config.max_frame_bytes)
    if config.mode == "raw":
        return RawFramer(max_frame_bytes=config.max_frame_bytes)
    raise ValueError(f"Unsupported framing mode: {config.mode!r}")
