"""Starter template for contributing a new VirtRig protocol adapter.

Copy this file into your plugin package (or ``src/virtrig/protocols/``), implement
``handle_frame``, and register the factory via ``ComponentRegistry.register_protocol``
or a ``virtrig.protocols`` entry point in ``pyproject.toml``.
"""

from __future__ import annotations

from typing import Any

from virtrig.plugins.sdk import (
    ConnectionContext,
    DeviceStateStore,
    FaultRuleConfig,
    FramingConfig,
    PluginManifest,
    ProtocolAdapter,
    ProtocolResponse,
)

MANIFEST = PluginManifest(
    name="template-protocol",
    version="0.1.0",
    author="Your Name",
    description="Starter template for a VirtRig protocol adapter.",
    protocol_spec_url="https://example.org/protocol-spec",
    supported_subset=("STATUS?", "RESET"),
    unsupported_features=("Firmware update commands",),
)


class TemplateProtocolAdapter(ProtocolAdapter):
    """Minimal, fully typed ProtocolAdapter template."""

    protocol_name = "template_protocol"

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        self._options = dict(options or {})
        self._prefix = str(self._options.get("prefix", "DEV"))

    def default_framing(self) -> FramingConfig:
        return FramingConfig(mode="delimiter", delimiter="\n")

    async def build_protocol_fault(
        self,
        frame: bytes,
        rule: FaultRuleConfig,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse | None:
        msg = rule.protocol_error_message or "ERR FAULT"
        return ProtocolResponse(payload=msg.encode("utf-8"))

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        command = frame.decode("utf-8", errors="replace").strip()

        if command == "STATUS?":
            status = state.get("status", "READY")
            return ProtocolResponse(payload=f"{self._prefix} {status}".encode())

        if command == "RESET":
            state.reset(source="protocol")
            return ProtocolResponse(payload=b"OK RESET")

        return ProtocolResponse(payload=b"ERR UNSUPPORTED")


def create_template_adapter(options: dict[str, Any]) -> ProtocolAdapter:
    """Entry-point factory callable for ``[project.entry-points."virtrig.protocols"]``."""
    return TemplateProtocolAdapter(options)
