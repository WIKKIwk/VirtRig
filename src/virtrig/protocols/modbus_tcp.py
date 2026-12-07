"""Stateful Modbus TCP virtual device adapter built on pymodbus PDU codecs.

Verified against:
- MODBUS Application Protocol Specification V1.1b3 (Modbus Organization, 2012)
- MODBUS Messaging on TCP/IP Implementation Guide V1.0b (Modbus Organization, 2006)

Supported function codes:
- 0x01 Read Coils
- 0x02 Read Discrete Inputs
- 0x03 Read Holding Registers
- 0x04 Read Input Registers
- 0x05 Write Single Coil
- 0x06 Write Single Register
- 0x0F (15) Write Multiple Coils
- 0x10 (16) Write Multiple Registers

Supported standard exception codes:
- 0x01 Illegal Function
- 0x02 Illegal Data Address (including writes to read-only registers/coils)
- 0x03 Illegal Data Value
- 0x04 Server Device Failure (via protocol_error fault injection)
- 0x06 Server Device Busy (via protocol_error fault injection)
- 0x0B Gateway Target Device Failed to Respond (unknown unit ID when strict)
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pymodbus.client.mixin import ModbusClientMixin
from pymodbus.constants import ExcCodes
from pymodbus.framer import FramerBase, FramerSocket
from pymodbus.pdu import DecodePDU, ExceptionResponse, ModbusPDU
from pymodbus.pdu.bit_message import (
    ReadCoilsRequest,
    ReadCoilsResponse,
    ReadDiscreteInputsRequest,
    ReadDiscreteInputsResponse,
    WriteMultipleCoilsRequest,
    WriteMultipleCoilsResponse,
    WriteSingleCoilRequest,
    WriteSingleCoilResponse,
)
from pymodbus.pdu.register_message import (
    ReadHoldingRegistersRequest,
    ReadHoldingRegistersResponse,
    ReadInputRegistersRequest,
    ReadInputRegistersResponse,
    WriteMultipleRegistersRequest,
    WriteMultipleRegistersResponse,
    WriteSingleRegisterRequest,
    WriteSingleRegisterResponse,
)

from virtrig.config import FaultRuleConfig, FramingConfig
from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext

SUPPORTED_FUNCTION_CODES: tuple[int, ...] = (0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x0F, 0x10)

_TABLE_PREFIXES: dict[str, str] = {
    "coils": "coil",
    "discrete_inputs": "discrete_input",
    "input_registers": "input_register",
    "holding_registers": "holding_register",
}

ModbusDataTypeName = Literal[
    "int16",
    "uint16",
    "int32",
    "uint32",
    "int64",
    "uint64",
    "float32",
    "float64",
    "string",
]

_PYMODBUS_DATATYPES: dict[str, ModbusClientMixin.DATATYPE] = {
    "int16": ModbusClientMixin.DATATYPE.INT16,
    "uint16": ModbusClientMixin.DATATYPE.UINT16,
    "int32": ModbusClientMixin.DATATYPE.INT32,
    "uint32": ModbusClientMixin.DATATYPE.UINT32,
    "int64": ModbusClientMixin.DATATYPE.INT64,
    "uint64": ModbusClientMixin.DATATYPE.UINT64,
    "float32": ModbusClientMixin.DATATYPE.FLOAT32,
    "float64": ModbusClientMixin.DATATYPE.FLOAT64,
    "string": ModbusClientMixin.DATATYPE.STRING,
}


def _swap_word_bytes(registers: list[int]) -> list[int]:
    return [((r & 0x00FF) << 8) | ((r >> 8) & 0x00FF) for r in registers]


def encode_modbus_registers(
    value: int | float | str,
    data_type: ModbusDataTypeName,
    *,
    word_order: Literal["big", "little"] = "big",
    byte_order: Literal["big", "little"] = "big",
) -> list[int]:
    """Encode a typed value into 16-bit Modbus registers reusing ``pymodbus`` codecs.

    Supports all four vendor endianness conventions:
    - ABCD: ``word_order="big", byte_order="big"``
    - CDAB: ``word_order="little", byte_order="big"``
    - BADC: ``word_order="big", byte_order="little"``
    - DCBA: ``word_order="little", byte_order="little"``
    """
    dtype = _PYMODBUS_DATATYPES[data_type]
    regs = ModbusClientMixin.convert_to_registers(value, dtype, word_order=word_order)
    if byte_order == "little":
        return _swap_word_bytes(regs)
    return regs


def decode_modbus_registers(
    registers: Sequence[int],
    data_type: ModbusDataTypeName,
    *,
    word_order: Literal["big", "little"] = "big",
    byte_order: Literal["big", "little"] = "big",
) -> int | float | str:
    """Decode 16-bit Modbus registers into a typed value reusing ``pymodbus`` codecs."""
    dtype = _PYMODBUS_DATATYPES[data_type]
    reg_list = list(registers)
    normalized = _swap_word_bytes(reg_list) if byte_order == "little" else reg_list
    result = ModbusClientMixin.convert_from_registers(normalized, dtype, word_order=word_order)
    assert isinstance(result, (int, float, str))
    return result


ModbusOrderPreset = Literal["ABCD", "CDAB", "BADC", "DCBA"]

_ORDER_PRESET_MAP: dict[
    ModbusOrderPreset, tuple[Literal["big", "little"], Literal["big", "little"]]
] = {
    "ABCD": ("big", "big"),
    "CDAB": ("little", "big"),
    "BADC": ("big", "little"),
    "DCBA": ("little", "little"),
}


class TypedModbusRegister(BaseModel):
    """Declarative multi-register typed mapping (e.g. FLOAT32 / INT32 / STRING)."""

    model_config = ConfigDict(extra="forbid")

    address: int = Field(ge=0, le=65535)
    data_type: ModbusDataTypeName
    value: int | float | str
    order: ModbusOrderPreset | None = None
    word_order: Literal["big", "little"] = "big"
    byte_order: Literal["big", "little"] = "big"
    read_only: bool = False

    @model_validator(mode="after")
    def _apply_order_preset(self) -> TypedModbusRegister:
        if self.order is not None:
            self.word_order, self.byte_order = _ORDER_PRESET_MAP[self.order]
        return self

    def to_register_map(self) -> dict[int, int]:
        regs = encode_modbus_registers(
            self.value,
            self.data_type,
            word_order=self.word_order,
            byte_order=self.byte_order,
        )
        if self.address + len(regs) > 65536:
            raise ValueError(
                f"Typed register at {self.address} ({self.data_type}) exceeds address space 65535"
            )
        return {self.address + idx: val for idx, val in enumerate(regs)}


class ModbusTcpOptions(BaseModel):
    """Validated configuration options for ``ModbusTcpAdapter``."""

    model_config = ConfigDict(extra="forbid")

    unit_ids: list[int] = Field(default_factory=lambda: [1])
    strict_unit_id: bool = True
    unknown_unit_behavior: Literal["exception", "ignore"] = "exception"

    coils: dict[int, bool] = Field(default_factory=dict)
    discrete_inputs: dict[int, bool] = Field(default_factory=dict)
    input_registers: dict[int, int] = Field(default_factory=dict)
    holding_registers: dict[int, int] = Field(default_factory=dict)
    typed_input_registers: list[TypedModbusRegister] = Field(default_factory=list)
    typed_holding_registers: list[TypedModbusRegister] = Field(default_factory=list)

    # Optional contiguous block sizes (0-based addresses initialized to False / 0).
    coil_count: int = Field(default=0, ge=0, le=65536)
    discrete_input_count: int = Field(default=0, ge=0, le=65536)
    input_register_count: int = Field(default=0, ge=0, le=65536)
    holding_register_count: int = Field(default=0, ge=0, le=65536)

    read_only_coils: list[int] = Field(default_factory=list)
    read_only_holding_registers: list[int] = Field(default_factory=list)
    allow_unmapped_reads: bool = False

    @model_validator(mode="after")
    def _validate_options(self) -> ModbusTcpOptions:
        if not self.unit_ids:
            raise ValueError("unit_ids must contain at least one unit identifier")
        for uid in self.unit_ids:
            if not (0 <= uid <= 255):
                raise ValueError(f"Modbus unit_id {uid} out of range 0..255")
        for table_name, table in (
            ("input_registers", self.input_registers),
            ("holding_registers", self.holding_registers),
        ):
            for addr, val in table.items():
                if not (0 <= addr <= 65535):
                    raise ValueError(f"{table_name} address {addr} out of range 0..65535")
                if not (0 <= val <= 0xFFFF):
                    raise ValueError(f"{table_name}[{addr}] value {val} out of uint16 range")
        for table_name, btable in (
            ("coils", self.coils),
            ("discrete_inputs", self.discrete_inputs),
        ):
            for addr in btable:
                if not (0 <= addr <= 65535):
                    raise ValueError(f"{table_name} address {addr} out of range 0..65535")
        for typed_list in (self.typed_input_registers, self.typed_holding_registers):
            for entry in typed_list:
                entry.to_register_map()
        return self


class ModbusTcpAdapter(ProtocolAdapter):
    """Stateful Modbus TCP server adapter leveraging ``pymodbus`` PDU codecs."""

    protocol_name = "modbus_tcp"

    def __init__(self, options: ModbusTcpOptions | dict[str, Any] | None = None) -> None:
        if isinstance(options, ModbusTcpOptions):
            self._options = options
        else:
            self._options = ModbusTcpOptions.model_validate(options or {})

        self._framer: FramerBase = self._create_framer()
        self._unit_ids = set(self._options.unit_ids)
        self._ro_coils = set(self._options.read_only_coils)
        self._ro_holding = set(self._options.read_only_holding_registers)
        for entry in self._options.typed_holding_registers:
            if entry.read_only:
                self._ro_holding.update(entry.to_register_map().keys())
        self._initialized_store_ids: set[int] = set()

    def _create_framer(self) -> FramerBase:
        return FramerSocket(DecodePDU(is_server=True))

    def _unpack_request_frame(self, frame: bytes) -> tuple[int, int, bytes] | None:
        """Extract ``(tid, unit_id, pdu_bytes)`` from an MBAP TCP ADU, or ``None`` to ignore."""
        if len(frame) < 8:
            return None
        tid = int.from_bytes(frame[0:2], "big")
        protocol_id = int.from_bytes(frame[2:4], "big")
        if protocol_id != 0:
            return None
        unit_id = frame[6]
        pdu_bytes = frame[7:]
        return tid, unit_id, pdu_bytes

    def default_framing(self) -> FramingConfig:
        return FramingConfig(mode="modbus_mbap", max_frame_bytes=260)

    def _ensure_state_initialized(self, state: DeviceStateStore) -> None:
        store_key = id(state)
        if store_key in self._initialized_store_ids and state.get("holding_registers") is not None:
            return
        self._initialized_store_ids.add(store_key)

        coils: dict[int, bool] = {i: False for i in range(self._options.coil_count)}
        coils.update(self._options.coils)
        if isinstance(state.get("coils"), dict):
            coils.update({int(k): bool(v) for k, v in state.get("coils").items()})

        discrete_inputs: dict[int, bool] = {
            i: False for i in range(self._options.discrete_input_count)
        }
        discrete_inputs.update(self._options.discrete_inputs)
        if isinstance(state.get("discrete_inputs"), dict):
            discrete_inputs.update(
                {int(k): bool(v) for k, v in state.get("discrete_inputs").items()}
            )

        input_registers: dict[int, int] = {i: 0 for i in range(self._options.input_register_count)}
        for entry in self._options.typed_input_registers:
            input_registers.update(entry.to_register_map())
        input_registers.update(self._options.input_registers)
        if isinstance(state.get("input_registers"), dict):
            input_registers.update(
                {int(k): int(v) & 0xFFFF for k, v in state.get("input_registers").items()}
            )

        holding_registers: dict[int, int] = {
            i: 0 for i in range(self._options.holding_register_count)
        }
        for entry in self._options.typed_holding_registers:
            holding_registers.update(entry.to_register_map())
        holding_registers.update(self._options.holding_registers)
        if isinstance(state.get("holding_registers"), dict):
            holding_registers.update(
                {int(k): int(v) & 0xFFFF for k, v in state.get("holding_registers").items()}
            )

        state.set("coils", coils, source="init")
        state.set("discrete_inputs", discrete_inputs, source="init")
        state.set("input_registers", input_registers, source="init")
        state.set("holding_registers", holding_registers, source="init")

    def _read_table(self, state: DeviceStateStore, table_name: str) -> dict[int, Any]:
        """Read a register/bit table, merging any dot-notation dynamic overrides."""
        raw = state.get(table_name)
        table: dict[int, Any] = {int(k): v for k, v in raw.items()} if isinstance(raw, dict) else {}

        prefix = f"{_TABLE_PREFIXES[table_name]}."
        snap = state.snapshot()
        for key, value in snap.items():
            if key.startswith(prefix):
                suffix = key[len(prefix) :]
                if suffix.isdigit():
                    addr = int(suffix)
                    if table_name in ("coils", "discrete_inputs"):
                        table[addr] = bool(value)
                    else:
                        table[addr] = int(value) & 0xFFFF
        return table

    def _write_table_values(
        self,
        state: DeviceStateStore,
        table_name: str,
        updates: dict[int, Any],
    ) -> None:
        table = self._read_table(state, table_name)
        prefix = f"{_TABLE_PREFIXES[table_name]}."
        for addr, val in updates.items():
            table[addr] = val
            # Keep any existing dot-notation key consistent if a scenario used it.
            dot_key = f"{prefix}{addr}"
            if state.get(dot_key) is not None:
                state.set(dot_key, val, source="protocol")
        state.set(table_name, table, source="protocol")

    async def build_protocol_fault(
        self,
        frame: bytes,
        rule: FaultRuleConfig,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse | None:
        unpacked = self._unpack_request_frame(frame)
        if unpacked is None or not unpacked[2]:
            return None
        tid, unit_id, pdu_bytes = unpacked
        fc = pdu_bytes[0]
        exc_code = (
            rule.protocol_error_code
            if rule.protocol_error_code is not None
            else int(ExcCodes.DEVICE_FAILURE)
        )
        exc_pdu = ExceptionResponse(
            function_code=fc,
            exception_code=exc_code,
            device_id=unit_id,
            transaction=tid,
        )
        return ProtocolResponse(payload=self._framer.buildFrame(exc_pdu), encode_frame=False)

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        self._ensure_state_initialized(state)
        unpacked = self._unpack_request_frame(frame)
        if unpacked is None or not unpacked[2]:
            return ProtocolResponse(payload=None)

        tid, unit_id, pdu_bytes = unpacked
        fc = pdu_bytes[0]

        if self._options.strict_unit_id and unit_id not in self._unit_ids:
            if self._options.unknown_unit_behavior == "ignore":
                return ProtocolResponse(payload=None)
            return self._exception_response(
                fc, ExcCodes.GATEWAY_NO_RESPONSE, unit_id=unit_id, tid=tid
            )

        if fc not in SUPPORTED_FUNCTION_CODES:
            return self._exception_response(fc, ExcCodes.ILLEGAL_FUNCTION, unit_id=unit_id, tid=tid)

        # Validate raw request PDU bounds before/alongside pymodbus decoding.
        if fc == 0x05 and len(pdu_bytes) == 5:
            raw_coil_val = int.from_bytes(pdu_bytes[3:5], "big")
            if raw_coil_val not in (0x0000, 0xFF00):
                return self._exception_response(
                    fc, ExcCodes.ILLEGAL_VALUE, unit_id=unit_id, tid=tid
                )

        if fc == 0x0F and len(pdu_bytes) >= 6:
            qty = int.from_bytes(pdu_bytes[3:5], "big")
            byte_count = pdu_bytes[5]
            expected_bytes = (qty + 7) // 8
            if (
                not (1 <= qty <= 1968)
                or byte_count != expected_bytes
                or len(pdu_bytes) != 6 + byte_count
            ):
                return self._exception_response(
                    fc, ExcCodes.ILLEGAL_VALUE, unit_id=unit_id, tid=tid
                )

        if fc == 0x10 and len(pdu_bytes) >= 6:
            qty = int.from_bytes(pdu_bytes[3:5], "big")
            byte_count = pdu_bytes[5]
            if not (1 <= qty <= 123) or byte_count != qty * 2 or len(pdu_bytes) != 6 + byte_count:
                return self._exception_response(
                    fc, ExcCodes.ILLEGAL_VALUE, unit_id=unit_id, tid=tid
                )

        try:
            _, pdu = self._framer.handleFrame(frame, exp_devid=unit_id, exp_tid=tid)
        except Exception:
            return self._exception_response(fc, ExcCodes.ILLEGAL_VALUE, unit_id=unit_id, tid=tid)

        if pdu is None:
            return self._exception_response(fc, ExcCodes.ILLEGAL_VALUE, unit_id=unit_id, tid=tid)

        response_pdu = self._dispatch_pdu(pdu, state, unit_id=unit_id, tid=tid)
        wire = self._framer.buildFrame(response_pdu)
        return ProtocolResponse(payload=wire, encode_frame=False)

    def _dispatch_pdu(
        self,
        pdu: ModbusPDU,
        state: DeviceStateStore,
        *,
        unit_id: int,
        tid: int,
    ) -> ModbusPDU:
        if isinstance(pdu, ReadCoilsRequest):
            return self._handle_read_bits(
                pdu, state, "coils", ReadCoilsResponse, unit_id=unit_id, tid=tid
            )
        if isinstance(pdu, ReadDiscreteInputsRequest):
            return self._handle_read_bits(
                pdu,
                state,
                "discrete_inputs",
                ReadDiscreteInputsResponse,
                unit_id=unit_id,
                tid=tid,
            )
        if isinstance(pdu, ReadHoldingRegistersRequest):
            return self._handle_read_registers(
                pdu,
                state,
                "holding_registers",
                ReadHoldingRegistersResponse,
                unit_id=unit_id,
                tid=tid,
            )
        if isinstance(pdu, ReadInputRegistersRequest):
            return self._handle_read_registers(
                pdu,
                state,
                "input_registers",
                ReadInputRegistersResponse,
                unit_id=unit_id,
                tid=tid,
            )
        if isinstance(pdu, WriteSingleCoilRequest):
            return self._handle_write_single_coil(pdu, state, unit_id=unit_id, tid=tid)
        if isinstance(pdu, WriteSingleRegisterRequest):
            return self._handle_write_single_register(pdu, state, unit_id=unit_id, tid=tid)
        if isinstance(pdu, WriteMultipleCoilsRequest):
            return self._handle_write_multiple_coils(pdu, state, unit_id=unit_id, tid=tid)
        if isinstance(pdu, WriteMultipleRegistersRequest):
            return self._handle_write_multiple_registers(pdu, state, unit_id=unit_id, tid=tid)

        return ExceptionResponse(
            function_code=pdu.function_code,
            exception_code=int(ExcCodes.ILLEGAL_FUNCTION),
            device_id=unit_id,
            transaction=tid,
        )

    def _handle_read_bits(
        self,
        pdu: ReadCoilsRequest | ReadDiscreteInputsRequest,
        state: DeviceStateStore,
        table_name: str,
        response_cls: type[ReadCoilsResponse] | type[ReadDiscreteInputsResponse],
        *,
        unit_id: int,
        tid: int,
    ) -> ModbusPDU:
        if not (1 <= pdu.count <= 2000):
            return ExceptionResponse(
                pdu.function_code, int(ExcCodes.ILLEGAL_VALUE), device_id=unit_id, transaction=tid
            )
        table = self._read_table(state, table_name)
        bits: list[bool] = []
        for addr in range(pdu.address, pdu.address + pdu.count):
            if addr > 65535 or (addr not in table and not self._options.allow_unmapped_reads):
                return ExceptionResponse(
                    pdu.function_code,
                    int(ExcCodes.ILLEGAL_ADDRESS),
                    device_id=unit_id,
                    transaction=tid,
                )
            bits.append(bool(table.get(addr, False)))
        return response_cls(bits=bits, dev_id=unit_id, transaction_id=tid)

    def _handle_read_registers(
        self,
        pdu: ReadHoldingRegistersRequest | ReadInputRegistersRequest,
        state: DeviceStateStore,
        table_name: str,
        response_cls: type[ReadHoldingRegistersResponse] | type[ReadInputRegistersResponse],
        *,
        unit_id: int,
        tid: int,
    ) -> ModbusPDU:
        if not (1 <= pdu.count <= 125):
            return ExceptionResponse(
                pdu.function_code, int(ExcCodes.ILLEGAL_VALUE), device_id=unit_id, transaction=tid
            )
        table = self._read_table(state, table_name)
        values: list[int] = []
        for addr in range(pdu.address, pdu.address + pdu.count):
            if addr > 65535 or (addr not in table and not self._options.allow_unmapped_reads):
                return ExceptionResponse(
                    pdu.function_code,
                    int(ExcCodes.ILLEGAL_ADDRESS),
                    device_id=unit_id,
                    transaction=tid,
                )
            values.append(int(table.get(addr, 0)) & 0xFFFF)
        return response_cls(registers=values, dev_id=unit_id, transaction_id=tid)

    def _handle_write_single_coil(
        self,
        pdu: WriteSingleCoilRequest,
        state: DeviceStateStore,
        *,
        unit_id: int,
        tid: int,
    ) -> ModbusPDU:
        table = self._read_table(state, "coils")
        addr = pdu.address
        if (
            addr > 65535
            or addr in self._ro_coils
            or (addr not in table and not self._options.allow_unmapped_reads)
        ):
            return ExceptionResponse(
                pdu.function_code,
                int(ExcCodes.ILLEGAL_ADDRESS),
                device_id=unit_id,
                transaction=tid,
            )
        bit_value = bool(pdu.bits[0]) if pdu.bits else False
        self._write_table_values(state, "coils", {addr: bit_value})
        return WriteSingleCoilResponse(
            address=addr, bits=[bit_value], dev_id=unit_id, transaction_id=tid
        )

    def _handle_write_single_register(
        self,
        pdu: WriteSingleRegisterRequest,
        state: DeviceStateStore,
        *,
        unit_id: int,
        tid: int,
    ) -> ModbusPDU:
        table = self._read_table(state, "holding_registers")
        addr = pdu.address
        if (
            addr > 65535
            or addr in self._ro_holding
            or (addr not in table and not self._options.allow_unmapped_reads)
        ):
            return ExceptionResponse(
                pdu.function_code,
                int(ExcCodes.ILLEGAL_ADDRESS),
                device_id=unit_id,
                transaction=tid,
            )
        val = int(pdu.registers[0]) & 0xFFFF if pdu.registers else 0
        self._write_table_values(state, "holding_registers", {addr: val})
        return WriteSingleRegisterResponse(
            address=addr, registers=[val], dev_id=unit_id, transaction_id=tid
        )

    def _handle_write_multiple_coils(
        self,
        pdu: WriteMultipleCoilsRequest,
        state: DeviceStateStore,
        *,
        unit_id: int,
        tid: int,
    ) -> ModbusPDU:
        count = pdu.count
        if not (1 <= count <= 1968):
            return ExceptionResponse(
                pdu.function_code, int(ExcCodes.ILLEGAL_VALUE), device_id=unit_id, transaction=tid
            )
        table = self._read_table(state, "coils")
        updates: dict[int, bool] = {}
        for idx in range(count):
            addr = pdu.address + idx
            if (
                addr > 65535
                or addr in self._ro_coils
                or (addr not in table and not self._options.allow_unmapped_reads)
            ):
                return ExceptionResponse(
                    pdu.function_code,
                    int(ExcCodes.ILLEGAL_ADDRESS),
                    device_id=unit_id,
                    transaction=tid,
                )
            updates[addr] = bool(pdu.bits[idx])
        self._write_table_values(state, "coils", updates)
        return WriteMultipleCoilsResponse(
            address=pdu.address, count=count, dev_id=unit_id, transaction_id=tid
        )

    def _handle_write_multiple_registers(
        self,
        pdu: WriteMultipleRegistersRequest,
        state: DeviceStateStore,
        *,
        unit_id: int,
        tid: int,
    ) -> ModbusPDU:
        count = len(pdu.registers)
        if not (1 <= count <= 123):
            return ExceptionResponse(
                pdu.function_code, int(ExcCodes.ILLEGAL_VALUE), device_id=unit_id, transaction=tid
            )
        table = self._read_table(state, "holding_registers")
        updates: dict[int, int] = {}
        for idx, reg_val in enumerate(pdu.registers):
            addr = pdu.address + idx
            if (
                addr > 65535
                or addr in self._ro_holding
                or (addr not in table and not self._options.allow_unmapped_reads)
            ):
                return ExceptionResponse(
                    pdu.function_code,
                    int(ExcCodes.ILLEGAL_ADDRESS),
                    device_id=unit_id,
                    transaction=tid,
                )
            updates[addr] = int(reg_val) & 0xFFFF
        self._write_table_values(state, "holding_registers", updates)
        return WriteMultipleRegistersResponse(
            address=pdu.address, count=count, dev_id=unit_id, transaction_id=tid
        )

    def _exception_response(
        self,
        function_code: int,
        exception_code: ExcCodes,
        *,
        unit_id: int,
        tid: int,
    ) -> ProtocolResponse:
        pdu = ExceptionResponse(
            function_code=function_code,
            exception_code=int(exception_code),
            device_id=unit_id,
            transaction=tid,
        )
        return ProtocolResponse(payload=self._framer.buildFrame(pdu), encode_frame=False)
