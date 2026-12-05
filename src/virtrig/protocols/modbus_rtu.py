"""Stateful Modbus RTU virtual device adapter built on pymodbus FramerRTU.

Shares all register, coil, typed-register, unit-ID, read-only, and exception
logic with ``ModbusTcpAdapter``, swapping only the wire framing/CRC layer to
``pymodbus.framer.FramerRTU``.

Works over:
- ``tcp`` transport (Modbus RTU-over-TCP, cross-platform on Linux/macOS/Windows).
- ``pty`` transport (POSIX pseudo-terminal on Linux/macOS).
"""

from __future__ import annotations

from pymodbus.framer import FramerBase, FramerRTU
from pymodbus.pdu import DecodePDU

from virtrig.config import FramingConfig
from virtrig.protocols.modbus_tcp import ModbusTcpAdapter


class ModbusRtuAdapter(ModbusTcpAdapter):
    """Stateful Modbus RTU server adapter leveraging ``pymodbus`` ``FramerRTU``."""

    protocol_name = "modbus_rtu"

    def _create_framer(self) -> FramerBase:
        return FramerRTU(DecodePDU(is_server=True))

    def default_framing(self) -> FramingConfig:
        return FramingConfig(mode="modbus_rtu", max_frame_bytes=256)

    def _unpack_request_frame(self, frame: bytes) -> tuple[int, int, bytes] | None:
        """Verify RTU CRC-16 via ``FramerRTU.check_CRC`` and extract ``(0, unit_id, pdu_bytes)``.

        Per MODBUS over Serial Line V1.02 §2.5.1.2, frames failing CRC verification
        are silently discarded without sending an exception response.
        """
        if len(frame) < 4:
            return None
        crc_val = (frame[-2] << 8) | frame[-1]
        if not FramerRTU.check_CRC(frame[:-2], crc_val):
            return None
        unit_id = frame[0]
        pdu_bytes = frame[1:-2]
        return 0, unit_id, pdu_bytes
