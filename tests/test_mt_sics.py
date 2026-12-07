"""Unit and real-network conformance tests for MtSicsScaleAdapter."""

from __future__ import annotations

import asyncio

import pytest

from virtrig.config import EngineConfig, FaultRuleConfig
from virtrig.devices.mt_sics import build_mt_sics_scale_config
from virtrig.protocols.mt_sics import MT_SICS_COMMANDS
from virtrig.testing import SimulationHarness


async def _send_sics(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    command: str,
) -> str:
    writer.write(f"{command}\r\n".encode("ascii"))
    await writer.drain()
    raw = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=2.0)
    return raw[:-2].decode("ascii")


async def test_mt_sics_identification_and_error_responses() -> None:
    """Verifies I0..I4 identification commands and ES/EL syntax/logical error responses."""
    scale_cfg = build_mt_sics_scale_config(
        "scale-id",
        model="MS3002S",
        serial_number="B123456789",
        unit="g",
        precision=2,
        max_capacity=3200.0,
    )

    async with SimulationHarness(EngineConfig(devices=[scale_cfg])) as harness:
        host, port = harness.get_address("scale-id")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            # I0 returns one CRLF-terminated line per implemented command, ending with "I0 A"
            writer.write(b"I0\r\n")
            await writer.drain()
            i0_lines: list[str] = []
            for _ in range(len(MT_SICS_COMMANDS)):
                line = (await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=2.0))[:-2]
                i0_lines.append(line.decode("ascii"))
            assert i0_lines[0] == 'I0 B 0 "I0"'
            assert i0_lines[-1] == 'I0 A 1 "TAC"'

            assert await _send_sics(reader, writer, "I1") == 'I1 A "01" "2.00" "2.00" "" ""'
            assert await _send_sics(reader, writer, "I2") == 'I2 A "MS3002S 3200.00 g"'
            assert (await _send_sics(reader, writer, "I3")).startswith('I3 A "1.00 ')
            assert await _send_sics(reader, writer, "I4") == 'I4 A "B123456789"'

            # Unknown command -> ES; unexpected argument -> EL
            assert await _send_sics(reader, writer, "UNKNOWN_CMD") == "ES"
            assert await _send_sics(reader, writer, "S EXTRA") == "EL"
        finally:
            writer.close()
            await writer.wait_closed()


async def test_mt_sics_weighing_gross_net_tare_zero_and_limits() -> None:
    """Verifies S, SI, T, TI, TA, TAC, Z, ZI, 10-char formatting, and overload/underload."""
    scale_cfg = build_mt_sics_scale_config(
        "bench-scale",
        unit="g",
        precision=2,
        max_capacity=1000.0,
        min_capacity=-20.0,
        zero_range_min=-50.0,
        zero_range_max=50.0,
        initial_gross_weight=129.07,
        initial_stable=True,
    )

    async with SimulationHarness(EngineConfig(devices=[scale_cfg])) as harness:
        host, port = harness.get_address("bench-scale")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            # Exact 10-char right-aligned weight field: "    129.07"
            s_resp = await _send_sics(reader, writer, "S")
            assert s_resp == "S S     129.07 g"

            # Unstable reading: S -> S I; SI -> S D ...
            harness.set_state("bench-scale", {"stable": False})
            assert await _send_sics(reader, writer, "S") == "S I"
            assert await _send_sics(reader, writer, "SI") == "S D     129.07 g"

            # Tare while unstable: T -> T I; TI -> TI D ...
            assert await _send_sics(reader, writer, "T") == "T I"
            assert await _send_sics(reader, writer, "TI") == "TI D     129.07 g"
            assert await _send_sics(reader, writer, "SI") == "S D       0.00 g"

            # Stabilize and add payload on top of tared container (gross = 129.07 + 250.50)
            harness.set_state("bench-scale", {"stable": True, "gross_weight": 379.57})
            assert await _send_sics(reader, writer, "S") == "S S     250.50 g"
            assert await _send_sics(reader, writer, "TA") == "TA A     129.07 g"

            # Preset tare via TA and verify invalid TA returns TA L
            assert await _send_sics(reader, writer, "TA 100.00 g") == "TA A     100.00 g"
            assert await _send_sics(reader, writer, "S") == "S S     279.57 g"
            assert await _send_sics(reader, writer, "TA 100.00 kg") == "TA L"
            assert await _send_sics(reader, writer, "TA -5 g") == "TA L"

            # Clear tare via TAC
            assert await _send_sics(reader, writer, "TAC") == "TAC A"
            assert await _send_sics(reader, writer, "S") == "S S     379.57 g"

            # Zero out of range -> Z +; within range -> Z A
            assert await _send_sics(reader, writer, "Z") == "Z +"
            harness.set_state("bench-scale", {"gross_weight": 12.5})
            assert await _send_sics(reader, writer, "Z") == "Z A"
            assert await _send_sics(reader, writer, "S") == "S S       0.00 g"

            # ZI when dynamic returns ZI D
            harness.set_state("bench-scale", {"gross_weight": 15.0, "stable": False})
            assert await _send_sics(reader, writer, "ZI") == "ZI D"

            # Overload and underload detection
            harness.set_state("bench-scale", {"gross_weight": 1500.0, "stable": True})
            assert await _send_sics(reader, writer, "S") == "S +"
            assert await _send_sics(reader, writer, "SI") == "S +"

            harness.set_state("bench-scale", {"gross_weight": -25.0})
            assert await _send_sics(reader, writer, "S") == "S -"
        finally:
            writer.close()
            await writer.wait_closed()


