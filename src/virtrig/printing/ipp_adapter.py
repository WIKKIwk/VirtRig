"""Declarative VirtRig protocol adapter integrating VirtualIppServer into SimulationEngine."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from virtrig.config import FramingConfig
from virtrig.events import Event
from virtrig.printing.adapters import _register_printer_store, _unregister_printer_store
from virtrig.printing.document_renderer import require_ipp_render_extras
from virtrig.printing.ipp_server import (
    _LOOPBACK_HOSTS,
    _MAX_HTTP_HEADER_BYTES,
    _MAX_HTTP_HEADER_LINES,
    IppServerConfig,
    VirtualIppServer,
    _HttpRequestError,
)
from virtrig.printing.media import MediaConfig, MediaType
from virtrig.printing.models import PrinterStatus, PrintJob, SecurityLimits
from virtrig.printing.store import PrintJobStore
from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext, TransportAddress

_ALLOWED_IPP_SERVER_OPTIONS: frozenset[str] = frozenset(
    {
        "printer_name",
        "device_id",
        "default_media",
        "supported_media",
        "custom_media",
        "width_mm",
        "height_mm",
        "custom_media_name",
        "render_dpi",
        "dpi",
        "color_supported",
        "duplex_supported",
        "max_queued_jobs",
        "max_documents_per_job",
        "max_retained_job_records",
        "max_concurrent_connections",
        "request_timeout_seconds",
        "processing_delay_seconds",
        "abort_jobs_on_fault",
        "isolate_render_process",
        "limits",
        "output_dir",
        "initial_status",
        "store",
    }
)


def validate_ipp_server_transport(
    device_id: str, transport_type: str, host: str, port: int
) -> None:
    """Enforce TCP loopback-only, unprivileged-port networking for declarative ``ipp_server``."""
    if transport_type != "tcp":
        raise ValueError(
            f"{device_id}: ipp_server requires transport.type='tcp', got {transport_type!r}"
        )
    if host not in _LOOPBACK_HOSTS:
        raise ValueError(
            f"{device_id}: ipp_server only allows loopback hosts ({sorted(_LOOPBACK_HOSTS)}), "
            f"got {host!r}"
        )
    if port != 0 and port < 1024:
        raise ValueError(
            f"{device_id}: ipp_server disallows privileged ports (< 1024); use 0 or >= 1024."
        )


def _http_error_bytes(status_code: int, reason: str) -> bytes:
    return (
        f"HTTP/1.1 {status_code} {reason}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    ).encode("ascii")


class _IncrementalHttpParser:
    """Bounded incremental HTTP/1.1 parser for raw TCP chunks carrying IPP requests."""

    def __init__(self, *, max_body_bytes: int) -> None:
        self._max_body_bytes = max_body_bytes
        self._buf = bytearray()
        self._headers_parsed = False
        self._method = ""
        self._path = ""
        self._headers: dict[str, str] = {}
        self._has_chunked = False
        self._content_length = 0
        self._expect_continue_sent = False
        self._chunked_out = bytearray()

    def feed(
        self, chunk: bytes
    ) -> tuple[bool, tuple[str, str, dict[str, str], bytes] | None, bytes | None]:
        """Feed raw TCP bytes.

        Returns ``(done, parsed_request_tuple, interim_response_bytes)``.
        Raises ``_HttpRequestError`` or ``OverflowError`` on malformed/oversized HTTP.
        """
        self._buf.extend(chunk)
        interim: bytes | None = None

        if not self._headers_parsed:
            sep_idx = self._buf.find(b"\r\n\r\n")
            if sep_idx == -1:
                if len(self._buf) > _MAX_HTTP_HEADER_BYTES:
                    raise _HttpRequestError(431, "Request Header Fields Too Large")
                return False, None, None
            if sep_idx > _MAX_HTTP_HEADER_BYTES:
                raise _HttpRequestError(431, "Request Header Fields Too Large")

            raw_head = bytes(self._buf[:sep_idx])
            del self._buf[: sep_idx + 4]
            head_lines = raw_head.decode("iso-8859-1").split("\r\n")
            if not head_lines or len(head_lines[0].split(" ")) != 3:
                raise _HttpRequestError(400, "Bad Request")
            if len(head_lines) > _MAX_HTTP_HEADER_LINES:
                raise _HttpRequestError(431, "Request Header Fields Too Large")
            method, path, proto = head_lines[0].split(" ", 2)
            if not proto.startswith("HTTP/1."):
                raise _HttpRequestError(400, "Bad Request")

            headers: dict[str, str] = {}
            content_lengths: list[str] = []
            for line in head_lines[1:]:
                if not line:
                    continue
                if ":" not in line:
                    raise _HttpRequestError(400, "Bad Request")
                k, v = line.split(":", 1)
                key = k.strip().lower()
                val = v.strip()
                if key == "content-length":
                    content_lengths.append(val)
                headers[key] = val

            has_chunked = "chunked" in headers.get("transfer-encoding", "").lower()
            if has_chunked and content_lengths:
                raise _HttpRequestError(400, "Conflicting Content-Length and Transfer-Encoding")
            if len(set(content_lengths)) > 1:
                raise _HttpRequestError(400, "Conflicting duplicate Content-Length headers")

            if not has_chunked:
                cl_raw = content_lengths[0] if content_lengths else "0"
                if not cl_raw.isdigit():
                    raise _HttpRequestError(400, "Invalid Content-Length")
                content_length = int(cl_raw)
                if content_length > self._max_body_bytes:
                    raise OverflowError("PAYLOAD_TOO_LARGE")
                self._content_length = content_length

            self._method = method
            self._path = path
            self._headers = headers
            self._has_chunked = has_chunked
            self._headers_parsed = True

            if (
                headers.get("expect", "").lower() == "100-continue"
                and not self._expect_continue_sent
            ):
                self._expect_continue_sent = True
                interim = b"HTTP/1.1 100 Continue\r\n\r\n"

        if self._has_chunked:
            while True:
                nl = self._buf.find(b"\r\n")
                if nl == -1:
                    if len(self._buf) > 4096:
                        raise _HttpRequestError(400, "Oversized chunk size line")
                    return False, None, interim
                size_line = bytes(self._buf[:nl]).split(b";", 1)[0].strip()
                if not size_line or not all(c in b"0123456789abcdefABCDEF" for c in size_line):
                    raise _HttpRequestError(400, "Invalid chunk size")
                chunk_size = int(size_line, 16)
                if chunk_size == 0:
                    # Wait for trailing CRLF after 0-chunk (or trailers ending in CRLF)
                    if len(self._buf) < nl + 4:
                        return False, None, interim
                    body = bytes(self._chunked_out)
                    self._chunked_out.clear()
                    self._buf.clear()
                    return True, (self._method, self._path, self._headers, body), None
                if len(self._chunked_out) + chunk_size > self._max_body_bytes:
                    raise OverflowError("PAYLOAD_TOO_LARGE")
                needed = nl + 2 + chunk_size + 2
                if len(self._buf) < needed:
                    return False, None, interim
                if self._buf[nl + 2 + chunk_size : needed] != b"\r\n":
                    raise _HttpRequestError(400, "Missing CRLF chunk terminator")
                self._chunked_out.extend(self._buf[nl + 2 : nl + 2 + chunk_size])
                del self._buf[:needed]
        else:
            if len(self._buf) < self._content_length:
                return False, None, interim
            body = bytes(self._buf[: self._content_length])
            self._buf.clear()
            return True, (self._method, self._path, self._headers, body), None


def _build_ipp_server_config(
    options: dict[str, Any],
) -> tuple[IppServerConfig, Path | None, PrinterStatus, PrintJobStore | None]:
    unknown = sorted(set(options) - _ALLOWED_IPP_SERVER_OPTIONS)
    if unknown:
        raise ValueError(
            f"Unsupported ipp_server protocol_options: {', '.join(unknown)}. "
            f"Allowed keys: {', '.join(sorted(_ALLOWED_IPP_SERVER_OPTIONS))}"
        )

    raw_limits = options.get("limits")
    if isinstance(raw_limits, SecurityLimits):
        limits = raw_limits
    elif isinstance(raw_limits, dict):
        limits = SecurityLimits.model_validate(raw_limits)
    elif raw_limits is None:
        limits = SecurityLimits()
    else:
        raise ValueError("limits must be a dict or SecurityLimits instance")

    dpi_val = options.get("render_dpi", options.get("dpi", 150))
    if isinstance(dpi_val, bool) or not isinstance(dpi_val, int):
        raise ValueError("render_dpi / dpi must be an integer")

    custom_media_list: list[MediaConfig] = []
    raw_custom = options.get("custom_media")
    if raw_custom is not None:
        if not isinstance(raw_custom, (list, tuple)):
            raise ValueError("custom_media must be a list of MediaConfig definitions")
        for item in raw_custom:
            if isinstance(item, MediaConfig):
                custom_media_list.append(item)
            elif isinstance(item, dict):
                merged = {"media_type": MediaType.SHEET, "dpi": dpi_val, **item}
                custom_media_list.append(MediaConfig.model_validate(merged))
            else:
                raise ValueError("custom_media entries must be MediaConfig objects or dicts")

    width_mm = options.get("width_mm")
    height_mm = options.get("height_mm")
    if (width_mm is None) != (height_mm is None):
        raise ValueError("width_mm and height_mm must be specified together")
    if width_mm is not None and height_mm is not None:
        custom_name = str(options.get("custom_media_name", f"custom_{width_mm:g}x{height_mm:g}mm"))
        custom_media_list.insert(
            0,
            MediaConfig(
                name=custom_name,
                width_mm=float(width_mm),
                height_mm=float(height_mm),
                dpi=dpi_val,
                media_type=MediaType.SHEET,
            ),
        )

    default_media = str(
        options.get(
            "default_media",
            "custom" if (width_mm is not None and height_mm is not None) else "a4",
        )
    )
    supported_raw = options.get("supported_media", ("a4", "a5", "letter", "legal"))
    if isinstance(supported_raw, (str, bytes)) or not isinstance(supported_raw, (list, tuple)):
        raise ValueError("supported_media must be a list of media preset names")

    cfg_kwargs: dict[str, Any] = {
        "printer_name": options.get("printer_name", "VirtRig-IPP-Server"),
        "device_id": options.get("device_id", "ipp-server-1"),
        "default_media": default_media,
        "supported_media": tuple(str(x) for x in supported_raw),
        "custom_media": tuple(custom_media_list),
        "render_dpi": dpi_val,
        "color_supported": options.get("color_supported", True),
        "duplex_supported": options.get("duplex_supported", True),
        "max_queued_jobs": options.get("max_queued_jobs", 16),
        "max_documents_per_job": options.get("max_documents_per_job", 16),
        "max_retained_job_records": options.get("max_retained_job_records", 200),
        "max_concurrent_connections": options.get("max_concurrent_connections", 64),
        "request_timeout_seconds": options.get("request_timeout_seconds", 15.0),
        "processing_delay_seconds": options.get("processing_delay_seconds", 0.0),
        "abort_jobs_on_fault": options.get("abort_jobs_on_fault", False),
        "isolate_render_process": options.get("isolate_render_process", True),
        "limits": limits,
    }
    config = IppServerConfig.model_validate(cfg_kwargs)
    output_dir = Path(options["output_dir"]) if options.get("output_dir") else None
    init_status = PrinterStatus(str(options.get("initial_status", PrinterStatus.READY.value)))
    raw_store = options.get("store")
    existing_store = raw_store if isinstance(raw_store, PrintJobStore) else None
    return config, output_dir, init_status, existing_store


class IppServerAdapter(ProtocolAdapter):
    """Declarative VirtRig protocol adapter for cross-platform RFC 8010/8011 IPP/2.0 printing.

    Integrates ``VirtualIppServer`` cleanly into ``SimulationEngine``, ``EngineConfig``,
    ``virtrig run``, ``virtrig validate``, ``FaultInjectionEngine``, and ``ScenarioEngine``
    while keeping construction completely inert and preserving independent per-device
    ``PrintJobStore`` and lifecycle rollback semantics.
    """

    protocol_name = "ipp_server"
    emit_raw_payload_hex = False

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        # Fail fast if optional [printing-ipp] extras are missing (zero core dep bloat)
        require_ipp_render_extras()
        opts = dict(options or {})
        self._ipp_config, self.output_dir, self._initial_status, existing_store = (
            _build_ipp_server_config(opts)
        )
        self.device_label = self._ipp_config.device_id
        self.store: PrintJobStore = (
            existing_store
            if existing_store is not None
            else PrintJobStore(limits=self._ipp_config.limits)
        )
        self._server = VirtualIppServer(
            self._ipp_config,
            store=self.store,
            on_job_rendered=self._on_job_rendered_bg,
            on_job_finished=self._on_job_finished_bg,
        )
        self._registered_id: str | None = None
        self._conn_parsers: dict[str, _IncrementalHttpParser] = {}
        self._state_unsubscribe: Callable[[], None] | None = None
        self._owner_loop: asyncio.AbstractEventLoop | None = None
        self._state_store: DeviceStateStore | None = None

    @property
    def server(self) -> VirtualIppServer:
        """Underlying ``VirtualIppServer`` instance (read/inspect job records, queues, config)."""
        return self._server

    def bind_device_id(self, device_id: str) -> None:
        if device_id and device_id != self.device_label:
            self.device_label = device_id
            self._ipp_config = self._ipp_config.model_copy(update={"device_id": device_id})
            self._server.config = self._ipp_config

    def default_framing(self) -> FramingConfig:
        return FramingConfig(mode="raw", max_frame_bytes=65536)

    def _on_job_rendered_bg(self, job: PrintJob) -> None:
        if self.output_dir is not None and job.pages:
            with contextlib.suppress(Exception):
                PrintJobStore.export_job_object(
                    job, self.output_dir, formats=("png",), include_raw=True
                )

    def _on_job_finished_bg(self, job: PrintJob) -> None:
        loop = self._owner_loop
        state = self._state_store
        if loop is not None and not loop.is_closed() and state is not None:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._publish_state, state, job.job_id)

    def _sync_state_from_store(self, state: DeviceStateStore) -> None:
        raw_status = state.get("printer_status")
        if isinstance(raw_status, str):
            with contextlib.suppress(ValueError):
                desired = PrinterStatus(raw_status)
                if self._server.state.status != desired:
                    self._server.set_status(desired)
        raw_delay = state.get("processing_delay_seconds")
        if isinstance(raw_delay, (int, float)) and not isinstance(raw_delay, bool):
            with contextlib.suppress(ValueError):
                self._server.set_processing_delay(float(raw_delay))

    def _publish_state(self, state: DeviceStateStore, last_job_id: str | None = None) -> None:
        snapshot = self._server.state.to_dict()
        for k, v in snapshot.items():
            key = f"printer_{k}" if k == "status" else k
            if state.get(key) != v:
                state.set(key, v, source=self.protocol_name)
        if last_job_id is not None and state.get("last_job_id") != last_job_id:
            state.set("last_job_id", last_job_id, source=self.protocol_name)

    def _on_state_event(self, event: Event) -> None:
        if event.kind != "state.changed" or event.device_id != self.device_label:
            return
        if event.data.get("source") == self.protocol_name:
            return
        key = event.data.get("key")
        val = event.data.get("new")
        if key == "printer_status" and isinstance(val, str):
            with contextlib.suppress(ValueError):
                self._server.set_status(PrinterStatus(val))
        elif (
            key == "processing_delay_seconds"
            and isinstance(val, (int, float))
            and not isinstance(val, bool)
        ):
            with contextlib.suppress(ValueError):
                self._server.set_processing_delay(float(val))

    def on_bound(self, address: TransportAddress, state: DeviceStateStore) -> None:
        """Record the bound TCP endpoint so RFC 8011 printer-uri-supported matches port 0."""
        self._server.bind_endpoint(address.host, address.port)
        state.set("ipp_uri", self._server.uri, source=self.protocol_name)

    async def on_start(self, state: DeviceStateStore) -> None:
        self.bind_device_id(state.device_id)
        if self.output_dir is not None:
            self.output_dir.mkdir(parents=True, exist_ok=True)
        self._owner_loop = asyncio.get_running_loop()
        self._state_store = state
        _register_printer_store(self.device_label, self, self.store)
        self._registered_id = self.device_label
        self._server.set_status(self._initial_status)
        self._sync_state_from_store(state)
        bus = getattr(state, "_event_bus", None)
        if bus is not None:
            self._state_unsubscribe = bus.subscribe(self._on_state_event)
        self._server.start_worker()
        self._publish_state(state)

    async def on_stop(self, state: DeviceStateStore) -> None:
        if self._state_unsubscribe is not None:
            self._state_unsubscribe()
            self._state_unsubscribe = None
        self._conn_parsers.clear()
        await asyncio.to_thread(self._server.stop_worker)
        if self._registered_id is not None:
            _unregister_printer_store(self._registered_id, self)
            self._registered_id = None
        self._owner_loop = None
        self._state_store = None

    async def on_connect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> bytes | None:
        if len(self._conn_parsers) >= self._ipp_config.max_concurrent_connections:
            return None
        self._conn_parsers[context.connection_id] = _IncrementalHttpParser(
            max_body_bytes=self._ipp_config.limits.max_job_bytes + 65536
        )
        return None

    async def on_disconnect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> None:
        self._conn_parsers.pop(context.connection_id, None)

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        parser = self._conn_parsers.get(context.connection_id)
        if parser is None:
            if len(self._conn_parsers) >= self._ipp_config.max_concurrent_connections:
                return ProtocolResponse(
                    payload=_http_error_bytes(503, "Service Unavailable"),
                    encode_frame=False,
                    close_connection=True,
                )
            parser = _IncrementalHttpParser(
                max_body_bytes=self._ipp_config.limits.max_job_bytes + 65536
            )
            self._conn_parsers[context.connection_id] = parser

        try:
            done, req_tuple, interim = parser.feed(frame)
        except _HttpRequestError as exc:
            self._conn_parsers.pop(context.connection_id, None)
            return ProtocolResponse(
                payload=_http_error_bytes(exc.status_code, exc.reason),
                encode_frame=False,
                close_connection=True,
            )
        except OverflowError:
            self._conn_parsers.pop(context.connection_id, None)
            return ProtocolResponse(
                payload=_http_error_bytes(413, "Payload Too Large"),
                encode_frame=False,
                close_connection=True,
            )

        if not done or req_tuple is None:
            if interim is not None:
                return ProtocolResponse(payload=interim, encode_frame=False, close_connection=False)
            return ProtocolResponse()

        self._conn_parsers.pop(context.connection_id, None)
        self._sync_state_from_store(state)
        method, path, headers, body = req_tuple
        http_resp = await asyncio.to_thread(
            self._server.handle_http_request,
            method,
            path,
            headers,
            body,
        )
        self._publish_state(state)
        return ProtocolResponse(payload=http_resp, encode_frame=False, close_connection=True)
