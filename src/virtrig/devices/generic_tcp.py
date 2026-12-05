"""Convenience helpers for constructing Generic TCP virtual devices programmatically."""

from __future__ import annotations

from typing import Any

from virtrig.config import DeviceConfig, FramingConfig, TransportConfig
from virtrig.protocols.generic_tcp import GenericTcpOptions, GenericTcpRule


def build_generic_tcp_device_config(
    device_id: str,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    framing: FramingConfig | None = None,
    initial_state: dict[str, Any] | None = None,
    rules: list[GenericTcpRule | dict[str, Any]] | None = None,
    default_response: str | None = None,
    default_response_hex: str | None = None,
    greeting: str | None = None,
    available: bool = True,
) -> DeviceConfig:
    """Create a validated ``DeviceConfig`` for a Generic TCP virtual device."""
    parsed_rules = [
        r if isinstance(r, GenericTcpRule) else GenericTcpRule.model_validate(r)
        for r in (rules or [])
    ]
    opts = GenericTcpOptions(
        rules=parsed_rules,
        default_response=default_response,
        default_response_hex=default_response_hex,
        greeting=greeting,
    )
    return DeviceConfig(
        id=device_id,
        protocol="generic_tcp",
        transport=TransportConfig(type="tcp", host=host, port=port),
        framing=framing or FramingConfig(),
        initial_state=dict(initial_state or {}),
        protocol_options=opts.model_dump(),
        available=available,
    )