@pytest.mark.parametrize(
    ("precision", "unit", "gross", "net", "expected_gross", "expected_net"),
    [
        (0, "mg", 12.0, 7.0, b"S S         12 mg\r\n", b"S S         -5 mg\r\n"),
        (4, "kg", 12.3456, 7.1234, b"S S    12.3456 kg\r\n", b"S S    -5.2222 kg\r\n"),
    ],
)
async def test_mt_sics_weight_field_edges(
    precision: int,
    unit: str,
    gross: float,
    net: float,
    expected_gross: bytes,
    expected_net: bytes,
) -> None:
    scale_cfg = build_mt_sics_scale_config(
        "edge-scale",
        unit=unit,
        precision=precision,
        max_capacity=20.0,
        min_capacity=-2.0,
        initial_gross_weight=gross,
        initial_stable=True,
    )

    async with SimulationHarness(EngineConfig(devices=[scale_cfg])) as harness:
        host, port = harness.get_address("edge-scale")
        reader, writer = await asyncio.open_connection(host, port)
        try:

            async def weigh() -> bytes:
                writer.write(b"S\r\n")
                await writer.drain()
                return await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=2.0)

            assert await weigh() == expected_gross
            assert (await _send_sics(reader, writer, "T")).startswith("T S ")
            harness.set_state("edge-scale", {"gross_weight": net})
            assert await weigh() == expected_net

            harness.set_state("edge-scale", {"gross_weight": 21.0})
            assert await weigh() == b"S +\r\n"
            harness.set_state("edge-scale", {"gross_weight": -3.0})
            assert await weigh() == b"S -\r\n"
        finally:
            writer.close()
            await writer.wait_closed()


async def test_mt_sics_continuous_sir_streaming_and_reset_and_faults() -> None:
    """Verifies SIR streaming, dynamic weight updates mid-stream, @ cancel, and faults."""
    scale_cfg = build_mt_sics_scale_config(
        "stream-scale",
        serial_number="VR-STREAM-01",
        precision=1,
        unit="kg",
        max_capacity=500.0,
        sir_interval_ms=30.0,
        initial_gross_weight=10.0,
        initial_stable=False,
    )

    async with SimulationHarness(EngineConfig(devices=[scale_cfg])) as harness:
        host, port = harness.get_address("stream-scale")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            # Start SIR streaming
            first = await _send_sics(reader, writer, "SIR")
            assert first == "S D       10.0 kg"

            # Change weight & stability dynamically while SIR is streaming
            harness.set_state("stream-scale", {"gross_weight": 42.5, "stable": True})

            seen_settled = False
            for _ in range(10):
                line = (await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=1.0))[:-2].decode(
                    "ascii"
                )
                if line == "S S       42.5 kg":
                    seen_settled = True
                    break
            assert seen_settled

            # Send '@' reset to cancel SIR stream -> returns I4 A "<serial>"
            writer.write(b"@\r\n")
            await writer.drain()
            reset_ack = None
            for _ in range(10):
                line = (await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=1.0))[:-2].decode(
                    "ascii"
                )
                if line.startswith("I4 A "):
                    reset_ack = line
                    break
            assert reset_ack == 'I4 A "VR-STREAM-01"'

            # Protocol-layer fault injection: MT-SICS Transmission Error (ET)
            await harness.inject_fault(
                FaultRuleConfig(
                    id="sics-et",
                    device_id="stream-scale",
                    kind="protocol_error",
                    protocol_error_message="ET",
                    max_triggers=1,
                )
            )
            assert await _send_sics(reader, writer, "S") == "ET"
            # Next read recovers automatically
            assert await _send_sics(reader, writer, "S") == "S S       42.5 kg"
        finally:
            writer.close()
            await writer.wait_closed()
