"""Generic TCP protocol adapter supporting declarative text & binary stateful rules."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext


class _SafeFormatDict(dict[str, Any]):
    """Leaves unknown placeholders untouched instead of raising KeyError."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class GenericTcpRule(BaseModel):
    """Declarative request-response rule for ``GenericTcpAdapter``."""

    model_config = ConfigDict(extra="forbid")

    match: str | None = None
    match_hex: str | None = None
    match_type: Literal["exact", "prefix", "contains", "regex"] = "exact"
    response: str | None = None
    response_hex: str | None = None
    set_state: dict[str, Any] = Field(default_factory=dict)
    increment_state: dict[str, int | float] = Field(default_factory=dict)
    capture_groups_to_state: bool = True
    send_response: bool = True
    close_connection: bool = False

    @model_validator(mode="after")
    def _validate_rule(self) -> GenericTcpRule:
        if self.match is None and self.match_hex is None:
            raise ValueError("Rule must specify either 'match' or 'match_hex'")
        if self.match_hex is not None:
            bytes.fromhex(self.match_hex)
            if self.match_type == "regex":
                raise ValueError("match_type='regex' is not supported with 'match_hex'")
        if self.match is not None and self.match_type == "regex":
            try:
                re.compile(self.match)
            except re.error as exc:
                raise ValueError(f"Invalid rule regex {self.match!r}: {exc}") from exc
        if self.response_hex is not None:
            bytes.fromhex(self.response_hex)
        return self


class GenericTcpOptions(BaseModel):
    """Validated options for ``GenericTcpAdapter``."""

    model_config = ConfigDict(extra="forbid")

    encoding: str = "utf-8"
    strip_whitespace: bool = False
    greeting: str | None = None
    greeting_hex: str | None = None
    default_response: str | None = None
    default_response_hex: str | None = None
    rules: list[GenericTcpRule] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_hex_fields(self) -> GenericTcpOptions:
        if self.greeting_hex is not None:
            try:
                bytes.fromhex(self.greeting_hex)
            except ValueError as exc:
                raise ValueError(f"Invalid greeting_hex: {exc}") from exc
        if self.default_response_hex is not None:
            try:
                bytes.fromhex(self.default_response_hex)
            except ValueError as exc:
                raise ValueError(f"Invalid default_response_hex: {exc}") from exc
        return self


def _coerce_captured_value(raw: str) -> Any:
    """Convert numeric regex capture strings into int/float when unambiguous."""
    if re.fullmatch(r"-?\d+", raw):
        return int(raw)
    if re.fullmatch(r"-?\d+\.\d+", raw):
        return float(raw)
    return raw


class GenericTcpAdapter(ProtocolAdapter):
    """Configurable request-response TCP adapter for text and binary protocols."""

    protocol_name = "generic_tcp"

    def __init__(self, options: GenericTcpOptions | dict[str, Any] | None = None) -> None:
        if isinstance(options, GenericTcpOptions):
            self._options = options
        else:
            self._options = GenericTcpOptions.model_validate(options or {})

        self._compiled_regex: dict[int, re.Pattern[str]] = {}
        for idx, rule in enumerate(self._options.rules):
            if rule.match is not None and rule.match_type == "regex":
                self._compiled_regex[idx] = re.compile(rule.match)

    async def on_connect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> bytes | None:
        if self._options.greeting_hex is not None:
            return bytes.fromhex(self._options.greeting_hex)
        if self._options.greeting is not None:
            rendered = self._render_template(self._options.greeting, state.snapshot(), {})
            return rendered.encode(self._options.encoding)
        return None

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        text_frame = frame.decode(self._options.encoding, errors="replace")
        if self._options.strip_whitespace:
            text_frame = text_frame.strip()

        for idx, rule in enumerate(self._options.rules):
            matched, captures = self._match_rule(idx, rule, frame, text_frame)
            if not matched:
                continue

            # Apply captured regex groups to state if configured.
            if captures and rule.capture_groups_to_state:
                coerced = {k: _coerce_captured_value(v) for k, v in captures.items()}
                state.update(coerced, source="protocol")

            # Apply declarative state mutations.
            if rule.set_state:
                state.update(rule.set_state, source="protocol")
            for key, delta in rule.increment_state.items():
                state.increment(key, delta, source="protocol")

            if not rule.send_response:
                return ProtocolResponse(payload=None, close_connection=rule.close_connection)

            payload = self._build_response_bytes(rule, state, captures)
            return ProtocolResponse(payload=payload, close_connection=rule.close_connection)

        # Fallback to default response when no rule matched.
        if self._options.default_response_hex is not None:
            return ProtocolResponse(payload=bytes.fromhex(self._options.default_response_hex))
        if self._options.default_response is not None:
            rendered = self._render_template(
                self._options.default_response,
                state.snapshot(),
                {"request": text_frame},
            )
            return ProtocolResponse(payload=rendered.encode(self._options.encoding))
        return ProtocolResponse(payload=None)

    def _match_rule(
        self,
        idx: int,
        rule: GenericTcpRule,
        raw_frame: bytes,
        text_frame: str,
    ) -> tuple[bool, dict[str, str]]:
        if rule.match_hex is not None:
            target = bytes.fromhex(rule.match_hex)
            if rule.match_type == "exact":
                return (raw_frame == target, {})
            if rule.match_type == "prefix":
                return (raw_frame.startswith(target), {})
            if rule.match_type == "contains":
                return (target in raw_frame, {})
            return (False, {})

        assert rule.match is not None
        if rule.match_type == "exact":
            return (text_frame == rule.match, {})
        if rule.match_type == "prefix":
            return (text_frame.startswith(rule.match), {})
        if rule.match_type == "contains":
            return (rule.match in text_frame, {})
        if rule.match_type == "regex":
            pattern = self._compiled_regex[idx]
            m = pattern.search(text_frame)
            if m is None:
                return (False, {})
            return (True, {k: v for k, v in m.groupdict().items() if v is not None})
        return (False, {})

    def _build_response_bytes(
        self,
        rule: GenericTcpRule,
        state: DeviceStateStore,
        captures: dict[str, str],
    ) -> bytes | None:
        if rule.response_hex is not None:
            return bytes.fromhex(rule.response_hex)
        if rule.response is not None:
            rendered = self._render_template(rule.response, state.snapshot(), captures)
            return rendered.encode(self._options.encoding)
        return None

    @staticmethod
    def _render_template(
        template: str,
        state_snapshot: dict[str, Any],
        extra: dict[str, Any],
    ) -> str:
        context = _SafeFormatDict(**state_snapshot)
        context.update(extra)
        return template.format_map(context)
