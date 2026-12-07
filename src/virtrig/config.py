"""Pydantic v2 declarative configuration schemas for VirtRig profiles and scenarios."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

FramingMode = Literal[
    "delimiter",
    "length_prefix",
    "fixed_length",
    "modbus_mbap",
    "modbus_rtu",
    "raw",
]
FaultLayer = Literal["transport", "protocol", "device"]
FaultKind = Literal[
    "delay",
    "timeout",
    "drop_response",
    "disconnect",
    "malformed_payload",
    "protocol_error",
    "partial_response",
    "state_change",
    "unavailable",
    "connection_refused",
]
ScenarioAction = Literal[
    "wait",
    "wait_for_event",
    "inject_fault",
    "remove_fault",
    "clear_faults",
    "set_state",
    "set_unavailable",
    "set_available",
    "set_connection_refused",
    "clear_connection_refused",
    "disconnect_clients",
    "assert_state",
    "assert_event_count",
    "assert_fault_triggered",
]

TRANSPORT_FAULT_KINDS: frozenset[str] = frozenset(
    {
        "delay",
        "timeout",
        "drop_response",
        "disconnect",
        "partial_response",
        "unavailable",
        "connection_refused",
    }
)
PROTOCOL_FAULT_KINDS: frozenset[str] = frozenset({"malformed_payload", "protocol_error"})
DEVICE_FAULT_KINDS: frozenset[str] = frozenset({"state_change"})


class FramingConfig(BaseModel):
    """Configures how raw byte streams are split into protocol frames."""

    model_config = ConfigDict(extra="forbid")

    mode: FramingMode = "delimiter"
    delimiter: str = "\n"
    delimiter_hex: str | None = None
    include_delimiter: bool = False
    length_field_bytes: Literal[1, 2, 4] = 2
    byteorder: Literal["big", "little"] = "big"
    fixed_length: int | None = None
    max_frame_bytes: int = Field(default=65536, ge=1, le=16_777_216)

    @model_validator(mode="after")
    def _validate_framing(self) -> FramingConfig:
        if self.mode == "fixed_length" and (self.fixed_length is None or self.fixed_length < 1):
            raise ValueError("fixed_length must be >= 1 when framing.mode == 'fixed_length'")
        if self.delimiter_hex is not None:
            try:
                raw = bytes.fromhex(self.delimiter_hex)
            except ValueError as exc:
                raise ValueError(f"Invalid delimiter_hex: {exc}") from exc
            if not raw:
                raise ValueError("delimiter_hex must decode to at least 1 byte")
        elif self.mode == "delimiter" and not self.delimiter:
            raise ValueError("delimiter must be non-empty when framing.mode == 'delimiter'")
        return self

    def resolved_delimiter(self) -> bytes:
        if self.delimiter_hex is not None:
            return bytes.fromhex(self.delimiter_hex)
        return self.delimiter.encode("utf-8")


class TransportConfig(BaseModel):
    """Configures a virtual device's transport endpoint."""

    model_config = ConfigDict(extra="forbid")

    type: str = "tcp"
    host: str = "127.0.0.1"
    port: int = Field(default=0, ge=0, le=65535)
    options: dict[str, Any] = Field(default_factory=dict)


