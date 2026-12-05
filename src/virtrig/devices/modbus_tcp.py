"""Convenience builder for Modbus TCP virtual devices."""

from __future__ import annotations

from typing import Literal

from virtrig.config import DeviceConfig, FramingConfig, TransportConfig
from virtrig.protocols.modbus_tcp import ModbusTcpOptions, TypedModbusRegister


def build_modbus_tcp_device_config(
    device_id: str,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    unit_ids: list[int] | None = None,
    strict_unit_id: bool = True,
    unknown_unit_behavior: Literal["exception", "ignore"] = "exception",
    coils: dict[int, bool] | None = None,
    discrete_inputs: dict[int, bool] | None = None,
    input_registers: dict[int, int] | None = None,
    holding_registers: dict[int, int] | None = None,
    typed_input_registers: list[TypedModbusRegister] | None = None,
    typed_holding_registers: list[TypedModbusRegister] | None = None,
    coil_count: int = 0,
    discrete_input_count: int = 0,
    input_register_count: int = 0,
    holding_register_count: int = 0,
    read_only_coils: list[int] | None = None,
    read_only_holding_registers: list[int] | None = None,
    allow_unmapped_reads: bool = False,
    available: bool = True,
) -> DeviceConfig:
    """Create a validated ``DeviceConfig`` for a Modbus TCP virtual device."""
    opts = ModbusTcpOptions(
        unit_ids=unit_ids if unit_ids is not None else [1],
        strict_unit_id=strict_unit_id,
        unknown_unit_behavior=unknown_unit_behavior,
        coils=dict(coils or {}),
        discrete_inputs=dict(discrete_inputs or {}),
        input_registers=dict(input_registers or {}),
        holding_registers=dict(holding_registers or {}),
        typed_input_registers=list(typed_input_registers or []),
        typed_holding_registers=list(typed_holding_registers or []),
        coil_count=coil_count,
        discrete_input_count=discrete_input_count,
        input_register_count=input_register_count,
        holding_register_count=holding_register_count,
        read_only_coils=list(read_only_coils or []),
        read_only_holding_registers=list(read_only_holding_registers or []),
        allow_unmapped_reads=allow_unmapped_reads,
    )
    return DeviceConfig(
        id=device_id,
        protocol="modbus_tcp",
        transport=TransportConfig(type="tcp", host=host, port=port),
        framing=FramingConfig(mode="modbus_mbap", max_frame_bytes=260),
        protocol_options=opts.model_dump(),
        available=available,
    )
