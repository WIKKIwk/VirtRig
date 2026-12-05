"""Configurable wire framing codecs separating TCP byte streams into discrete frames."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import Literal

from pymodbus.framer import FramerRTU
from pymodbus.pdu import DecodePDU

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


class ModbusRtuFramer(FrameCodec):
    """Frames Modbus RTU ADUs using ``pymodbus`` length rules and CRC-16 validation.

    Wire layout (MODBUS over Serial Line V1.02):
        - Byte 0: Unit/Device Address (1 byte)
        - Byte 1: Function Code (1 byte)
        - Bytes 2..N-3: PDU data
        - Bytes N-2..N-1: CRC-16 (Modbus polynomial 0xA001, verified via ``FramerRTU.check_CRC``)

    Note: Because RTU-over-TCP and POSIX PTY byte streams do not preserve RS-485
    t3.5 inter-frame silence intervals, framing determines ADU length from the
    Modbus request structure (and PyModbus's ``DecodePDU.calculateRtuFrameSize``).
    """

    _FIXED_8_BYTE_REQUEST_FCS: frozenset[int] = frozenset({0x01, 0x02, 0x03, 0x04, 0x05, 0x06})
    _BYTE_COUNT_REQUEST_FCS: frozenset[int] = frozenset({0x0F, 0x10})

    def __init__(self, *, max_frame_bytes: int = 256) -> None:
        # Per MODBUS over Serial Line V1.02: max RTU ADU is 256 bytes.
        super().__init__(max_frame_bytes=max(max_frame_bytes, 256))
        self._decoder = DecodePDU(is_server=True)

    async def read_frame(self, reader: asyncio.StreamReader) -> bytes | None:
        try:
            header = await reader.readexactly(2)
        except asyncio.IncompleteReadError as exc:
            if not exc.partial:
                return None
            raise FramingError(
                f"Unexpected EOF reading Modbus RTU header (got {len(exc.partial)} of 2 bytes)"
            ) from exc

        fc = header[1]
        if fc in self._FIXED_8_BYTE_REQUEST_FCS:
            try:
                rest = await reader.readexactly(6)
            except asyncio.IncompleteReadError as exc:
                raise FramingError(
                    f"Unexpected EOF reading Modbus RTU frame (expected 6 more bytes, "
                    f"got {len(exc.partial)})"
                ) from exc
            return header + rest

        if fc in self._BYTE_COUNT_REQUEST_FCS:
            try:
                mid = await reader.readexactly(5)
            except asyncio.IncompleteReadError as exc:
                raise FramingError(
                    f"Unexpected EOF reading Modbus RTU write header (got {len(exc.partial)} of 5)"
                ) from exc
            byte_count = mid[4]
            total_length = 2 + 5 + byte_count + 2
            if total_length > self.max_frame_bytes:
                raise FrameTooLargeError(
                    f"Modbus RTU ADU length {total_length} exceeds max {self.max_frame_bytes}"
                )
            try:
                tail = await reader.readexactly(byte_count + 2)
            except asyncio.IncompleteReadError as exc:
                raise FramingError(
                    f"Unexpected EOF reading Modbus RTU write payload "
                    f"(expected {byte_count + 2} bytes, got {len(exc.partial)})"
                ) from exc
            return header + mid + tail

        # Other/unknown function codes: read minimum 4-byte RTU ADU and consult pymodbus
        # or hunt until CRC-16 validates (up to max_frame_bytes or brief idle gap).
        try:
            min_rest = await reader.readexactly(2)
        except asyncio.IncompleteReadError as exc:
            raise FramingError(
                f"Unexpected EOF reading Modbus RTU frame (got {2 + len(exc.partial)} bytes)"
            ) from exc
        buf = bytearray(header + min_rest)

        try:
            expected_size = self._decoder.calculateRtuFrameSize(bytes(buf))
        except IndexError:
            expected_size = 0

        if expected_size > len(buf):
            if expected_size > self.max_frame_bytes:
                raise FrameTooLargeError(
                    f"Modbus RTU ADU length {expected_size} exceeds max {self.max_frame_bytes}"
                )
            try:
                buf.extend(await reader.readexactly(expected_size - len(buf)))
            except asyncio.IncompleteReadError as exc:
                raise FramingError(
                    f"Unexpected EOF reading Modbus RTU frame (expected {expected_size} bytes)"
                ) from exc
            return bytes(buf)

        # Unknown FC: read byte-by-byte until CRC-16 matches (or brief idle timeout).
        while len(buf) < self.max_frame_bytes:
            crc_val = (buf[-2] << 8) | buf[-1]
            if FramerRTU.check_CRC(bytes(buf[:-2]), crc_val):
                return bytes(buf)
            try:
                nxt = await asyncio.wait_for(reader.readexactly(1), timeout=0.02)
            except (TimeoutError, asyncio.IncompleteReadError):
                break
            buf.extend(nxt)
        return bytes(buf)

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
    if config.mode == "modbus_rtu":
        return ModbusRtuFramer(max_frame_bytes=config.max_frame_bytes)
    if config.mode == "raw":
        return RawFramer(max_frame_bytes=config.max_frame_bytes)
    raise ValueError(f"Unsupported framing mode: {config.mode!r}")