class FaultRuleConfig(BaseModel):
    """Declarative specification of a reproducible transport, protocol, or device fault."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    device_id: str | None = None
    kind: FaultKind
    enabled: bool = True
    probability: float = Field(default=1.0, ge=0.0, le=1.0)
    on_request_number: int | None = Field(default=None, ge=1)
    min_request_number: int | None = Field(default=None, ge=1)
    max_triggers: int | None = Field(default=None, ge=1)
    match_payload: str | None = None
    match_hex: str | None = None

    # Parameters for specific fault kinds:
    delay_ms: float = Field(default=0.0, ge=0.0)
    jitter_ms: float = Field(default=0.0, ge=0.0)
    timeout_ms: float = Field(default=5000.0, ge=0.0)
    disconnect_phase: Literal["before_response", "after_response"] = "before_response"
    malformed_mode: Literal["corrupt_bytes", "truncate", "replace"] = "corrupt_bytes"
    malformed_payload: str | None = None
    malformed_payload_hex: str | None = None
    truncate_bytes: int = Field(default=4, ge=0)
    partial_chunk_size: int = Field(default=2, ge=1)
    partial_delay_ms: float = Field(default=20.0, ge=0.0)
    partial_truncate_to: int | None = Field(default=None, ge=0)
    protocol_error_code: int | None = Field(default=None, ge=0, le=255)
    protocol_error_message: str | None = None
    state_updates: dict[str, Any] = Field(default_factory=dict)

    @property
    def fault_layer(self) -> FaultLayer:
        """Classify this fault as transport-layer, protocol-layer, or device-state-layer."""
        if self.kind in PROTOCOL_FAULT_KINDS:
            return "protocol"
        if self.kind in DEVICE_FAULT_KINDS:
            return "device"
        return "transport"

    @model_validator(mode="after")
    def _validate_fields(self) -> FaultRuleConfig:
        if self.match_hex is not None:
            try:
                bytes.fromhex(self.match_hex)
            except ValueError as exc:
                raise ValueError(f"Invalid match_hex: {exc}") from exc
        if self.malformed_payload_hex is not None:
            try:
                bytes.fromhex(self.malformed_payload_hex)
            except ValueError as exc:
                raise ValueError(f"Invalid malformed_payload_hex: {exc}") from exc
        if self.match_payload is not None:
            try:
                re.compile(self.match_payload)
            except re.error as exc:
                raise ValueError(f"Invalid match_payload regex: {exc}") from exc
        return self


class DeviceConfig(BaseModel):
    """Declarative configuration for a single virtual device."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    protocol: str = "generic_tcp"
    transport: TransportConfig = Field(default_factory=TransportConfig)
    framing: FramingConfig | None = None
    initial_state: dict[str, Any] = Field(default_factory=dict)
    protocol_options: dict[str, Any] = Field(default_factory=dict)
    available: bool = True


class ScenarioStepConfig(BaseModel):
    """One declarative step inside a test or failure scenario."""

    model_config = ConfigDict(extra="forbid")

    action: ScenarioAction
    duration_ms: float = Field(default=0.0, ge=0.0)
    device_id: str | None = None
    fault: FaultRuleConfig | None = None
    fault_id: str | None = None
    state_updates: dict[str, Any] = Field(default_factory=dict)
    # Fields for wait_for_event and declarative assertions:
    event_kind: str | None = None
    match_preview: str | None = None
    timeout_ms: float = Field(default=5000.0, gt=0.0)
    expected_state: dict[str, Any] = Field(default_factory=dict)
    min_count: int = Field(default=1, ge=0)
    max_count: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _validate_step(self) -> ScenarioStepConfig:
        if self.action == "inject_fault" and self.fault is None:
            raise ValueError("inject_fault step requires 'fault'")
        if self.action == "remove_fault" and not self.fault_id:
            raise ValueError("remove_fault step requires 'fault_id'")
        if (
            self.action
            in {
                "set_unavailable",
                "set_available",
                "set_connection_refused",
                "clear_connection_refused",
                "set_state",
                "assert_state",
            }
            and not self.device_id
        ):
            raise ValueError(f"{self.action} step requires 'device_id'")
        if self.action == "assert_state" and not self.expected_state:
            raise ValueError("assert_state step requires non-empty 'expected_state'")
        if self.action in {"wait_for_event", "assert_event_count"} and not self.event_kind:
            raise ValueError(f"{self.action} step requires 'event_kind'")
        if self.action == "assert_fault_triggered" and not self.fault_id:
            raise ValueError("assert_fault_triggered step requires 'fault_id'")
        if self.max_count is not None and self.max_count < self.min_count:
            raise ValueError("max_count must be >= min_count")
        if self.match_preview is not None:
            try:
                re.compile(self.match_preview)
            except re.error as exc:
                raise ValueError(f"Invalid match_preview regex: {exc}") from exc
        return self


