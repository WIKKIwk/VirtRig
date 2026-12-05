"""Protocol adapter interfaces and built-in Generic TCP, Modbus TCP/RTU, and MT-SICS adapters."""

from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse, StreamProducer
from virtrig.protocols.generic_tcp import GenericTcpAdapter, GenericTcpOptions, GenericTcpRule
from virtrig.protocols.modbus_rtu import ModbusRtuAdapter
from virtrig.protocols.modbus_tcp import (
    ModbusTcpAdapter,
    ModbusTcpOptions,
    TypedModbusRegister,
    decode_modbus_registers,
    encode_modbus_registers,
)
from virtrig.protocols.mt_sics import MtSicsOptions, MtSicsScaleAdapter

__all__ = [
    "GenericTcpAdapter",
    "GenericTcpOptions",
    "GenericTcpRule",
    "ModbusRtuAdapter",
    "ModbusTcpAdapter",
    "ModbusTcpOptions",
    "MtSicsOptions",
    "MtSicsScaleAdapter",
    "ProtocolAdapter",
    "ProtocolResponse",
    "StreamProducer",
    "TypedModbusRegister",
    "decode_modbus_registers",
    "encode_modbus_registers",
]
