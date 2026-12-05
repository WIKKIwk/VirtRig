"""Public Plugin SDK surface for extending VirtRig with protocols, transports, and faults."""

from __future__ import annotations

from dataclasses import dataclass

from virtrig.config import DeviceConfig, FaultRuleConfig, FramingConfig, TransportConfig
from virtrig.faults import FaultContext, FaultModel, FaultPlan
from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse
from virtrig.state import DeviceStateStore
from virtrig.transport.base import (
    ClientConnection,
    ConnectionContext,
    Transport,
    TransportAddress,
)
from virtrig.transport.framing import FrameCodec


@dataclass(frozen=True, slots=True)
class PluginManifest:
    """Metadata describing a community-contributed VirtRig plugin."""

    name: str
    version: str
    author: str
    description: str
    protocol_spec_url: str | None = None
    supported_subset: tuple[str, ...] = ()
    unsupported_features: tuple[str, ...] = ()


__all__ = [
    "ClientConnection",
    "ConnectionContext",
    "DeviceConfig",
    "DeviceStateStore",
    "FaultContext",
    "FaultModel",
    "FaultPlan",
    "FaultRuleConfig",
    "FrameCodec",
    "FramingConfig",
    "PluginManifest",
    "ProtocolAdapter",
    "ProtocolResponse",
    "Transport",
    "TransportAddress",
    "TransportConfig",
]