class RequestTriggerConfig(BaseModel):
    """Declarative request-triggered hook executed when a matching frame arrives."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    device_id: str = Field(min_length=1)
    on_request_number: int | None = Field(default=None, ge=1)
    match_payload: str | None = None
    match_hex: str | None = None
    max_triggers: int | None = Field(default=1, ge=1)
    emit_event: str | None = None
    actions: list[ScenarioStepConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_trigger(self) -> RequestTriggerConfig:
        if self.match_hex is not None:
            try:
                bytes.fromhex(self.match_hex)
            except ValueError as exc:
                raise ValueError(f"Invalid trigger match_hex: {exc}") from exc
        if self.match_payload is not None:
            try:
                re.compile(self.match_payload)
            except re.error as exc:
                raise ValueError(f"Invalid trigger match_payload regex: {exc}") from exc
        if not self.actions and not self.emit_event:
            raise ValueError("Request trigger must specify at least one action or emit_event")
        return self


class ScenarioAssertionConfig(BaseModel):
    """Declarative assertion verified at the end of a scenario."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["state", "event_count", "fault_triggered", "protocol_interaction"]
    device_id: str | None = None
    expected_state: dict[str, Any] = Field(default_factory=dict)
    event_kind: str | None = None
    fault_id: str | None = None
    match_preview: str | None = None
    min_count: int = Field(default=1, ge=0)
    max_count: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _validate_assertion(self) -> ScenarioAssertionConfig:
        if self.kind == "state" and (not self.device_id or not self.expected_state):
            raise ValueError("state assertion requires 'device_id' and 'expected_state'")
        if self.kind == "event_count" and not self.event_kind:
            raise ValueError("event_count assertion requires 'event_kind'")
        if self.kind == "fault_triggered" and not self.fault_id:
            raise ValueError("fault_triggered assertion requires 'fault_id'")
        if self.kind == "protocol_interaction" and not self.device_id:
            raise ValueError("protocol_interaction assertion requires 'device_id'")
        if self.max_count is not None and self.max_count < self.min_count:
            raise ValueError("max_count must be >= min_count")
        if self.match_preview is not None:
            try:
                re.compile(self.match_preview)
            except re.error as exc:
                raise ValueError(f"Invalid assertion match_preview regex: {exc}") from exc
        return self


class ScenarioConfig(BaseModel):
    """Named sequence of timed fault, state, trigger, and assertion transitions."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    description: str = ""
    seed: int | None = None
    initial_states: dict[str, dict[str, Any]] = Field(default_factory=dict)
    triggers: list[RequestTriggerConfig] = Field(default_factory=list)
    steps: list[ScenarioStepConfig] = Field(default_factory=list)
    assertions: list[ScenarioAssertionConfig] = Field(default_factory=list)


class EngineConfig(BaseModel):
    """Top-level VirtRig simulation configuration."""

    model_config = ConfigDict(extra="forbid")

    seed: int = 0
    devices: list[DeviceConfig] = Field(default_factory=list)
    faults: list[FaultRuleConfig] = Field(default_factory=list)
    scenarios: list[ScenarioConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_references(self) -> EngineConfig:
        device_ids = [d.id for d in self.devices]
        if len(device_ids) != len(set(device_ids)):
            raise ValueError("Device IDs must be unique")
        known_devices = set(device_ids)

        scenario_names = [s.name for s in self.scenarios]
        if len(scenario_names) != len(set(scenario_names)):
            raise ValueError("Scenario names must be unique")

        if known_devices:
            for fault in self.faults:
                if fault.device_id is not None and fault.device_id not in known_devices:
                    raise ValueError(
                        f"Fault {fault.id!r} references unknown device_id {fault.device_id!r}"
                    )
            for scenario in self.scenarios:
                for dev_id in scenario.initial_states:
                    if dev_id not in known_devices:
                        raise ValueError(
                            f"Scenario {scenario.name!r} initial_states references unknown "
                            f"device_id {dev_id!r}"
                        )
                for trigger in scenario.triggers:
                    if trigger.device_id not in known_devices:
                        raise ValueError(
                            f"Scenario {scenario.name!r} trigger {trigger.id!r} references "
                            f"unknown device_id {trigger.device_id!r}"
                        )
                for step in scenario.steps:
                    if step.device_id is not None and step.device_id not in known_devices:
                        raise ValueError(
                            f"Scenario {scenario.name!r} step {step.action!r} references "
                            f"unknown device_id {step.device_id!r}"
                        )
                    if (
                        step.fault is not None
                        and step.fault.device_id is not None
                        and step.fault.device_id not in known_devices
                    ):
                        raise ValueError(
                            f"Scenario {scenario.name!r} fault {step.fault.id!r} references "
                            f"unknown device_id {step.fault.device_id!r}"
                        )
                for assertion in scenario.assertions:
                    if assertion.device_id is not None and assertion.device_id not in known_devices:
                        raise ValueError(
                            f"Scenario {scenario.name!r} assertion references unknown "
                            f"device_id {assertion.device_id!r}"
                        )
        return self

    @classmethod
    def from_file(cls, path: str | Path) -> EngineConfig:
        """Load and validate an EngineConfig from a YAML or JSON file."""
        file_path = Path(path)
        raw_text = file_path.read_text(encoding="utf-8")
        suffix = file_path.suffix.lower()
        try:
            data = json.loads(raw_text) if suffix == ".json" else yaml.safe_load(raw_text)
        except (json.JSONDecodeError, yaml.YAMLError) as exc:
            raise ValueError(f"Failed to parse configuration file {file_path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"Configuration file {file_path} must contain a mapping at root")
        return cls.model_validate(data)
