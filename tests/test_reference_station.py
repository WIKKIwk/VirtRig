"""End-to-end integration test executing the independent multi-device factory station example."""

from __future__ import annotations

from examples.factory_station.run_station import run_reference_integration


async def test_factory_station_reference_integration_end_to_end() -> None:
    summary = await run_reference_integration()
    assert summary.printed_labels == 2
    assert summary.plc_retries >= 1
    assert summary.scale_retries >= 1
    assert summary.printer_retries >= 1
