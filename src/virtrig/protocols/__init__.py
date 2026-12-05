"""Protocol adapter interfaces and built-in Generic TCP, Modbus TCP, and MT-SICS adapters."""

from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse, StreamProducer
from virtrig.protocols.generic_tcp import GenericTcpAdapter, GenericTcpOptions, GenericTcpRule
from virtrig.protocols.modbus_tcp import ModbusTcpAdapter, ModbusTcpOptions
from virtrig.protocols.mt_sics import MtSicsOptions, MtSicsScaleAdapter

__all__ = [
    "GenericTcpAdapter",
    "GenericTcpOptions",
    "GenericTcpRule",
    "ModbusTcpAdapter",
    "ModbusTcpOptions",
    "MtSicsOptions",
    "MtSicsScaleAdapter",
    "ProtocolAdapter",
    "ProtocolResponse",
    "StreamProducer",
]
