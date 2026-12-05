"""Unit and stream-fragmentation tests for all framing codecs."""

from __future__ import annotations

import asyncio
from typing import Literal

import pytest

from virtrig.transport.framing import (
    DelimiterFramer,
    FixedLengthFramer,
    FrameTooLargeError,
    FramingError,
    LengthPrefixFramer,
    RawFramer,
)


def _feed_chunks(chunks: list[bytes]) -> asyncio.StreamReader:
    reader = asyncio.StreamReader()
    for chunk in chunks:
        reader.feed_data(chunk)
    reader.feed_eof()
    return reader


async def test_delimiter_framer_handles_fragmented_and_coalesced_tcp_streams() -> None:
    framer = DelimiterFramer(delimiter=b"\r\n")
    # Split across arbitrary byte boundaries + two frames coalesced together.
    reader = _feed_chunks([b"PI", b"NG\r", b"\nREAD?\r\nSTATUS?\r\n"])

    assert await framer.read_frame(reader) == b"PING"
    assert await framer.read_frame(reader) == b"READ?"
    assert await framer.read_frame(reader) == b"STATUS?"
    assert await framer.read_frame(reader) is None
    assert framer.encode_frame(b"PONG") == b"PONG\r\n"


async def test_delimiter_framer_enforces_max_frame_bytes() -> None:
    framer = DelimiterFramer(delimiter=b"\n", max_frame_bytes=4)
    reader = _feed_chunks([b"123456789\n"])
    with pytest.raises(FrameTooLargeError):
        await framer.read_frame(reader)


async def test_length_prefix_framer_big_and_little_endian() -> None:
    orders: tuple[Literal["big", "little"], ...] = ("big", "little")
    for order in orders:
        framer = LengthPrefixFramer(length_field_bytes=2, byteorder=order)
        wire = framer.encode_frame(b"\xde\xad\xbe\xef") + framer.encode_frame(b"OK")
        # Feed 1 byte at a time to simulate extreme TCP fragmentation.
        reader = _feed_chunks([wire[i : i + 1] for i in range(len(wire))])

        assert await framer.read_frame(reader) == b"\xde\xad\xbe\xef"
        assert await framer.read_frame(reader) == b"OK"
        assert await framer.read_frame(reader) is None


async def test_length_prefix_framer_detects_truncated_body() -> None:
    framer = LengthPrefixFramer(length_field_bytes=2, byteorder="big")
    reader = _feed_chunks([b"\x00\x05abc"])
    with pytest.raises(FramingError, match="Unexpected EOF"):
        await framer.read_frame(reader)


async def test_fixed_length_framer_reads_exact_frames_and_rejects_truncation() -> None:
    framer = FixedLengthFramer(fixed_length=4)
    reader = _feed_chunks([b"\x01\x02", b"\x03\x04\x05\x06\x07\x08"])
    assert await framer.read_frame(reader) == b"\x01\x02\x03\x04"
    assert await framer.read_frame(reader) == b"\x05\x06\x07\x08"
    assert await framer.read_frame(reader) is None

    truncated = _feed_chunks([b"\x01\x02"])
    with pytest.raises(FramingError):
        await framer.read_frame(truncated)


async def test_raw_framer_passthrough() -> None:
    framer = RawFramer(max_frame_bytes=16)
    reader = _feed_chunks([b"RAW_BYTES"])
    assert await framer.read_frame(reader) == b"RAW_BYTES"
    assert await framer.read_frame(reader) is None
    assert framer.encode_frame(b"ACK") == b"ACK"
