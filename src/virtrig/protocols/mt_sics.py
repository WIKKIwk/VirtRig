"""MT-SICS virtual industrial weighing scale adapter (Level 0 & core Level 1 subset).

Verified against official METTLER TOLEDO MT-SICS Reference Manuals (including
Document No. 11780447 "Reference Manual MT-SICS Basic-S balances").

Supported Level 0 commands:
- I0  : Inquiry of all implemented MT-SICS commands
- I1  : Inquiry of MT-SICS level and versions
- I2  : Inquiry of balance data (model and capacity)
- I3  : Inquiry of software version and type definition number
- I4  : Inquiry of serial number
- S   : Send stable net weight value
- SI  : Send net weight value immediately (stable or dynamic)
- SIR : Send net weight value immediately and repeat continuously
- Z   : Zero balance (requires stability)
- ZI  : Zero balance immediately (stable or dynamic)
- @   : Reset / cancel active commands (stops SIR stream and clears tare)

Supported Level 1 commands:
- T   : Tare balance (requires stability)
- TI  : Tare balance immediately (stable or dynamic)
- TA  : Inquiry or preset tare weight value (``TA`` or ``TA <value> <unit>``)
- TAC : Clear tare weight value

General error responses:
- ES  : Syntax error (unrecognized command)
- ET  : Transmission error (via protocol_error fault injection)
- EL  : Logical error (invalid parameter or disallowed argument)
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from virtrig.config import FaultRuleConfig, FramingConfig
from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext

MT_SICS_COMMANDS: tuple[tuple[int, str], ...] = (
    (0, "I0"),
    (0, "I1"),
    (0, "I2"),
    (0, "I3"),
    (0, "I4"),
    (0, "S"),
    (0, "SI"),
    (0, "SIR"),
    (0, "Z"),
    (0, "ZI"),
    (0, "@"),
    (1, "T"),
    (1, "TI"),
    (1, "TA"),
    (1, "TAC"),
)


class MtSicsOptions(BaseModel):
    """Validated configuration options for ``MtSicsScaleAdapter``."""

    model_config = ConfigDict(extra="forbid")

    model: str = "VirtRig-SICS-3000"
    serial_number: str = "VR00010001"
    software_version: str = "1.00"
    type_definition_number: str = "10.00.0.000.001"
    sics_levels: str = "01"
    sics_level0_version: str = "2.00"
    sics_level1_version: str = "2.00"

    unit: str = Field(default="g", min_length=1, max_length=5)
    precision: int = Field(default=2, ge=0, le=6)
    max_capacity: float = Field(default=3000.0, gt=0.0)
    min_capacity: float = Field(default=-50.0)
    zero_range_min: float = Field(default=-200.0)
    zero_range_max: float = Field(default=200.0)
    tare_range_min: float = Field(default=0.0)
    tare_range_max: float | None = None
    sir_interval_ms: float = Field(default=100.0, ge=10.0, le=60_000.0)

    initial_gross_weight: float = 0.0
    initial_tare_weight: float = 0.0
    initial_zero_offset: float = 0.0
    initial_stable: bool = True

    @model_validator(mode="after")
    def _validate_limits(self) -> MtSicsOptions:
        if self.min_capacity >= self.max_capacity:
            raise ValueError("min_capacity must be < max_capacity")
        if self.zero_range_min > self.zero_range_max:
            raise ValueError("zero_range_min must be <= zero_range_max")
        eff_tare_max = self.tare_range_max if self.tare_range_max is not None else self.max_capacity
        if self.tare_range_min > eff_tare_max:
            raise ValueError("tare_range_min must be <= tare_range_max")
        return self

    @property
    def effective_tare_max(self) -> float:
        return self.tare_range_max if self.tare_range_max is not None else self.max_capacity


class MtSicsScaleAdapter(ProtocolAdapter):
    """Stateful virtual weighing scale implementing verified MT-SICS Level 0 & 1 commands."""

    protocol_name = "mt_sics"

    def __init__(self, options: MtSicsOptions | dict[str, Any] | None = None) -> None:
        if isinstance(options, MtSicsOptions):
            self._options = options
        else:
            self._options = MtSicsOptions.model_validate(options or {})
        self._initialized_store_ids: set[int] = set()

    def default_framing(self) -> FramingConfig:
        return FramingConfig(mode="delimiter", delimiter="\r\n")

    def _ensure_state_initialized(self, state: DeviceStateStore) -> None:
        store_key = id(state)
        if store_key in self._initialized_store_ids and state.get("gross_weight") is not None:
            return
        self._initialized_store_ids.add(store_key)

        if state.get("gross_weight") is None:
            state.set("gross_weight", float(self._options.initial_gross_weight), source="init")
        if state.get("tare_weight") is None:
            state.set("tare_weight", float(self._options.initial_tare_weight), source="init")
        if state.get("zero_offset") is None:
            state.set("zero_offset", float(self._options.initial_zero_offset), source="init")
        if state.get("stable") is None:
            state.set("stable", bool(self._options.initial_stable), source="init")
        if state.get("busy") is None:
            state.set("busy", False, source="init")
        self._sync_derived_net(state, source="init")

    def _compute_weights(self, state: DeviceStateStore) -> tuple[float, float, float, float]:
        gross = float(state.get("gross_weight", 0.0))
        zero_offset = float(state.get("zero_offset", 0.0))
        tare = float(state.get("tare_weight", 0.0))
        displayed_gross = gross - zero_offset
        net = displayed_gross - tare
        return gross, zero_offset, tare, net

    def _sync_derived_net(self, state: DeviceStateStore, *, source: str = "protocol") -> float:
        _, _, _, net = self._compute_weights(state)
        rounded = round(net, self._options.precision)
        if state.get("net_weight") != rounded:
            state.set("net_weight", rounded, source=source)
        return net

    def _format_weight(self, value: float) -> str:
        """Format weight right-aligned in a 10-character field per official MT-SICS spec."""
        formatted = f"{value:.{self._options.precision}f}"
        # Normalize negative zero ("-0.00" -> "0.00").
        if float(formatted) == 0.0 and formatted.startswith("-"):
            formatted = formatted[1:]
        return f"{formatted:>10}"

    def _format_weight_reading(self, state: DeviceStateStore, *, require_stable: bool) -> bytes:
        gross, _, _, net = self._compute_weights(state)
        self._sync_derived_net(state, source="protocol")
        busy = bool(state.get("busy", False))
        stable = bool(state.get("stable", True))

        if gross > self._options.max_capacity:
            return b"S +"
        if gross < self._options.min_capacity:
            return b"S -"
        if busy:
            return b"S I"
        if require_stable and not stable:
            return b"S I"

        status = "S" if stable else "D"
        return f"S {status} {self._format_weight(net)} {self._options.unit}".encode("ascii")

    async def build_protocol_fault(
        self,
        frame: bytes,
        rule: FaultRuleConfig,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse | None:
        msg = rule.protocol_error_message or "ET"
        return ProtocolResponse(payload=msg.encode("ascii"))

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        self._ensure_state_initialized(state)
        try:
            raw_text = frame.decode("ascii").strip()
        except UnicodeDecodeError:
            return ProtocolResponse(payload=b"ET")

        if not raw_text:
            return ProtocolResponse(payload=b"ES")

        parts = raw_text.split()
        cmd = parts[0]
        args = parts[1:]
        busy = bool(state.get("busy", False))

        # --- Identification commands (Level 0) ---
        if cmd == "I0":
            if args:
                return ProtocolResponse(payload=b"EL")
            if busy:
                return ProtocolResponse(payload=b"I0 I")
            lines: list[bytes] = []
            for idx, (level, name) in enumerate(MT_SICS_COMMANDS):
                status = "A" if idx == len(MT_SICS_COMMANDS) - 1 else "B"
                lines.append(f'I0 {status} {level} "{name}"'.encode("ascii"))
            return ProtocolResponse(payloads=tuple(lines))

        if cmd == "I1":
            if args:
                return ProtocolResponse(payload=b"EL")
            if busy:
                return ProtocolResponse(payload=b"I1 I")
            reply = (
                f'I1 A "{self._options.sics_levels}" '
                f'"{self._options.sics_level0_version}" '
                f'"{self._options.sics_level1_version}" "" ""'
            )
            return ProtocolResponse(payload=reply.encode("ascii"))

        if cmd == "I2":
            if args:
                return ProtocolResponse(payload=b"EL")
            if busy:
                return ProtocolResponse(payload=b"I2 I")
            cap = f"{self._options.max_capacity:.{self._options.precision}f}"
            reply = f'I2 A "{self._options.model} {cap} {self._options.unit}"'
            return ProtocolResponse(payload=reply.encode("ascii"))

        if cmd == "I3":
            if args:
                return ProtocolResponse(payload=b"EL")
            if busy:
                return ProtocolResponse(payload=b"I3 I")
            reply = (
                f'I3 A "{self._options.software_version} {self._options.type_definition_number}"'
            )
            return ProtocolResponse(payload=reply.encode("ascii"))

        if cmd == "I4":
            if args:
                return ProtocolResponse(payload=b"EL")
            if busy:
                return ProtocolResponse(payload=b"I4 I")
            return ProtocolResponse(payload=f'I4 A "{self._options.serial_number}"'.encode("ascii"))

        # --- Weighing commands (Level 0) ---
        if cmd == "S":
            if args:
                return ProtocolResponse(payload=b"EL", stop_stream=True)
            return ProtocolResponse(
                payload=self._format_weight_reading(state, require_stable=True),
                stop_stream=True,
            )

        if cmd == "SI":
            if args:
                return ProtocolResponse(payload=b"EL", stop_stream=True)
            return ProtocolResponse(
                payload=self._format_weight_reading(state, require_stable=False),
                stop_stream=True,
            )

        if cmd == "SIR":
            if args:
                return ProtocolResponse(payload=b"EL", stop_stream=True)

            async def _produce_next() -> bytes | None:
                return self._format_weight_reading(state, require_stable=False)

            first = self._format_weight_reading(state, require_stable=False)
            return ProtocolResponse(
                payload=first,
                start_stream=_produce_next,
                stream_interval_ms=self._options.sir_interval_ms,
            )

        # --- Zeroing commands (Level 0) ---
        if cmd in ("Z", "ZI"):
            if args:
                return ProtocolResponse(payload=b"EL", stop_stream=True)
            return self._handle_zero(cmd, state)

        # --- Taring commands (Level 1) ---
        if cmd in ("T", "TI"):
            if args:
                return ProtocolResponse(payload=b"EL", stop_stream=True)
            return self._handle_tare(cmd, state)

        if cmd == "TA":
            return self._handle_ta(args, state)

        if cmd == "TAC":
            if args:
                return ProtocolResponse(payload=b"TAC L", stop_stream=True)
            if busy:
                return ProtocolResponse(payload=b"TAC I", stop_stream=True)
            state.set("tare_weight", 0.0, source="protocol")
            self._sync_derived_net(state, source="protocol")
            return ProtocolResponse(payload=b"TAC A", stop_stream=True)

        # --- Reset / Cancel command (Level 0) ---
        if cmd == "@":
            if args:
                return ProtocolResponse(payload=b"EL", stop_stream=True)
            state.set("tare_weight", 0.0, source="protocol")
            state.set("busy", False, source="protocol")
            self._sync_derived_net(state, source="protocol")
            return ProtocolResponse(
                payload=f'I4 A "{self._options.serial_number}"'.encode("ascii"),
                stop_stream=True,
            )

        return ProtocolResponse(payload=b"ES")

    def _handle_zero(self, cmd: str, state: DeviceStateStore) -> ProtocolResponse:
        gross, _, _, _ = self._compute_weights(state)
        busy = bool(state.get("busy", False))
        stable = bool(state.get("stable", True))

        if busy or (cmd == "Z" and not stable):
            return ProtocolResponse(payload=f"{cmd} I".encode("ascii"), stop_stream=True)
        if gross > self._options.zero_range_max:
            return ProtocolResponse(payload=f"{cmd} +".encode("ascii"), stop_stream=True)
        if gross < self._options.zero_range_min:
            return ProtocolResponse(payload=f"{cmd} -".encode("ascii"), stop_stream=True)

        state.set("zero_offset", gross, source="protocol")
        state.set("tare_weight", 0.0, source="protocol")
        self._sync_derived_net(state, source="protocol")

        if cmd == "Z":
            return ProtocolResponse(payload=b"Z A", stop_stream=True)
        status = "S" if stable else "D"
        return ProtocolResponse(payload=f"ZI {status}".encode("ascii"), stop_stream=True)

    def _handle_tare(self, cmd: str, state: DeviceStateStore) -> ProtocolResponse:
        gross, zero_offset, _, _ = self._compute_weights(state)
        displayed_gross = gross - zero_offset
        busy = bool(state.get("busy", False))
        stable = bool(state.get("stable", True))

        if busy or (cmd == "T" and not stable):
            return ProtocolResponse(payload=f"{cmd} I".encode("ascii"), stop_stream=True)
        if gross > self._options.max_capacity or displayed_gross > self._options.effective_tare_max:
            return ProtocolResponse(payload=f"{cmd} +".encode("ascii"), stop_stream=True)
        if gross < self._options.min_capacity or displayed_gross < self._options.tare_range_min:
            return ProtocolResponse(payload=f"{cmd} -".encode("ascii"), stop_stream=True)

        state.set("tare_weight", displayed_gross, source="protocol")
        self._sync_derived_net(state, source="protocol")
        status = "S" if stable else "D"
        reply = f"{cmd} {status} {self._format_weight(displayed_gross)} {self._options.unit}"
        return ProtocolResponse(payload=reply.encode("ascii"), stop_stream=True)

    def _handle_ta(self, args: list[str], state: DeviceStateStore) -> ProtocolResponse:
        busy = bool(state.get("busy", False))
        if busy:
            return ProtocolResponse(payload=b"TA I", stop_stream=True)

        if not args:
            tare = float(state.get("tare_weight", 0.0))
            reply = f"TA A {self._format_weight(tare)} {self._options.unit}"
            return ProtocolResponse(payload=reply.encode("ascii"), stop_stream=True)

        if len(args) != 2:
            return ProtocolResponse(payload=b"TA L", stop_stream=True)

        raw_val, raw_unit = args
        if raw_unit != self._options.unit:
            return ProtocolResponse(payload=b"TA L", stop_stream=True)
        try:
            preset = float(raw_val)
        except ValueError:
            return ProtocolResponse(payload=b"TA L", stop_stream=True)

        if preset < 0.0 or preset > self._options.effective_tare_max:
            return ProtocolResponse(payload=b"TA L", stop_stream=True)

        state.set("tare_weight", preset, source="protocol")
        self._sync_derived_net(state, source="protocol")
        reply = f"TA A {self._format_weight(preset)} {self._options.unit}"
        return ProtocolResponse(payload=reply.encode("ascii"), stop_stream=True)
