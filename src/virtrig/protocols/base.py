"""Protocol adapter interfaces decoupled from transport and fault injection."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from virtrig.config import FramingConfig
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext

if TYPE_CHECKING:
    from virtrig.config import FaultRuleConfig

StreamProducer = Callable[[], Awaitable[bytes | None]]


@dataclass(frozen=True, slots=True)
class ProtocolResponse:
    """Result returned by a ProtocolAdapter after handling one incoming frame.

    Supports single-frame replies (``payload``), multi-frame replies (``payloads``,
    e.g., MT-SICS ``I0``), and protocol-initiated periodic streams (``start_stream``
    with ``stream_interval_ms``, e.g., MT-SICS ``SIR``).
    """

    payload: bytes | None = None
    payloads: tuple[bytes, ...] | None = None
    close_connection: bool = False
    encode_frame: bool = True
    start_stream: StreamProducer | None = None
    stream_interval_ms: float | None = None
    stop_stream: bool = False

    def response_frames(self) -> tuple[bytes, ...]:
        """Return ordered response payloads to transmit for this request."""
        if self.payloads is not None:
            return self.payloads
        if self.payload is not None:
            return (self.payload,)
        return ()


class ProtocolAdapter(ABC):
    """Translates discrete incoming protocol frames into responses and state transitions."""

    protocol_name: str = "custom"

    def default_framing(self) -> FramingConfig:
        """Return this protocol's natural wire framing when omitted in DeviceConfig."""
        return FramingConfig(mode="delimiter", delimiter="\n")

    @abstractmethod
    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        """Process one decoded frame and return a ``ProtocolResponse``."""

    async def build_protocol_fault(
        self,
        frame: bytes,
        rule: FaultRuleConfig,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse | None:
        """Optional hook to construct an authentic protocol-layer error response.

        For example, Modbus TCP returns a standard ExceptionResponse PDU and MT-SICS
        returns ``ET``, ``EL``, or ``S I``. Returning ``None`` falls back to default handling.
        """
        return None

    async def on_start(self, state: DeviceStateStore) -> None:
        """Acquire session resources before accepting clients. Construction must be inert."""
        return None

    async def on_stop(self, state: DeviceStateStore) -> None:
        """Release session resources, including any acquired by a partial on_start."""
        return None

    async def on_connect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> bytes | None:
        """Optional hook called when a client connects (e.g., banner/greeting bytes)."""
        return None

    async def on_disconnect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> None:
        """Optional hook called when a client disconnects."""
        return None
