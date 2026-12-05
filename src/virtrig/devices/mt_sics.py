"""Convenience builder for MT-SICS virtual weighing scale devices."""

from __future__ import annotations

from virtrig.config import DeviceConfig, FramingConfig, TransportConfig
from virtrig.protocols.mt_sics import MtSicsOptions


def build_mt_sics_scale_config(
    device_id: str,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    model: str = "VirtRig-SICS-3000",
    serial_number: str = "VR00010001",
    unit: str = "g",
    precision: int = 2,
    max_capacity: float = 3000.0,
    min_capacity: float = -50.0,
    zero_range_min: float = -200.0,
    zero_range_max: float = 200.0,
    tare_range_min: float = 0.0,
    tare_range_max: float | None = None,
    sir_interval_ms: float = 100.0,
    initial_gross_weight: float = 0.0,
    initial_tare_weight: float = 0.0,
    initial_zero_offset: float = 0.0,
    initial_stable: bool = True,
    available: bool = True,
) -> DeviceConfig:
    """Create a validated ``DeviceConfig`` for an MT-SICS virtual weighing scale."""
    opts = MtSicsOptions(
        model=model,
        serial_number=serial_number,
        unit=unit,
        precision=precision,
        max_capacity=max_capacity,
        min_capacity=min_capacity,
        zero_range_min=zero_range_min,
        zero_range_max=zero_range_max,
        tare_range_min=tare_range_min,
        tare_range_max=tare_range_max,
        sir_interval_ms=sir_interval_ms,
        initial_gross_weight=initial_gross_weight,
        initial_tare_weight=initial_tare_weight,
        initial_zero_offset=initial_zero_offset,
        initial_stable=initial_stable,
    )
    return DeviceConfig(
        id=device_id,
        protocol="mt_sics",
        transport=TransportConfig(type="tcp", host=host, port=port),
        framing=FramingConfig(mode="delimiter", delimiter="\r\n"),
        protocol_options=opts.model_dump(),
        available=available,
    )
