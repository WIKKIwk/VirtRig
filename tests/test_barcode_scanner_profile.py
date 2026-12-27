"""Loopback tests for the vendor-neutral ASCII barcode scanner profile."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from virtrig.testing import SimulationHarness

PROFILE = Path(__file__).parent.parent / "examples" / "profiles" / "barcode_scanner.yaml"


async def test_barcode_scanner_commands() -> None:
    async with SimulationHarness(PROFILE, ephemeral_ports=True) as harness:
        host, port = harness.get_address("barcode-scanner")
        assert host == "127.0.0.1"
        reader, writer = await asyncio.open_connection(host, port)
        try:
            for command, expected in (
                (b"STATUS?\r\n", b"STATUS=READY SCANS=0\r\n"),
                (b"SET CODE B\r\n", b"ACK\r\n"),
                (b"TRIGGER\r\n", b"BARCODE=0009876543210 SCANS=1\r\n"),
                (b"NO_READ\r\n", b"NOREAD\r\n"),
                (b"UNKNOWN\r\n", b"ERR UNKNOWN_CMD\r\n"),
                (b"RESET\r\n", b"ACK\r\n"),
                (b"STATUS?\r\n", b"STATUS=READY SCANS=0\r\n"),
            ):
                writer.write(command)
                await writer.drain()
                assert await asyncio.wait_for(reader.readline(), timeout=2) == expected
        finally:
            writer.close()
            await writer.wait_closed()


async def test_barcode_scanner_lost_response_and_retry() -> None:
    async with SimulationHarness(PROFILE, ephemeral_ports=True) as harness:
        host, port = harness.get_address("barcode-scanner")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            writer.write(b"TRIGGER\r\n")
            await writer.drain()
            assert await asyncio.wait_for(reader.readline(), timeout=2) == (
                b"BARCODE=0001234567890 SCANS=1\r\n"
            )
            # The second trigger is processed, but its response is lost.
            writer.write(b"TRIGGER\r\n")
            await writer.drain()
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(reader.readline(), timeout=0.2)
            harness.assert_fault_triggered("second-request-trigger-response-lost", min_times=1)
            writer.write(b"TRIGGER\r\n")
            await writer.drain()
            assert await asyncio.wait_for(reader.readline(), timeout=2) == (
                b"BARCODE=0001234567890 SCANS=3\r\n"
            )
        finally:
            writer.close()
            await writer.wait_closed()


async def test_malformed_trigger_does_not_consume_fault() -> None:
    async with SimulationHarness(PROFILE, ephemeral_ports=True) as harness:
        host, port = harness.get_address("barcode-scanner")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            for command, expected in (
                (b"STATUS?\r\n", b"STATUS=READY SCANS=0\r\n"),
                (b"TRIGGER\n\r\n", b"ERR UNKNOWN_CMD\r\n"),
                (b"STATUS?\r\n", b"STATUS=READY SCANS=0\r\n"),
                (b"TRIGGER\r\n", b"BARCODE=0001234567890 SCANS=1\r\n"),
            ):
                writer.write(command)
                await writer.drain()
                assert await asyncio.wait_for(reader.readline(), timeout=2) == expected
        finally:
            writer.close()
            await writer.wait_closed()


async def test_fault_counts_requests_not_triggers() -> None:
    async with SimulationHarness(PROFILE, ephemeral_ports=True) as harness:
        host, port = harness.get_address("barcode-scanner")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            writer.write(b"STATUS?\r\n")
            await writer.drain()
            assert (
                await asyncio.wait_for(reader.readline(), timeout=2) == b"STATUS=READY SCANS=0\r\n"
            )
            writer.write(b"TRIGGER\r\n")
            await writer.drain()
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(reader.readline(), timeout=0.2)
            harness.assert_fault_triggered("second-request-trigger-response-lost", min_times=1)
            writer.write(b"STATUS?\r\n")
            await writer.drain()
            assert (
                await asyncio.wait_for(reader.readline(), timeout=2) == b"STATUS=READY SCANS=1\r\n"
            )
        finally:
            writer.close()
            await writer.wait_closed()


async def test_third_request_trigger_is_not_dropped() -> None:
    async with SimulationHarness(PROFILE, ephemeral_ports=True) as harness:
        host, port = harness.get_address("barcode-scanner")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            for command, expected in (
                (b"TRIGGER\r\n", b"BARCODE=0001234567890 SCANS=1\r\n"),
                (b"STATUS?\r\n", b"STATUS=READY SCANS=1\r\n"),
                (b"TRIGGER\r\n", b"BARCODE=0001234567890 SCANS=2\r\n"),
            ):
                writer.write(command)
                await writer.drain()
                assert await asyncio.wait_for(reader.readline(), timeout=2) == expected
        finally:
            writer.close()
            await writer.wait_closed()
