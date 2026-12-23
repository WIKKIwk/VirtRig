"""VirtualDevice runtime uniting transport, framing, protocol, state, and fault injection."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Iterator
from dataclasses import dataclass, field

from virtrig._cleanup import close_all, finish_cleanup, preserve_error, spawn
from virtrig.clock import Clock, SystemClock
from virtrig.config import FaultRuleConfig
from virtrig.events import EventBus
from virtrig.faults import FaultInjectionEngine
from virtrig.observability import format_wire_preview
from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse, StreamProducer
from virtrig.state import DeviceStateStore
from virtrig.transport.base import (
    ClientConnection,
    ConnectionContext,
    Transport,
    TransportAddress,
)
from virtrig.transport.framing import FrameCodec, FramingError


@dataclass
class _DeviceAccess:
    """A registry and its devices share this guard without retaining each other."""

    owner: asyncio.Task[object] | None = None
    transitions: int = 0
    callbacks: set[asyncio.Task[object]] = field(default_factory=set)

    @contextlib.contextmanager
    def transition(self) -> Iterator[None]:
        # A stop can overlap a cancelled start and other callers joining that stop.
        self.transitions += 1
        try:
            yield
        finally:
            self.transitions -= 1

    @contextlib.contextmanager
    def control(self) -> Iterator[None]:
        # The manager temporarily hands ownership to shielded cleanup tasks.
        previous, self.owner = self.owner, asyncio.current_task()
        try:
            yield
        finally:
            self.owner = previous

    @property
    def busy(self) -> bool:
        return self.transitions > 0 or self.owner is not None


class VirtualDevice:
    """Headless virtual hardware device executing over a real Transport."""

    def __init__(
        self,
        *,
        device_id: str,
        transport: Transport,
        framer: FrameCodec,
        protocol: ProtocolAdapter,
        state: DeviceStateStore,
        faults: FaultInjectionEngine,
        clock: Clock | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self.device_id = device_id
        self.transport = transport
        self.framer = framer
        self.protocol = protocol
        self.state = state
        self.faults = faults
        self._clock: Clock = clock or SystemClock()
        self._event_bus = event_bus
        self._request_counter = 0
        self._running = False
        self._access: _DeviceAccess | None = None
        self._transition = asyncio.Lock()
        self._owns_protocol = False
        self._owns_transport = False
        self._local_callbacks: set[asyncio.Task[object]] = set()
        self._stream_tasks: dict[str, asyncio.Task[None]] = {}

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def address(self) -> TransportAddress | None:
        return self.transport.address

    @property
    def available(self) -> bool:
        return self.transport.available

    @property
    def refusing_connections(self) -> bool:
        return self.transport.refusing_connections

    @property
    def request_count(self) -> int:
        return self._request_counter

    @property
    def needs_cleanup(self) -> bool:
        return self._owns_protocol or self._owns_transport

    @property
    def _callback_tasks(self) -> set[asyncio.Task[object]]:
        # A protocol hook runs in the manager's task. It must not be able to
        # use that authority to stop another device during the same startup.
        return self._access.callbacks if self._access is not None else self._local_callbacks

    @property
    def in_callback(self) -> bool:
        task = asyncio.current_task()
        return task in self._callback_tasks or task in self._stream_tasks.values()

    @contextlib.contextmanager
    def _callback(self) -> Iterator[None]:
        task = asyncio.current_task()
        assert task is not None
        tasks = self._callback_tasks
        tasks.add(task)
        try:
            yield
        finally:
            tasks.discard(task)

    def _check_control(self) -> None:
        access = self._access
        if (
            self.in_callback
            or self._transition.locked()
            or (access is not None and access.busy and access.owner is not asyncio.current_task())
        ):
            raise RuntimeError(f"Device {self.device_id!r} is in a lifecycle transition")

    async def start(self) -> TransportAddress:
        """Acquire the protocol and transport as one transaction."""
        self._check_control()
        async with self._transition:
            if self._running and self.address is not None:
                return self.address
            if self.needs_cleanup or self.transport.address is not None:
                raise RuntimeError(f"Device {self.device_id!r} still has active resources")
            try:
                self._owns_protocol = True
                with self._callback():
                    await self.protocol.on_start(self.state)
                self._owns_transport = True
                addr = await self.transport.start(self._handle_connection)
                on_bound = getattr(self.protocol, "on_bound", None)
                if callable(on_bound):
                    with self._callback():
                        on_bound(addr, self.state)
                self._running = True
                if self._event_bus is not None:
                    self._event_bus.emit(
                        "device.started",
                        device_id=self.device_id,
                        data={
                            "address": str(addr),
                            "protocol": self.protocol.protocol_name,
                            "available": self.transport.available,
                        },
                    )
                return addr
            except BaseException as exc:
                with preserve_error(exc):
                    await finish_cleanup(self._shutdown())
                raise

    async def stop(self) -> None:
        """Stop accepting work and drain the resources acquired by this device."""
        self._check_control()
        async with self._transition:
            if self.needs_cleanup:
                await finish_cleanup(self._shutdown())

    async def _shutdown(self) -> None:
        running, self._running = self._running, False
        await close_all(self._stop_transport, self._cancel_all_streams, self._stop_protocol)
        if running and self._event_bus is not None:
            self._event_bus.emit("device.stopped", device_id=self.device_id)

    async def _stop_transport(self) -> None:
        if self._owns_transport:
            await self.transport.stop()
            self._owns_transport = False

    async def _stop_protocol(self) -> None:
        if self._owns_protocol:
            with self._callback():
                await self.protocol.on_stop(self.state)
            self._owns_protocol = False

    async def set_available(self, available: bool, *, disconnect_existing: bool = True) -> None:
        self._check_control()
        if not available and disconnect_existing:
            await self._cancel_all_streams()
        await self.transport.set_available(available, disconnect_existing=disconnect_existing)

    async def set_refusing_connections(self, refusing: bool) -> None:
        self._check_control()
        if refusing:
            await self._cancel_all_streams()
        await self.transport.set_refusing_connections(refusing)

    async def disconnect_all(self, *, abrupt: bool = True) -> int:
        self._check_control()
        closed = 0

        async def disconnect() -> None:
            nonlocal closed
            closed = await self.transport.disconnect_all(abrupt=abrupt)

        await close_all(self._cancel_all_streams, disconnect)
        if self._event_bus is not None:
            self._event_bus.emit(
                "device.clients_disconnected",
                device_id=self.device_id,
                data={"closed_count": closed, "abrupt": abrupt},
            )
        return closed

    async def _cancel_stream(self, connection_id: str) -> None:
        task = self._stream_tasks.pop(connection_id, None)
        if task is not None:
            await self._drain_streams([task])

    async def _cancel_all_streams(self) -> None:
        tasks = list(self._stream_tasks.values())
        self._stream_tasks.clear()
        if tasks:
            await self._drain_streams(tasks)

    @staticmethod
    async def _drain_streams(tasks: list[asyncio.Task[None]]) -> None:
        for task in tasks:
            if not task.done():
                task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        errors = [error for error in results if isinstance(error, Exception)]
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise ExceptionGroup("Stream cleanup failed", errors)

    async def _handle_connection(self, conn: ClientConnection) -> None:
        with self._callback():
            await self._serve_connection(conn)

    async def _serve_connection(self, conn: ClientConnection) -> None:
        ctx = ConnectionContext(
            connection_id=conn.connection_id,
            device_id=self.device_id,
            peer_address=conn.peer_address,
            request_count=0,
        )
        if self._event_bus is not None:
            self._event_bus.emit(
                "connection.opened",
                device_id=self.device_id,
                connection_id=conn.connection_id,
                data={"peer": conn.peer_address},
            )

        primary: BaseException | None = None
        try:
            greeting = await self.protocol.on_connect(self.state, ctx)
            if greeting is not None:
                wire = self.framer.encode_frame(greeting)
                try:
                    await conn.send_bytes(wire)
                except OSError:
                    return
                if self._event_bus is not None:
                    self._event_bus.emit(
                        "frame.sent",
                        device_id=self.device_id,
                        connection_id=conn.connection_id,
                        data={"greeting": True, **format_wire_preview(wire)},
                    )

            conn_requests = 0
            while not conn.is_closing:
                try:
                    frame = await conn.read_frame()
                except FramingError as exc:
                    if self._event_bus is not None:
                        self._event_bus.emit(
                            "framing.error",
                            device_id=self.device_id,
                            connection_id=conn.connection_id,
                            data={"error": str(exc)},
                        )
                    break
                except (ConnectionError, OSError):
                    break

                if frame is None:
                    break

                self._request_counter += 1
                conn_requests += 1
                ctx = ConnectionContext(
                    connection_id=conn.connection_id,
                    device_id=self.device_id,
                    peer_address=conn.peer_address,
                    request_count=conn_requests,
                )

                if self._event_bus is not None:
                    include_full_hex = bool(getattr(self.protocol, "emit_raw_payload_hex", True))
                    self._event_bus.emit(
                        "frame.received",
                        device_id=self.device_id,
                        connection_id=conn.connection_id,
                        data={
                            "request_number": self._request_counter,
                            **format_wire_preview(frame, include_full_hex=include_full_hex),
                        },
                    )

                keep_open = await self._process_frame(conn, frame, ctx)
                if not keep_open:
                    break
        except Exception as exc:
            primary = exc
            raise
        finally:
            # A peer EOF can start teardown just before the transport cancels
            # its handler. Join the release even when cancellation lands here.
            with preserve_error(primary):
                await finish_cleanup(self._finish_connection(conn, ctx), prefer_failure=True)

    async def _finish_connection(self, conn: ClientConnection, ctx: ConnectionContext) -> None:
        with self._callback():
            await close_all(
                lambda: self._cancel_stream(conn.connection_id),
                lambda: self.protocol.on_disconnect(self.state, ctx),
                lambda: conn.close(abrupt=False),
            )
            if self._event_bus is not None:
                self._event_bus.emit(
                    "connection.closed",
                    device_id=self.device_id,
                    connection_id=conn.connection_id,
                    data={"peer": conn.peer_address},
                )

    async def _process_frame(
        self,
        conn: ClientConnection,
        frame: bytes,
        ctx: ConnectionContext,
    ) -> bool:
        plan = self.faults.evaluate(
            device_id=self.device_id,
            connection_id=conn.connection_id,
            request_number=self._request_counter,
            request_frame=frame,
            state=self.state,
        )

        # Apply state-change faults prior to protocol evaluation so responses reflect them.
        if plan.state_updates:
            self.state.update(plan.state_updates, source="fault")

        if plan.disconnect_before_response:
            await self._cancel_stream(conn.connection_id)
            if plan.delay_seconds > 0:
                await self._clock.sleep(plan.delay_seconds)
            await conn.close(abrupt=True)
            return False

        response: ProtocolResponse | None = None
        if plan.protocol_error_rule is not None:
            response = await self.protocol.build_protocol_fault(
                frame, plan.protocol_error_rule, self.state, ctx
            )
        if response is None:
            response = await self.protocol.handle_frame(frame, self.state, ctx)

        if response.stop_stream or response.start_stream is not None:
            await self._cancel_stream(conn.connection_id)

        if plan.delay_seconds > 0:
            await self._clock.sleep(plan.delay_seconds)

        if plan.drop_response:
            if self._event_bus is not None:
                self._event_bus.emit(
                    "frame.dropped",
                    device_id=self.device_id,
                    connection_id=conn.connection_id,
                    data={
                        "request_number": self._request_counter,
                        "fault_ids": plan.triggered_rule_ids,
                    },
                )
            return not (response.close_connection or plan.disconnect_after_response)

        response_frames = response.response_frames()
        if response_frames and not conn.is_closing:
            encoded_parts = [
                self.framer.encode_frame(part) if response.encode_frame else part
                for part in response_frames
            ]
            wire_bytes = b"".join(encoded_parts)

            if plan.malformed_rule is not None:
                wire_bytes = self.faults.corrupt_response(wire_bytes, plan.malformed_rule)

            try:
                if plan.partial_rule is not None:
                    await self._send_partial(conn, wire_bytes, plan.partial_rule)
                else:
                    await conn.send_bytes(wire_bytes)
            except (ConnectionError, OSError):
                return False

            if self._event_bus is not None:
                include_full_hex = bool(getattr(self.protocol, "emit_raw_payload_hex", True))
                self._event_bus.emit(
                    "frame.sent",
                    device_id=self.device_id,
                    connection_id=conn.connection_id,
                    data={
                        "request_number": self._request_counter,
                        "malformed": plan.malformed_rule is not None,
                        "partial": plan.partial_rule is not None,
                        "protocol_error": plan.protocol_error_rule is not None,
                        **format_wire_preview(wire_bytes, include_full_hex=include_full_hex),
                    },
                )

        if (
            response.start_stream is not None
            and not conn.is_closing
            and not plan.disconnect_after_response
            and not response.close_connection
        ):
            interval_ms = response.stream_interval_ms or 100.0
            stream_task = spawn(
                self._run_stream(
                    conn,
                    response.start_stream,
                    interval_ms=interval_ms,
                    encode_frame=response.encode_frame,
                )
            )
            self._stream_tasks[conn.connection_id] = stream_task

        if plan.disconnect_after_response:
            await self._cancel_stream(conn.connection_id)
            await conn.close(abrupt=True)
            return False

        if response.close_connection:
            await self._cancel_stream(conn.connection_id)
            await conn.close(abrupt=False)
            return False

        return True

    async def _run_stream(
        self,
        conn: ClientConnection,
        producer: StreamProducer,
        *,
        interval_ms: float,
        encode_frame: bool,
    ) -> None:
        interval_sec = max(0.005, interval_ms / 1000.0)
        while not conn.is_closing and self._running:
            await self._clock.sleep(interval_sec)
            if conn.is_closing or not self._running:
                break
            with self._callback():
                payload = await producer()
            if payload is None:
                break
            wire = self.framer.encode_frame(payload) if encode_frame else payload
            try:
                await conn.send_bytes(wire)
            except OSError:
                return
            if self._event_bus is not None:
                self._event_bus.emit(
                    "frame.sent",
                    device_id=self.device_id,
                    connection_id=conn.connection_id,
                    data={"stream": True, **format_wire_preview(wire)},
                )

    async def _send_partial(
        self,
        conn: ClientConnection,
        wire_bytes: bytes,
        rule: FaultRuleConfig,
    ) -> None:
        payload = wire_bytes
        if rule.partial_truncate_to is not None:
            payload = payload[: rule.partial_truncate_to]

        chunk_size = rule.partial_chunk_size
        delay_sec = rule.partial_delay_ms / 1000.0
        for offset in range(0, len(payload), chunk_size):
            if conn.is_closing:
                break
            chunk = payload[offset : offset + chunk_size]
            await conn.send_bytes(chunk)
            if offset + chunk_size < len(payload) and delay_sec > 0:
                await self._clock.sleep(delay_sec)
