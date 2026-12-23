"""Cross-platform RFC 8010/8011 loopback virtual IPP/2.0 server for Virtual Printing Lab.

Complements ``VirtualIppPrinter`` (upstream CUPS ``ippeveprinter``) by providing
deterministic, cross-platform (Linux, macOS, and Windows) simulation of IPP
capabilities that upstream CUPS ``ippeveprinter`` 2.3.4 does not support:

- Multi-document jobs (``Create-Job`` + multiple ``Send-Document`` calls with
  ``last-document=false``/``true`` + ``Close-Job``).
- Concurrent print jobs with a configurable bounded queue (returning RFC 8011
  ``server-error-busy`` when capacity is reached).
- Immediate ``Get-Printer-Attributes`` reflection of ``idle`` / ``processing`` /
  ``stopped`` printer states and fault reasons (``media-empty-error``,
  ``cover-open-error``, ``paused``, ``media-jam-error``, ``spool-area-full-warning``).
- ``Cancel-Job`` during document submission (``pending-held``), while queued
  (``pending`` / ``processing-stopped``), and mid-rendering (``processing``).
- Graceful recovery after abrupt client TCP disconnects.

Security & scope boundaries:
    - Binds strictly to loopback (``127.0.0.1``, ``localhost``, ``::1``) by default.
    - Enforces bounded HTTP headers, request body size, document count, queue depth,
      page count, cumulative pixel count, and rendering timeout.
    - Delegates untrusted PDF/PWG-Raster/image rendering to process-isolated
      ``render_document_bytes`` and stores outputs in ``PrintJobStore``.
    - Does not claim official PWG IPP Everywhere certification or install OS drivers.
"""

from __future__ import annotations

import asyncio
import contextlib
import struct
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from virtrig.printing.document_renderer import (
    ColorMode,
    DocumentRenderOptions,
    render_document_bytes,
)
from virtrig.printing.media import MediaConfig, Orientation
from virtrig.printing.models import (
    BLOCKING_PRINTER_STATUSES,
    DiagnosticSeverity,
    PrinterState,
    PrinterStatus,
    PrintJob,
    RenderCompleteness,
    RenderDiagnostic,
    RenderedPage,
    SecurityLimits,
)
from virtrig.printing.store import PrintJobStore

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})

_SUPPORTED_DOC_FORMATS: tuple[str, ...] = (
    "application/pdf",
    "image/pwg-raster",
    "image/png",
    "image/jpeg",
    "application/octet-stream",
)

_PRESET_PWG_KEYWORDS: dict[str, str] = {
    "a4": "iso_a4_210x297mm",
    "a5": "iso_a5_148x210mm",
    "letter": "na_letter_8.5x11in",
    "legal": "na_legal_8.5x14in",
}

_MAX_HTTP_HEADER_BYTES = 16 * 1024
_MAX_HTTP_HEADER_LINES = 64
_MAX_IPP_ATTRS = 256
_MAX_IPP_COLLECTION_DEPTH = 8
_VALID_WHICH_JOBS: frozenset[str] = frozenset(
    {
        "not-completed",
        "completed",
        "all",
        "canceled",
        "aborted",
        "pending",
        "pending-held",
        "processing",
        "processing-stopped",
    }
)
_SUPPORTED_CHARSETS: frozenset[str] = frozenset({"utf-8", "us-ascii"})


class IppOperation(IntEnum):
    """Standard RFC 8011 / PWG 5100.11 IPP operation IDs."""

    PRINT_JOB = 0x0002
    VALIDATE_JOB = 0x0004
    CREATE_JOB = 0x0005
    SEND_DOCUMENT = 0x0006
    CANCEL_JOB = 0x0008
    GET_JOB_ATTRIBUTES = 0x0009
    GET_JOBS = 0x000A
    GET_PRINTER_ATTRIBUTES = 0x000B
    CLOSE_JOB = 0x003B


class IppStatus(IntEnum):
    """Standard RFC 8011 IPP status codes."""

    SUCCESSFUL_OK = 0x0000
    SUCCESSFUL_OK_IGNORED_OR_SUBSTITUTED = 0x0001
    CLIENT_ERROR_BAD_REQUEST = 0x0400
    CLIENT_ERROR_NOT_POSSIBLE = 0x0404
    CLIENT_ERROR_NOT_FOUND = 0x0406
    CLIENT_ERROR_DOCUMENT_FORMAT_NOT_SUPPORTED = 0x040A
    CLIENT_ERROR_ATTRIBUTES_OR_VALUES_NOT_SUPPORTED = 0x040B
    CLIENT_ERROR_CHARSET_NOT_SUPPORTED = 0x040D
    CLIENT_ERROR_REQUEST_ENTITY_TOO_LARGE = 0x0408
    SERVER_ERROR_INTERNAL_ERROR = 0x0500
    SERVER_ERROR_OPERATION_NOT_SUPPORTED = 0x0501
    SERVER_ERROR_VERSION_NOT_SUPPORTED = 0x0503
    SERVER_ERROR_NOT_ACCEPTING_JOBS = 0x0506
    SERVER_ERROR_BUSY = 0x0507
    SERVER_ERROR_JOB_CANCELED = 0x0508


class IppPrinterState(IntEnum):
    """RFC 8011 §5.4.11 ``printer-state`` enum values."""

    IDLE = 3
    PROCESSING = 4
    STOPPED = 5


class IppJobState(IntEnum):
    """RFC 8011 §5.3.7 ``job-state`` enum values."""

    PENDING = 3
    PENDING_HELD = 4
    PROCESSING = 5
    PROCESSING_STOPPED = 6
    CANCELED = 7
    ABORTED = 8
    COMPLETED = 9


_TERMINAL_JOB_STATES: frozenset[IppJobState] = frozenset(
    {IppJobState.CANCELED, IppJobState.ABORTED, IppJobState.COMPLETED}
)

_STATUS_TO_IPP_REASON: dict[PrinterStatus, str] = {
    PrinterStatus.MEDIA_OUT: "media-empty-error",
    PrinterStatus.COVER_OPEN: "cover-open-error",
    PrinterStatus.PAUSED: "paused",
    PrinterStatus.PAPER_JAM: "media-jam-error",
    PrinterStatus.RIBBON_OUT: "marker-supply-empty-error",
    PrinterStatus.MARK_SENSOR_ERROR: "media-needed-error",
    PrinterStatus.BUFFER_FULL: "spool-area-full-warning",
    PrinterStatus.OFFLINE: "shutdown",
}

# RFC 8010 delimiter & value tags
_TAG_OPERATION_ATTRS = 0x01
_TAG_JOB_ATTRS = 0x02
_TAG_END_OF_ATTRS = 0x03
_TAG_PRINTER_ATTRS = 0x04

_TAG_INTEGER = 0x21
_TAG_BOOLEAN = 0x22
_TAG_ENUM = 0x23
_TAG_RESOLUTION = 0x32
_TAG_RANGE_OF_INTEGER = 0x33
_TAG_BEG_COLLECTION = 0x34
_TAG_TEXT_WITH_LANG = 0x35
_TAG_NAME_WITH_LANG = 0x36
_TAG_END_COLLECTION = 0x37
_TAG_TEXT_WITHOUT_LANG = 0x41
_TAG_NAME_WITHOUT_LANG = 0x42
_TAG_KEYWORD = 0x44
_TAG_URI = 0x45
_TAG_CHARSET = 0x47
_TAG_NATURAL_LANGUAGE = 0x48
_TAG_MIME_MEDIA_TYPE = 0x49
_TAG_MEMBER_ATTR_NAME = 0x4A


class IppProtocolError(ValueError):
    """Raised when an incoming IPP binary request cannot be decoded cleanly."""


class _HttpRequestError(ValueError):
    """Structured HTTP framing error carrying an explicit status code."""

    def __init__(self, status_code: int, reason: str) -> None:
        super().__init__(reason)
        self.status_code = status_code
        self.reason = reason


@dataclass(frozen=True)
class IppRequest:
    """Decoded RFC 8010 IPP request."""

    version: tuple[int, int]
    operation_id: int
    request_id: int
    operation_attrs: dict[str, list[Any]]
    job_attrs: dict[str, list[Any]]
    document_data: bytes
    has_operation_group: bool = True


def _decode_ipp_value(tag: int, raw_val: bytes) -> Any:
    val_len = len(raw_val)
    if tag in (_TAG_INTEGER, _TAG_ENUM):
        if val_len != 4:
            raise IppProtocolError(f"Invalid length {val_len} for integer/enum tag 0x{tag:02x}")
        return struct.unpack(">i", raw_val)[0]
    if tag == _TAG_BOOLEAN:
        if val_len != 1 or raw_val[0] not in (0, 1):
            raise IppProtocolError(f"Invalid boolean value {raw_val!r}")
        return bool(raw_val[0])
    if tag == _TAG_RESOLUTION:
        if val_len != 9:
            raise IppProtocolError(f"Invalid resolution length {val_len}")
        return struct.unpack(">iiB", raw_val)
    if tag == _TAG_RANGE_OF_INTEGER:
        if val_len != 8:
            raise IppProtocolError(f"Invalid rangeOfInteger length {val_len}")
        return struct.unpack(">ii", raw_val)
    if tag in (_TAG_TEXT_WITH_LANG, _TAG_NAME_WITH_LANG):
        if val_len < 4:
            raise IppProtocolError("Truncated string-with-language value")
        lang_len = struct.unpack_from(">H", raw_val, 0)[0]
        if 2 + lang_len + 2 > val_len:
            raise IppProtocolError("Malformed string-with-language length")
        txt_len = struct.unpack_from(">H", raw_val, 2 + lang_len)[0]
        txt_start = 4 + lang_len
        if txt_start + txt_len != val_len:
            raise IppProtocolError("Malformed string-with-language text length")
        return raw_val[txt_start : txt_start + txt_len].decode("utf-8", errors="replace")
    if 0x40 <= tag <= 0x4F:
        return raw_val.decode("utf-8", errors="replace")
    return raw_val


def decode_ipp_request(payload: bytes) -> IppRequest:
    """Decode an RFC 8010 binary IPP request payload into structured attributes and body."""
    if len(payload) < 9:
        raise IppProtocolError(f"IPP payload too short ({len(payload)} bytes)")
    major, minor, op_id, req_id = struct.unpack_from(">BBHI", payload, 0)
    pos = 8
    op_attrs: dict[str, list[Any]] = {}
    job_attrs: dict[str, list[Any]] = {}
    current_group: dict[str, list[Any]] | None = None
    has_op_group = False
    last_name: str | None = None
    attr_count = 0
    # Stack of (target_dict, pending_member_name) for RFC 8010 collections (0x34/0x4A/0x37).
    coll_stack: list[tuple[dict[str, list[Any]], str | None]] = []

    while pos < len(payload):
        tag = payload[pos]
        pos += 1
        if tag == _TAG_END_OF_ATTRS:
            if coll_stack:
                raise IppProtocolError("Unclosed RFC 8010 collection attribute")
            return IppRequest(
                version=(major, minor),
                operation_id=op_id,
                request_id=req_id,
                operation_attrs=op_attrs,
                job_attrs=job_attrs,
                document_data=payload[pos:],
                has_operation_group=has_op_group,
            )
        if tag < 0x10:
            if coll_stack:
                raise IppProtocolError("Delimiter tag encountered inside open IPP collection")
            last_name = None
            if tag == _TAG_OPERATION_ATTRS:
                has_op_group = True
                current_group = op_attrs
            elif tag == _TAG_JOB_ATTRS:
                current_group = job_attrs
            else:
                current_group = {}
            continue

        if current_group is None:
            raise IppProtocolError("IPP attribute encountered before any group delimiter tag")

        attr_count += 1
        if attr_count > _MAX_IPP_ATTRS:
            raise IppProtocolError("IPP attribute count exceeds safety limit")
        if pos + 2 > len(payload):
            raise IppProtocolError("Truncated IPP attribute name length")
        name_len = struct.unpack_from(">H", payload, pos)[0]
        pos += 2
        if pos + name_len + 2 > len(payload):
            raise IppProtocolError("Truncated IPP attribute name or value length")
        name = payload[pos : pos + name_len].decode("utf-8", errors="replace")
        pos += name_len
        val_len = struct.unpack_from(">H", payload, pos)[0]
        pos += 2
        if pos + val_len > len(payload):
            raise IppProtocolError("Truncated IPP attribute value")
        raw_val = payload[pos : pos + val_len]
        pos += val_len

        if tag == _TAG_BEG_COLLECTION:
            if len(coll_stack) >= _MAX_IPP_COLLECTION_DEPTH:
                raise IppProtocolError("IPP collection nesting depth exceeds safety limit")
            new_coll: dict[str, list[Any]] = {}
            if coll_stack:
                parent_dict, member_name = coll_stack[-1]
                if not member_name:
                    raise IppProtocolError("Nested collection missing memberAttrName")
                parent_dict.setdefault(member_name, []).append(new_coll)
            else:
                effective_name = name if name else last_name
                if name:
                    last_name = name
                if not effective_name:
                    raise IppProtocolError("Collection attribute missing name")
                current_group.setdefault(effective_name, []).append(new_coll)
            coll_stack.append((new_coll, None))
            continue

        if tag == _TAG_END_COLLECTION:
            if not coll_stack:
                raise IppProtocolError("Unexpected endCollection (0x37) outside collection")
            coll_stack.pop()
            continue

        if tag == _TAG_MEMBER_ATTR_NAME:
            if not coll_stack:
                raise IppProtocolError("Unexpected memberAttrName (0x4A) outside collection")
            member_name = raw_val.decode("utf-8", errors="replace")
            if not member_name:
                raise IppProtocolError("Empty memberAttrName inside collection")
            coll_stack[-1] = (coll_stack[-1][0], member_name)
            continue

        val = _decode_ipp_value(tag, raw_val)
        if coll_stack:
            parent_dict, member_name = coll_stack[-1]
            if not member_name:
                raise IppProtocolError("Collection member value missing memberAttrName")
            parent_dict.setdefault(member_name, []).append(val)
        else:
            effective_name = name if name else last_name
            if name:
                last_name = name
            if not effective_name:
                raise IppProtocolError("IPP attribute value missing attribute name")
            current_group.setdefault(effective_name, []).append(val)

    raise IppProtocolError("Missing IPP end-of-attributes tag (0x03)")


def _pack_attr(buf: bytearray, tag: int, name: str, value: Any) -> None:
    name_bytes = name.encode("utf-8")
    if tag in (_TAG_INTEGER, _TAG_ENUM):
        val_bytes = struct.pack(">i", int(value))
    elif tag == _TAG_BOOLEAN:
        val_bytes = struct.pack(">B", 1 if value else 0)
    elif tag == _TAG_RESOLUTION:
        x_res, y_res, units = value
        val_bytes = struct.pack(">iiB", int(x_res), int(y_res), int(units))
    elif tag == _TAG_RANGE_OF_INTEGER:
        lo, hi = value
        val_bytes = struct.pack(">ii", int(lo), int(hi))
    elif isinstance(value, bytes):
        val_bytes = value
    else:
        val_bytes = str(value).encode("utf-8")
    buf.append(tag)
    buf.extend(struct.pack(">H", len(name_bytes)))
    buf.extend(name_bytes)
    buf.extend(struct.pack(">H", len(val_bytes)))
    buf.extend(val_bytes)


def _pack_attr_list(
    buf: bytearray, tag: int, name: str, values: list[Any] | tuple[Any, ...]
) -> None:
    for idx, val in enumerate(values):
        _pack_attr(buf, tag, name if idx == 0 else "", val)


def encode_ipp_response(
    *,
    version: tuple[int, int],
    status_code: int,
    request_id: int,
    status_message: str = "",
    groups: list[tuple[int, list[tuple[int, str, Any]]]] | None = None,
) -> bytes:
    """Encode an RFC 8010 binary IPP response."""
    buf = bytearray()
    buf.extend(struct.pack(">BBHI", version[0], version[1], status_code, request_id))
    buf.append(_TAG_OPERATION_ATTRS)
    _pack_attr(buf, _TAG_CHARSET, "attributes-charset", "utf-8")
    _pack_attr(buf, _TAG_NATURAL_LANGUAGE, "attributes-natural-language", "en")
    if status_message:
        _pack_attr(buf, _TAG_TEXT_WITHOUT_LANG, "status-message", status_message)

    for group_tag, attrs in groups or []:
        buf.append(group_tag)
        for val_tag, name, val in attrs:
            if isinstance(val, (list, tuple)) and val_tag not in (
                _TAG_RESOLUTION,
                _TAG_RANGE_OF_INTEGER,
            ):
                _pack_attr_list(buf, val_tag, name, val)
            else:
                _pack_attr(buf, val_tag, name, val)

    buf.append(_TAG_END_OF_ATTRS)
    return bytes(buf)


def build_ipp_request_bytes(
    operation_id: int,
    *,
    request_id: int = 1,
    version: tuple[int, int] = (2, 0),
    operation_attrs: list[tuple[int, str, Any]] | None = None,
    job_attrs: list[tuple[int, str, Any]] | None = None,
    document_data: bytes = b"",
) -> bytes:
    """Encode an RFC 8010 IPP request (useful for cross-platform clients and tests)."""
    buf = bytearray()
    buf.extend(struct.pack(">BBHI", version[0], version[1], operation_id, request_id))
    buf.append(_TAG_OPERATION_ATTRS)
    for tag, name, val in operation_attrs or []:
        _pack_attr(buf, tag, name, val)
    if job_attrs:
        buf.append(_TAG_JOB_ATTRS)
        for tag, name, val in job_attrs:
            _pack_attr(buf, tag, name, val)
    buf.append(_TAG_END_OF_ATTRS)
    if document_data:
        buf.extend(document_data)
    return bytes(buf)


def decode_ipp_response(
    payload: bytes,
) -> tuple[int, int, dict[str, list[Any]], list[dict[str, list[Any]]]]:
    """Decode an RFC 8010 IPP response into ``(status_code, request_id, op_attrs, obj_groups)``."""
    if len(payload) < 9:
        raise IppProtocolError(f"IPP response too short ({len(payload)} bytes)")
    _major, _minor, status_code, req_id = struct.unpack_from(">BBHI", payload, 0)
    pos = 8
    op_attrs: dict[str, list[Any]] = {}
    groups: list[dict[str, list[Any]]] = []
    current: dict[str, list[Any]] | None = None
    last_name: str | None = None

    while pos < len(payload):
        tag = payload[pos]
        pos += 1
        if tag == _TAG_END_OF_ATTRS:
            return status_code, req_id, op_attrs, groups
        if tag < 0x10:
            last_name = None
            if tag == _TAG_OPERATION_ATTRS:
                current = op_attrs
            else:
                grp: dict[str, list[Any]] = {}
                groups.append(grp)
                current = grp
            continue
        name_len = struct.unpack_from(">H", payload, pos)[0]
        pos += 2
        name = payload[pos : pos + name_len].decode("utf-8", errors="replace")
        pos += name_len
        val_len = struct.unpack_from(">H", payload, pos)[0]
        pos += 2
        raw_val = payload[pos : pos + val_len]
        pos += val_len
        eff = name if name else last_name
        if name:
            last_name = name
        val: Any
        if tag in (_TAG_INTEGER, _TAG_ENUM) and val_len == 4:
            val = struct.unpack(">i", raw_val)[0]
        elif tag == _TAG_BOOLEAN and val_len == 1:
            val = bool(raw_val[0])
        elif tag == _TAG_RESOLUTION and val_len == 9:
            val = struct.unpack(">iiB", raw_val)
        elif tag == _TAG_RANGE_OF_INTEGER and val_len == 8:
            val = struct.unpack(">ii", raw_val)
        elif 0x40 <= tag <= 0x4F:
            val = raw_val.decode("utf-8", errors="replace")
        else:
            val = raw_val
        if current is not None and eff:
            current.setdefault(eff, []).append(val)
    raise IppProtocolError("Missing end-of-attributes tag in IPP response")


class IppServerConfig(BaseModel):
    """Configuration for VirtRig's cross-platform RFC 8011 ``VirtualIppServer``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    printer_name: str = Field(default="VirtRig-IPP-Server", min_length=1, max_length=64)
    device_id: str = Field(default="ipp-server-1", min_length=1, max_length=64)
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=0, ge=0, le=65535)
    default_media: str = Field(default="a4")
    supported_media: tuple[str, ...] = Field(default=("a4", "a5", "letter", "legal"))
    custom_media: tuple[MediaConfig, ...] = Field(default=())
    render_dpi: int = Field(default=150, ge=72, le=600)
    color_supported: bool = Field(default=True)
    duplex_supported: bool = Field(default=True)
    max_queued_jobs: int = Field(default=16, ge=1, le=256)
    max_documents_per_job: int = Field(default=16, ge=1, le=64)
    max_retained_job_records: int = Field(default=200, ge=10, le=2000)
    max_concurrent_connections: int = Field(default=64, ge=1, le=512)
    request_timeout_seconds: float = Field(default=15.0, gt=0.2, le=120.0)
    processing_delay_seconds: float = Field(default=0.0, ge=0.0, le=10.0)
    abort_jobs_on_fault: bool = Field(default=False)
    isolate_render_process: bool = Field(default=True)
    limits: SecurityLimits = Field(default_factory=SecurityLimits)

    @field_validator("host")
    @classmethod
    def _validate_host(cls, value: str) -> str:
        if value not in _LOOPBACK_HOSTS:
            raise ValueError(
                f"VirtualIppServer only allows loopback hosts ({sorted(_LOOPBACK_HOSTS)}), "
                f"got {value!r}"
            )
        return value

    @field_validator("port")
    @classmethod
    def _validate_port(cls, value: int) -> int:
        if value != 0 and value < 1024:
            raise ValueError("Privileged ports (< 1024) are disallowed; use 0 or >= 1024.")
        return value

    @field_validator("default_media")
    @classmethod
    def _validate_default_media(cls, value: str) -> str:
        key = value.strip().lower()
        if key != "custom" and key not in _PRESET_PWG_KEYWORDS:
            raise ValueError(
                f"Unsupported default_media {value!r}. Supported: {sorted(_PRESET_PWG_KEYWORDS)} "
                "or 'custom' (when custom_media is configured)"
            )
        return key

    @model_validator(mode="after")
    def _validate_custom_default(self) -> IppServerConfig:
        if self.default_media == "custom" and not self.custom_media:
            raise ValueError("default_media='custom' requires at least one entry in custom_media")
        return self

    @field_validator("supported_media")
    @classmethod
    def _validate_supported_media(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value:
            raise ValueError("supported_media must contain at least one preset")
        out: list[str] = []
        for item in value:
            key = item.strip().lower()
            if key not in _PRESET_PWG_KEYWORDS:
                raise ValueError(
                    f"Unsupported media preset {item!r}. Supported: {sorted(_PRESET_PWG_KEYWORDS)}"
                )
            if key not in out:
                out.append(key)
        return tuple(out)


@dataclass(frozen=True)
class _SubmittedDocument:
    document_number: int
    document_name: str
    content_type: str
    data: bytes


@dataclass
class IppJobRecord:
    """Tracked RFC 8011 IPP job lifecycle record."""

    job_id: int
    job_name: str
    originating_user: str
    media_keyword: str
    orientation: Orientation | None
    color_mode: ColorMode
    copies: int
    dpi: int
    state: IppJobState = IppJobState.PENDING_HELD
    state_reasons: list[str] = field(default_factory=lambda: ["job-data-insufficient"])
    documents: list[_SubmittedDocument] = field(default_factory=list)
    document_count: int = 0
    closed: bool = False
    impressions_completed: int = 0
    created_at_s: int = 0
    processing_at_s: int = 0
    completed_at_s: int = 0
    store_job_id: str | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)


def _first_str(attrs: dict[str, list[Any]], key: str, default: str = "") -> str:
    vals = attrs.get(key)
    if not vals:
        return default
    return str(vals[0])


def _first_int(attrs: dict[str, list[Any]], key: str, default: int = 0) -> int:
    vals = attrs.get(key)
    if not vals:
        return default
    try:
        return int(vals[0])
    except (TypeError, ValueError):
        return default


def _first_bool(attrs: dict[str, list[Any]], key: str, default: bool = False) -> bool:
    vals = attrs.get(key)
    if not vals:
        return default
    return bool(vals[0])


def _parse_orientation(raw: Any) -> Orientation | None:
    if raw is None:
        return None
    if isinstance(raw, int):
        if raw in (4, 5):
            return Orientation.LANDSCAPE
        if raw in (3, 6):
            return Orientation.PORTRAIT
        return None
    norm = str(raw).strip().lower()
    if norm in ("landscape", "reverse-landscape", "4", "5"):
        return Orientation.LANDSCAPE
    if norm in ("portrait", "reverse-portrait", "3", "6"):
        return Orientation.PORTRAIT
    return None


def _parse_color_mode(raw: str, *, color_supported: bool) -> ColorMode:
    if not color_supported:
        return ColorMode.MONOCHROME
    norm = raw.strip().lower()
    if norm == "monochrome":
        return ColorMode.MONOCHROME
    if norm == "color":
        return ColorMode.COLOR
    return ColorMode.AUTO


class VirtualIppServer:
    """Cross-platform RFC 8011 virtual IPP/2.0 server with multi-document & fault simulation.

    Runs an asynchronous HTTP/1.1 + RFC 8010 binary IPP listener on a loopback port
    and processes queued print jobs on a dedicated worker thread using VirtRig's
    process-isolated ``render_document_bytes`` pipeline.
    """

    def __init__(
        self,
        config: IppServerConfig | None = None,
        *,
        store: PrintJobStore | None = None,
        on_job_rendered: Callable[[PrintJob], None] | None = None,
        on_job_finished: Callable[[PrintJob], None] | None = None,
    ) -> None:
        self.config = config or IppServerConfig()
        self.store = store or PrintJobStore(limits=self.config.limits)
        self._on_job_rendered = on_job_rendered
        self._on_job_finished = on_job_finished
        self.state = PrinterState()
        self._start_mono = time.monotonic()
        self._processing_delay = self.config.processing_delay_seconds

        self._lifecycle_lock = threading.RLock()
        self._lock = threading.RLock()
        self._state_cv = threading.Condition(self._lock)
        self._jobs: dict[int, IppJobRecord] = {}
        self._queue: list[int] = []
        self._active_job_id: int | None = None
        self._next_job_id = 1
        self._offline = False
        self._busy_override = False
        self._stop_event = threading.Event()

        self._loop: asyncio.AbstractEventLoop | None = None
        self._server: asyncio.Server | None = None
        self._net_thread: threading.Thread | None = None
        self._worker_thread: threading.Thread | None = None
        self._bound_host: str = self.config.host
        self._bound_port: int = self.config.port
        self._active_connections: set[asyncio.Task[None]] = set()
        self._ready_event = threading.Event()
        self._startup_error: BaseException | None = None

        self._media_keywords: tuple[str, ...] = self._build_media_keywords()
        self._default_media_kw: str = (
            self.config.custom_media[0].to_pwg_media_keyword()
            if self.config.default_media == "custom"
            else _PRESET_PWG_KEYWORDS[self.config.default_media]
        )

    def _build_media_keywords(self) -> tuple[str, ...]:
        kws: list[str] = [_PRESET_PWG_KEYWORDS[m] for m in self.config.supported_media]
        default_kw = (
            self.config.custom_media[0].to_pwg_media_keyword()
            if self.config.default_media == "custom"
            else _PRESET_PWG_KEYWORDS[self.config.default_media]
        )
        if default_kw not in kws:
            kws.insert(0, default_kw)
        for custom in self.config.custom_media:
            kw = custom.to_pwg_media_keyword()
            if kw not in kws:
                kws.append(kw)
        return tuple(kws)

    @property
    def port(self) -> int:
        if self._bound_port <= 0:
            raise RuntimeError("VirtualIppServer has not been started")
        return self._bound_port

    @property
    def uri(self) -> str:
        host_fmt = f"[{self._bound_host}]" if ":" in self._bound_host else self._bound_host
        return f"ipp://{host_fmt}:{self.port}/ipp/print"

    def bind_endpoint(self, host: str, port: int) -> None:
        """Bind externally-managed transport host/port (used by declarative ``ipp_server``)."""
        with self._lock:
            self._bound_host = host
            self._bound_port = int(port)

    @property
    def is_running(self) -> bool:
        return (
            self._net_thread is not None
            and self._net_thread.is_alive()
            and not self._stop_event.is_set()
        )

    def start_worker(self) -> None:
        """Start only the background job worker (when transport is owned externally)."""
        with self._lock:
            if self._worker_thread is not None and self._worker_thread.is_alive():
                return
            self._stop_event.clear()
            self._offline = False
            self._start_mono = time.monotonic()
            self._worker_thread = threading.Thread(
                target=self._worker_loop,
                name=f"virtrig-ippsrv-worker-{self.config.device_id}",
                daemon=True,
            )
            self._worker_thread.start()

    def stop_worker(self) -> None:
        """Cancel active IPP jobs and join only the background job worker thread."""
        with self._state_cv:
            self._stop_event.set()
            for job in self._jobs.values():
                if job.state not in _TERMINAL_JOB_STATES:
                    job.cancel_event.set()
            self._state_cv.notify_all()

        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=self.config.limits.max_render_seconds + 3.0)
        self._worker_thread = None

    def handle_http_request(
        self,
        method: str,
        path: str,
        headers: dict[str, str],
        body: bytes,
    ) -> bytes:
        """Process a complete parsed HTTP/1.1 IPP request and return raw HTTP response bytes."""
        del path, headers
        if method != "POST":
            return (
                b"HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
            )
        try:
            ipp_req = decode_ipp_request(body)
        except IppProtocolError as exc:
            ipp_resp = encode_ipp_response(
                version=(2, 0),
                status_code=IppStatus.CLIENT_ERROR_BAD_REQUEST,
                request_id=1,
                status_message=str(exc),
            )
        else:
            ipp_resp = self._dispatch_ipp_request(ipp_req)
        return (
            f"HTTP/1.1 200 OK\r\n"
            f"Content-Type: application/ipp\r\n"
            f"Content-Length: {len(ipp_resp)}\r\n"
            f"Connection: close\r\n\r\n"
        ).encode("ascii") + ipp_resp

    def start(self, *, startup_timeout: float = 5.0) -> VirtualIppServer:
        """Start the loopback IPP/2.0 listener and background rendering worker."""
        with self._lock:
            if self.is_running:
                return self
            self._stop_event.clear()
            self._ready_event.clear()
            self._startup_error = None
            self._offline = False
            self._start_mono = time.monotonic()

            self._worker_thread = threading.Thread(
                target=self._worker_loop,
                name=f"virtrig-ippsrv-worker-{self.config.device_id}",
                daemon=True,
            )
            self._worker_thread.start()

            self._net_thread = threading.Thread(
                target=self._run_net_loop,
                name=f"virtrig-ippsrv-net-{self.config.device_id}",
                daemon=True,
            )
            self._net_thread.start()

        if not self._ready_event.wait(timeout=startup_timeout):
            self.stop()
            raise TimeoutError(f"Timed out starting VirtualIppServer after {startup_timeout:.1f}s")
        if self._startup_error is not None:
            err = self._startup_error
            self.stop()
            raise err
        return self

    def stop(self) -> None:
        """Stop the IPP listener, cancel active jobs, and join background threads."""
        with self._state_cv:
            self._stop_event.set()
            for job in self._jobs.values():
                if job.state not in _TERMINAL_JOB_STATES:
                    job.cancel_event.set()
            self._state_cv.notify_all()

        loop = self._loop
        if loop is not None and loop.is_running():
            fut = asyncio.run_coroutine_threadsafe(self._shutdown_server_async(), loop)
            with contextlib.suppress(Exception):
                fut.result(timeout=3.0)
            loop.call_soon_threadsafe(loop.stop)

        if self._net_thread is not None and self._net_thread.is_alive():
            self._net_thread.join(timeout=3.0)
        self._net_thread = None

        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=self.config.limits.max_render_seconds + 3.0)
        self._worker_thread = None
        self._loop = None
        self._server = None
        self._bound_port = self.config.port

    def __enter__(self) -> VirtualIppServer:
        return self.start()

    def __exit__(self, _exc_type: object, _exc: BaseException | None, _tb: object) -> None:
        self.stop()

    def set_processing_delay(self, seconds: float) -> None:
        """Configure deterministic processing delay for mid-render cancel & busy tests."""
        if seconds < 0.0 or seconds > 10.0:
            raise ValueError("processing_delay_seconds must be within [0.0, 10.0]")
        with self._lock:
            self._processing_delay = float(seconds)

    def set_status(self, status: PrinterStatus) -> None:
        """Transition simulated printer state and wake queued jobs upon recovery."""
        toggle_offline: bool | None = None
        with self._lifecycle_lock:
            with self._state_cv:
                self.state.status = status
                self._busy_override = status in (PrinterStatus.PRINTING, PrinterStatus.BUFFER_FULL)
                if status == PrinterStatus.OFFLINE:
                    if not self._offline:
                        self._offline = True
                        toggle_offline = True
                else:
                    if self._offline:
                        self._offline = False
                        toggle_offline = False
                    if status == PrinterStatus.READY:
                        for qid in self._queue:
                            qrec = self._jobs.get(qid)
                            if qrec is not None and qrec.state == IppJobState.PROCESSING_STOPPED:
                                qrec.state = IppJobState.PENDING
                                qrec.state_reasons = ["none"]
                self._state_cv.notify_all()
            if toggle_offline is not None:
                self._apply_listener_offline_state(toggle_offline)

    def set_offline(self, offline: bool) -> None:
        """Simulate network outage (refuse TCP connections) and recovery on the exact same port."""
        changed = False
        with self._lifecycle_lock:
            with self._state_cv:
                if offline != self._offline:
                    self._offline = offline
                    changed = True
                self.state.status = PrinterStatus.OFFLINE if offline else PrinterStatus.READY
                if not offline:
                    self._busy_override = False
                    for qid in self._queue:
                        qrec = self._jobs.get(qid)
                        if qrec is not None and qrec.state == IppJobState.PROCESSING_STOPPED:
                            qrec.state = IppJobState.PENDING
                            qrec.state_reasons = ["none"]
                self._state_cv.notify_all()
            if changed:
                self._apply_listener_offline_state(offline)

    def _apply_listener_offline_state(self, offline: bool) -> None:
        """Toggle the asyncio listener outside ``self._lock`` to prevent ABBA deadlocks."""
        loop = self._loop
        if loop is None or not loop.is_running():
            return
        coro = self._close_listener_only() if offline else self._reopen_listener_only()
        fut = asyncio.run_coroutine_threadsafe(coro, loop)
        fut.result(timeout=3.0)

    def get_job_record(self, job_id: int) -> IppJobRecord | None:
        """Return the tracked RFC 8011 job record for inspection in tests."""
        with self._lock:
            return self._jobs.get(job_id)

    def list_job_records(self) -> list[IppJobRecord]:
        with self._lock:
            return list(self._jobs.values())

    # ------------------------------------------------------------------
    # Asyncio HTTP/1.1 + IPP network server
    # ------------------------------------------------------------------

    def _run_net_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._start_listener_async())
            self._ready_event.set()
            loop.run_forever()
        except BaseException as exc:
            self._startup_error = exc
            self._ready_event.set()
        finally:
            with contextlib.suppress(Exception):
                loop.run_until_complete(self._shutdown_server_async())
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                with contextlib.suppress(Exception):
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.close()

    async def _start_listener_async(self) -> None:
        self._server = await asyncio.start_server(
            self._on_client_connected,
            host=self.config.host,
            port=self._bound_port,
        )
        sockets = self._server.sockets
        if not sockets:
            raise RuntimeError("VirtualIppServer failed to bind a loopback socket")
        self._bound_port = int(sockets[0].getsockname()[1])

    async def _close_listener_only(self) -> None:
        server = self._server
        self._server = None
        if server is not None:
            server.close()
        for task in list(self._active_connections):
            task.cancel()
        if self._active_connections:
            with contextlib.suppress(Exception):
                async with asyncio.timeout(1.0):
                    await asyncio.gather(*list(self._active_connections), return_exceptions=True)
        if server is not None:
            with contextlib.suppress(Exception):
                async with asyncio.timeout(1.0):
                    await server.wait_closed()

    async def _reopen_listener_only(self) -> None:
        if self._server is None:
            self._server = await asyncio.start_server(
                self._on_client_connected,
                host=self.config.host,
                port=self._bound_port,
            )

    async def _shutdown_server_async(self) -> None:
        await self._close_listener_only()

    def _on_client_connected(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        if len(self._active_connections) >= self.config.max_concurrent_connections:
            task = asyncio.create_task(self._reject_connection_overloaded(writer))
            self._active_connections.add(task)
            task.add_done_callback(self._active_connections.discard)
            return
        task = asyncio.create_task(self._handle_connection(reader, writer))
        self._active_connections.add(task)
        task.add_done_callback(self._active_connections.discard)

    async def _reject_connection_overloaded(self, writer: asyncio.StreamWriter) -> None:
        try:
            writer.write(
                b"HTTP/1.1 503 Service Unavailable\r\n"
                b"Content-Length: 0\r\nConnection: close\r\n\r\n"
            )
            await writer.drain()
            if writer.can_write_eof():
                with contextlib.suppress(OSError):
                    writer.write_eof()
            await asyncio.sleep(0.01)
        except OSError:
            pass
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _read_http_request(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> tuple[str, str, dict[str, str], bytes] | None:
        header_buf = bytearray()
        while b"\r\n\r\n" not in header_buf:
            chunk = await reader.read(4096)
            if not chunk:
                return None
            header_buf.extend(chunk)
            if len(header_buf) > _MAX_HTTP_HEADER_BYTES:
                raise _HttpRequestError(431, "Request Header Fields Too Large")

        sep_idx = header_buf.index(b"\r\n\r\n")
        raw_head = bytes(header_buf[:sep_idx])
        remainder = bytes(header_buf[sep_idx + 4 :])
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

        if headers.get("expect", "").lower() == "100-continue":
            writer.write(b"HTTP/1.1 100 Continue\r\n\r\n")
            await writer.drain()

        max_body = self.config.limits.max_job_bytes + 65536
        if has_chunked:
            body = await self._read_chunked_body(reader, remainder, max_body)
        else:
            cl_raw = content_lengths[0] if content_lengths else "0"
            if not cl_raw.isdigit():
                raise _HttpRequestError(400, "Invalid Content-Length")
            content_length = int(cl_raw)
            if content_length > max_body:
                raise OverflowError("PAYLOAD_TOO_LARGE")
            body_buf = bytearray(remainder)
            while len(body_buf) < content_length:
                need = min(65536, content_length - len(body_buf))
                chunk = await reader.read(need)
                if not chunk:
                    raise EOFError("Client disconnected mid-request")
                body_buf.extend(chunk)
            body = bytes(body_buf[:content_length])

        return method, path, headers, body

    async def _read_chunked_body(
        self, reader: asyncio.StreamReader, initial: bytes, max_body: int
    ) -> bytes:
        buf = bytearray(initial)
        out = bytearray()
        while True:
            while b"\r\n" not in buf:
                chunk = await reader.read(4096)
                if not chunk:
                    raise EOFError("Client disconnected during chunked body")
                buf.extend(chunk)
                if len(buf) > 4096:
                    raise _HttpRequestError(400, "Oversized chunk size line")
            nl = buf.index(b"\r\n")
            size_line = bytes(buf[:nl]).split(b";", 1)[0].strip()
            del buf[: nl + 2]
            if not size_line or not all(c in b"0123456789abcdefABCDEF" for c in size_line):
                raise _HttpRequestError(400, "Invalid chunk size")
            chunk_size = int(size_line, 16)
            if chunk_size == 0:
                break
            if len(out) + chunk_size > max_body:
                raise OverflowError("PAYLOAD_TOO_LARGE")
            while len(buf) < chunk_size + 2:
                chunk = await reader.read(65536)
                if not chunk:
                    raise EOFError("Client disconnected inside chunk")
                buf.extend(chunk)
            if buf[chunk_size : chunk_size + 2] != b"\r\n":
                raise _HttpRequestError(400, "Missing CRLF chunk terminator")
            out.extend(buf[:chunk_size])
            del buf[: chunk_size + 2]
        return bytes(out)

    async def _handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            async with asyncio.timeout(self.config.request_timeout_seconds):
                req_tuple = await self._read_http_request(reader, writer)
            if req_tuple is None:
                return
            method, _path, _headers, body = req_tuple
            if method != "POST":
                resp = (
                    b"HTTP/1.1 405 Method Not Allowed\r\n"
                    b"Content-Length: 0\r\nConnection: close\r\n\r\n"
                )
                writer.write(resp)
                await writer.drain()
                return

            try:
                ipp_req = decode_ipp_request(body)
            except IppProtocolError as exc:
                ipp_resp = encode_ipp_response(
                    version=(2, 0),
                    status_code=IppStatus.CLIENT_ERROR_BAD_REQUEST,
                    request_id=1,
                    status_message=str(exc),
                )
            else:
                ipp_resp = self._dispatch_ipp_request(ipp_req)

            http_resp = (
                f"HTTP/1.1 200 OK\r\n"
                f"Content-Type: application/ipp\r\n"
                f"Content-Length: {len(ipp_resp)}\r\n"
                f"Connection: close\r\n\r\n"
            ).encode("ascii") + ipp_resp
            writer.write(http_resp)
            await writer.drain()
        except _HttpRequestError as exc:
            with contextlib.suppress(OSError):
                writer.write(
                    f"HTTP/1.1 {exc.status_code} {exc.reason}\r\n"
                    "Content-Length: 0\r\nConnection: close\r\n\r\n".encode("ascii")
                )
                await writer.drain()
        except TimeoutError:
            with contextlib.suppress(OSError):
                writer.write(
                    b"HTTP/1.1 408 Request Timeout\r\n"
                    b"Content-Length: 0\r\nConnection: close\r\n\r\n"
                )
                await writer.drain()
        except OverflowError:
            with contextlib.suppress(OSError):
                writer.write(
                    b"HTTP/1.1 413 Payload Too Large\r\n"
                    b"Content-Length: 0\r\nConnection: close\r\n\r\n"
                )
                await writer.drain()
        except (EOFError, ValueError, OSError, asyncio.CancelledError):
            # Abrupt client disconnect or closed socket: clean teardown, no crash.
            pass
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    # ------------------------------------------------------------------
    # RFC 8011 IPP Operation Dispatch
    # ------------------------------------------------------------------

    def _uptime_seconds(self) -> int:
        return max(1, int(time.monotonic() - self._start_mono))

    def _queued_job_count_locked(self) -> int:
        return sum(1 for j in self._jobs.values() if j.state not in _TERMINAL_JOB_STATES)

    def _current_printer_ipp_state_locked(self) -> tuple[IppPrinterState, list[str], bool]:
        st = self.state.status
        if st in BLOCKING_PRINTER_STATUSES and st not in (
            PrinterStatus.BUFFER_FULL,
            PrinterStatus.OFFLINE,
        ):
            reason = _STATUS_TO_IPP_REASON.get(st, "other-error")
            return IppPrinterState.STOPPED, [reason], True
        if st == PrinterStatus.OFFLINE:
            return IppPrinterState.STOPPED, ["shutdown"], False
        if st == PrinterStatus.BUFFER_FULL:
            return IppPrinterState.PROCESSING, ["spool-area-full-warning"], False
        active_queue = self._queued_job_count_locked()
        accepting = active_queue < self.config.max_queued_jobs
        if self._active_job_id is not None or st == PrinterStatus.PRINTING:
            reasons = ["none"] if accepting else ["spool-area-full-warning"]
            return IppPrinterState.PROCESSING, reasons, accepting
        return IppPrinterState.IDLE, ["none"], accepting

    def _resolve_media_keyword(self, requested: str) -> str | None:
        if not requested:
            return self._default_media_kw
        if requested in self._media_keywords:
            return requested
        # Accept custom PWG media keywords parseable by MediaConfig
        if requested.startswith("custom_"):
            try:
                MediaConfig.from_pwg_media_keyword(requested, dpi=self.config.render_dpi)
                return requested
            except ValueError:
                return None
        return None

    def _resolve_dpi(self, job_attrs: dict[str, list[Any]]) -> int:
        res_vals = job_attrs.get("printer-resolution")
        if res_vals and isinstance(res_vals[0], tuple):
            x_res, _y_res, units = res_vals[0]
            dpi = round(x_res * 2.54) if units == 4 else int(x_res)
            if 72 <= dpi <= 600:
                return dpi
        return self.config.render_dpi

    def _job_attrs_group(self, rec: IppJobRecord) -> tuple[int, list[tuple[int, str, Any]]]:
        attrs: list[tuple[int, str, Any]] = [
            (_TAG_INTEGER, "job-id", rec.job_id),
            (_TAG_URI, "job-uri", f"{self.uri}/{rec.job_id}"),
            (_TAG_URI, "job-printer-uri", self.uri),
            (_TAG_NAME_WITHOUT_LANG, "job-name", rec.job_name),
            (_TAG_NAME_WITHOUT_LANG, "job-originating-user-name", rec.originating_user),
            (_TAG_ENUM, "job-state", int(rec.state)),
            (_TAG_KEYWORD, "job-state-reasons", list(rec.state_reasons)),
            (_TAG_INTEGER, "number-of-documents", rec.document_count),
            (_TAG_INTEGER, "job-impressions-completed", rec.impressions_completed),
            (_TAG_INTEGER, "copies", rec.copies),
            (_TAG_KEYWORD, "media", rec.media_keyword),
            (_TAG_INTEGER, "time-at-creation", rec.created_at_s),
        ]
        if rec.processing_at_s > 0:
            attrs.append((_TAG_INTEGER, "time-at-processing", rec.processing_at_s))
        if rec.completed_at_s > 0:
            attrs.append((_TAG_INTEGER, "time-at-completed", rec.completed_at_s))
        return (_TAG_JOB_ATTRS, attrs)

    def _extract_requested_media(self, job_attrs: dict[str, list[Any]]) -> str:
        media_req = _first_str(job_attrs, "media", "")
        if media_req:
            return media_req
        media_cols = job_attrs.get("media-col")
        if media_cols and isinstance(media_cols[0], dict):
            col: dict[str, list[Any]] = media_cols[0]
            for key in ("media-size-name", "media-key"):
                vals = col.get(key)
                if vals and isinstance(vals[0], str):
                    return vals[0]
        return ""

    def _validate_job_params(self, req: IppRequest) -> tuple[IppStatus, str] | None:
        doc_fmt = _first_str(req.operation_attrs, "document-format", "")
        if doc_fmt and doc_fmt not in _SUPPORTED_DOC_FORMATS:
            return (
                IppStatus.CLIENT_ERROR_DOCUMENT_FORMAT_NOT_SUPPORTED,
                f"Unsupported document-format: {doc_fmt}",
            )
        media_req = self._extract_requested_media(req.job_attrs)
        if media_req and self._resolve_media_keyword(media_req) is None:
            return (
                IppStatus.CLIENT_ERROR_ATTRIBUTES_OR_VALUES_NOT_SUPPORTED,
                f"Unsupported media: {media_req}",
            )
        orient_vals = req.job_attrs.get("orientation-requested")
        if orient_vals and _parse_orientation(orient_vals[0]) is None:
            return (
                IppStatus.CLIENT_ERROR_ATTRIBUTES_OR_VALUES_NOT_SUPPORTED,
                f"Unsupported orientation-requested: {orient_vals[0]!r}",
            )
        copies = _first_int(req.job_attrs, "copies", 1)
        if copies < 1 or copies > self.config.limits.max_copies_per_job:
            return (
                IppStatus.CLIENT_ERROR_ATTRIBUTES_OR_VALUES_NOT_SUPPORTED,
                f"Copies {copies} outside allowed range 1..{self.config.limits.max_copies_per_job}",
            )
        return None

    def _prune_old_terminal_jobs_locked(self) -> None:
        if len(self._jobs) <= self.config.max_retained_job_records:
            return
        for jid in list(self._jobs.keys()):
            if len(self._jobs) <= self.config.max_retained_job_records:
                break
            if self._jobs[jid].state in _TERMINAL_JOB_STATES:
                del self._jobs[jid]

    def _dispatch_ipp_request(self, req: IppRequest) -> bytes:
        op = req.operation_id
        if req.version[0] not in (1, 2):
            return encode_ipp_response(
                version=(2, 0),
                status_code=IppStatus.SERVER_ERROR_VERSION_NOT_SUPPORTED,
                request_id=max(1, req.request_id),
                status_message=f"Unsupported IPP version {req.version[0]}.{req.version[1]}",
            )
        ver = req.version if req.version in ((1, 1), (2, 0)) else (2, 0)
        if req.request_id < 1 or not req.has_operation_group:
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.CLIENT_ERROR_BAD_REQUEST,
                request_id=max(1, req.request_id),
                status_message="Missing operation-attributes-tag or invalid request-id",
            )
        charset = _first_str(req.operation_attrs, "attributes-charset", "").lower()
        if not charset:
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.CLIENT_ERROR_BAD_REQUEST,
                request_id=req.request_id,
                status_message="Missing required attributes-charset",
            )
        if charset not in _SUPPORTED_CHARSETS:
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.CLIENT_ERROR_CHARSET_NOT_SUPPORTED,
                request_id=req.request_id,
                status_message=f"Unsupported attributes-charset: {charset}",
            )
        if not _first_str(req.operation_attrs, "attributes-natural-language", ""):
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.CLIENT_ERROR_BAD_REQUEST,
                request_id=req.request_id,
                status_message="Missing required attributes-natural-language",
            )
        if not (
            _first_str(req.operation_attrs, "printer-uri", "")
            or _first_str(req.operation_attrs, "job-uri", "")
        ):
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.CLIENT_ERROR_BAD_REQUEST,
                request_id=req.request_id,
                status_message="Missing required printer-uri or job-uri",
            )

        if op == IppOperation.GET_PRINTER_ATTRIBUTES:
            return self._handle_get_printer_attributes(req, ver)
        if op == IppOperation.VALIDATE_JOB:
            err = self._validate_job_params(req)
            if err is not None:
                return encode_ipp_response(
                    version=ver,
                    status_code=err[0],
                    request_id=req.request_id,
                    status_message=err[1],
                )
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.SUCCESSFUL_OK,
                request_id=req.request_id,
                status_message="successful-ok",
            )
        if op == IppOperation.PRINT_JOB:
            return self._handle_print_job(req, ver)
        if op == IppOperation.CREATE_JOB:
            return self._handle_create_job(req, ver)
        if op == IppOperation.SEND_DOCUMENT:
            return self._handle_send_document(req, ver)
        if op == IppOperation.CLOSE_JOB:
            return self._handle_close_job(req, ver)
        if op == IppOperation.CANCEL_JOB:
            return self._handle_cancel_job(req, ver)
        if op == IppOperation.GET_JOB_ATTRIBUTES:
            return self._handle_get_job_attributes(req, ver)
        if op == IppOperation.GET_JOBS:
            return self._handle_get_jobs(req, ver)

        return encode_ipp_response(
            version=ver,
            status_code=IppStatus.SERVER_ERROR_OPERATION_NOT_SUPPORTED,
            request_id=req.request_id,
            status_message=f"Unsupported IPP operation 0x{op:04x}",
        )

    def _handle_get_printer_attributes(self, req: IppRequest, ver: tuple[int, int]) -> bytes:
        with self._lock:
            p_state, p_reasons, accepting = self._current_printer_ipp_state_locked()
            queued = self._queued_job_count_locked()
            color_modes = (
                ["auto", "color", "monochrome"] if self.config.color_supported else ["monochrome"]
            )
            sides = (
                ["one-sided", "two-sided-long-edge", "two-sided-short-edge"]
                if self.config.duplex_supported
                else ["one-sided"]
            )
            printer_attrs: list[tuple[int, str, Any]] = [
                (_TAG_URI, "printer-uri-supported", self.uri),
                (_TAG_KEYWORD, "uri-security-supported", "none"),
                (_TAG_KEYWORD, "uri-authentication-supported", "none"),
                (_TAG_NAME_WITHOUT_LANG, "printer-name", self.config.printer_name),
                (_TAG_TEXT_WITHOUT_LANG, "printer-make-and-model", "VirtRig Virtual IPP Server"),
                (_TAG_ENUM, "printer-state", int(p_state)),
                (_TAG_KEYWORD, "printer-state-reasons", p_reasons),
                (_TAG_BOOLEAN, "printer-is-accepting-jobs", accepting),
                (_TAG_INTEGER, "queued-job-count", queued),
                (_TAG_KEYWORD, "ipp-versions-supported", ["1.1", "2.0"]),
                (
                    _TAG_ENUM,
                    "operations-supported",
                    [int(o) for o in IppOperation],
                ),
                (_TAG_CHARSET, "charset-configured", "utf-8"),
                (_TAG_CHARSET, "charset-supported", "utf-8"),
                (_TAG_NATURAL_LANGUAGE, "natural-language-configured", "en"),
                (_TAG_NATURAL_LANGUAGE, "generated-natural-language-supported", "en"),
                (_TAG_MIME_MEDIA_TYPE, "document-format-default", "application/pdf"),
                (_TAG_MIME_MEDIA_TYPE, "document-format-supported", list(_SUPPORTED_DOC_FORMATS)),
                (_TAG_BOOLEAN, "color-supported", self.config.color_supported),
                (_TAG_BOOLEAN, "multiple-document-jobs-supported", True),
                (_TAG_KEYWORD, "media-default", self._default_media_kw),
                (_TAG_KEYWORD, "media-supported", list(self._media_keywords)),
                (_TAG_KEYWORD, "media-ready", list(self._media_keywords)),
                (_TAG_ENUM, "orientation-requested-default", 3),
                (_TAG_ENUM, "orientation-requested-supported", [3, 4, 5, 6]),
                (
                    _TAG_KEYWORD,
                    "print-color-mode-default",
                    "auto" if self.config.color_supported else "monochrome",
                ),
                (_TAG_KEYWORD, "print-color-mode-supported", color_modes),
                (_TAG_KEYWORD, "sides-default", "one-sided"),
                (_TAG_KEYWORD, "sides-supported", sides),
                (_TAG_INTEGER, "copies-default", 1),
                (
                    _TAG_RANGE_OF_INTEGER,
                    "copies-supported",
                    (1, self.config.limits.max_copies_per_job),
                ),
                (
                    _TAG_RESOLUTION,
                    "printer-resolution-default",
                    (self.config.render_dpi, self.config.render_dpi, 3),
                ),
                (
                    _TAG_RESOLUTION,
                    "printer-resolution-supported",
                    (self.config.render_dpi, self.config.render_dpi, 3),
                ),
                (_TAG_INTEGER, "printer-up-time", self._uptime_seconds()),
            ]
        return encode_ipp_response(
            version=ver,
            status_code=IppStatus.SUCCESSFUL_OK,
            request_id=req.request_id,
            status_message="successful-ok",
            groups=[(_TAG_PRINTER_ATTRS, printer_attrs)],
        )

    def _handle_print_job(self, req: IppRequest, ver: tuple[int, int]) -> bytes:
        err = self._validate_job_params(req)
        if err is not None:
            return encode_ipp_response(
                version=ver, status_code=err[0], request_id=req.request_id, status_message=err[1]
            )
        if len(req.document_data) > self.config.limits.max_job_bytes:
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.CLIENT_ERROR_REQUEST_ENTITY_TOO_LARGE,
                request_id=req.request_id,
                status_message="Document exceeds max_job_bytes",
            )

        with self._state_cv:
            if self._offline or self.state.status == PrinterStatus.OFFLINE:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.SERVER_ERROR_NOT_ACCEPTING_JOBS,
                    request_id=req.request_id,
                    status_message="Printer is offline and not accepting jobs",
                )
            if (
                self.state.status == PrinterStatus.BUFFER_FULL
                or self._busy_override
                or self._queued_job_count_locked() >= self.config.max_queued_jobs
            ):
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.SERVER_ERROR_BUSY,
                    request_id=req.request_id,
                    status_message="Printer busy or print queue full",
                )

            rec = self._create_job_record_locked(req)
            doc_fmt = _first_str(req.operation_attrs, "document-format", "application/pdf")
            doc_name = _first_str(req.operation_attrs, "document-name", rec.job_name)
            rec.documents.append(
                _SubmittedDocument(
                    document_number=1,
                    document_name=doc_name,
                    content_type=doc_fmt,
                    data=req.document_data,
                )
            )
            rec.document_count = 1
            rec.closed = True
            self._enqueue_job_locked(rec)
            group = self._job_attrs_group(rec)
        return encode_ipp_response(
            version=ver,
            status_code=IppStatus.SUCCESSFUL_OK,
            request_id=req.request_id,
            status_message="successful-ok",
            groups=[group],
        )

    def _handle_create_job(self, req: IppRequest, ver: tuple[int, int]) -> bytes:
        err = self._validate_job_params(req)
        if err is not None:
            return encode_ipp_response(
                version=ver, status_code=err[0], request_id=req.request_id, status_message=err[1]
            )
        with self._state_cv:
            if self._offline or self.state.status == PrinterStatus.OFFLINE:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.SERVER_ERROR_NOT_ACCEPTING_JOBS,
                    request_id=req.request_id,
                    status_message="Printer is offline and not accepting jobs",
                )
            if (
                self.state.status == PrinterStatus.BUFFER_FULL
                or self._busy_override
                or self._queued_job_count_locked() >= self.config.max_queued_jobs
            ):
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.SERVER_ERROR_BUSY,
                    request_id=req.request_id,
                    status_message="Printer busy or print queue full",
                )
            rec = self._create_job_record_locked(req)
            group = self._job_attrs_group(rec)
        return encode_ipp_response(
            version=ver,
            status_code=IppStatus.SUCCESSFUL_OK,
            request_id=req.request_id,
            status_message="successful-ok",
            groups=[group],
        )

    def _handle_send_document(self, req: IppRequest, ver: tuple[int, int]) -> bytes:
        job_id = _first_int(req.operation_attrs, "job-id", -1)
        last_doc = _first_bool(req.operation_attrs, "last-document", False)
        doc_fmt = _first_str(req.operation_attrs, "document-format", "application/pdf")
        if not req.document_data and not last_doc:
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.CLIENT_ERROR_BAD_REQUEST,
                request_id=req.request_id,
                status_message="Send-Document with empty data requires last-document=true",
            )
        if req.document_data and doc_fmt not in _SUPPORTED_DOC_FORMATS:
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.CLIENT_ERROR_DOCUMENT_FORMAT_NOT_SUPPORTED,
                request_id=req.request_id,
                status_message=f"Unsupported document-format: {doc_fmt}",
            )

        with self._state_cv:
            rec = self._jobs.get(job_id)
            if rec is None:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.CLIENT_ERROR_NOT_FOUND,
                    request_id=req.request_id,
                    status_message=f"Job {job_id} not found",
                )
            if rec.closed or rec.state in _TERMINAL_JOB_STATES:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.CLIENT_ERROR_NOT_POSSIBLE,
                    request_id=req.request_id,
                    status_message=(
                        f"Job {job_id} cannot accept more documents (state={rec.state.name})"
                    ),
                )
            if len(rec.documents) >= self.config.max_documents_per_job:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.CLIENT_ERROR_NOT_POSSIBLE,
                    request_id=req.request_id,
                    status_message=(
                        f"Job {job_id} exceeded max_documents_per_job "
                        f"({self.config.max_documents_per_job})"
                    ),
                )
            total_bytes = sum(len(d.data) for d in rec.documents) + len(req.document_data)
            if total_bytes > self.config.limits.max_job_bytes:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.CLIENT_ERROR_REQUEST_ENTITY_TOO_LARGE,
                    request_id=req.request_id,
                    status_message="Cumulative multi-document job size exceeds max_job_bytes",
                )

            if req.document_data:
                doc_num = rec.document_count + 1
                doc_name = _first_str(
                    req.operation_attrs, "document-name", f"{rec.job_name}-doc-{doc_num}"
                )
                rec.documents.append(
                    _SubmittedDocument(
                        document_number=doc_num,
                        document_name=doc_name,
                        content_type=doc_fmt,
                        data=req.document_data,
                    )
                )
                rec.document_count = doc_num

            if last_doc:
                rec.closed = True
                if rec.documents:
                    self._enqueue_job_locked(rec)
                else:
                    rec.state = IppJobState.COMPLETED
                    rec.state_reasons = ["job-completed-successfully"]
                    rec.completed_at_s = self._uptime_seconds()
            else:
                rec.state = IppJobState.PENDING_HELD
                rec.state_reasons = ["job-incoming"]

            group = self._job_attrs_group(rec)
        return encode_ipp_response(
            version=ver,
            status_code=IppStatus.SUCCESSFUL_OK,
            request_id=req.request_id,
            status_message="successful-ok",
            groups=[group],
        )

    def _handle_close_job(self, req: IppRequest, ver: tuple[int, int]) -> bytes:
        job_id = _first_int(req.operation_attrs, "job-id", -1)
        with self._state_cv:
            rec = self._jobs.get(job_id)
            if rec is None:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.CLIENT_ERROR_NOT_FOUND,
                    request_id=req.request_id,
                    status_message=f"Job {job_id} not found",
                )
            if rec.closed or rec.state in _TERMINAL_JOB_STATES:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.CLIENT_ERROR_NOT_POSSIBLE,
                    request_id=req.request_id,
                    status_message=f"Job {job_id} is already closed or terminal",
                )
            rec.closed = True
            if rec.documents:
                self._enqueue_job_locked(rec)
            else:
                rec.state = IppJobState.COMPLETED
                rec.state_reasons = ["job-completed-successfully"]
                rec.completed_at_s = self._uptime_seconds()
            group = self._job_attrs_group(rec)
        return encode_ipp_response(
            version=ver,
            status_code=IppStatus.SUCCESSFUL_OK,
            request_id=req.request_id,
            status_message="successful-ok",
            groups=[group],
        )

    def _handle_cancel_job(self, req: IppRequest, ver: tuple[int, int]) -> bytes:
        job_id = _first_int(req.operation_attrs, "job-id", -1)
        with self._state_cv:
            rec = self._jobs.get(job_id)
            if rec is None:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.CLIENT_ERROR_NOT_FOUND,
                    request_id=req.request_id,
                    status_message=f"Job {job_id} not found",
                )
            if rec.state in _TERMINAL_JOB_STATES:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.CLIENT_ERROR_NOT_POSSIBLE,
                    request_id=req.request_id,
                    status_message=f"Job {job_id} is already in terminal state {rec.state.name}",
                )
            rec.cancel_event.set()
            rec.closed = True
            if job_id in self._queue:
                self._queue.remove(job_id)
            rec.state = IppJobState.CANCELED
            rec.state_reasons = ["job-canceled-by-user"]
            rec.completed_at_s = self._uptime_seconds()
            rec.documents.clear()
            self._state_cv.notify_all()
            group = self._job_attrs_group(rec)
        return encode_ipp_response(
            version=ver,
            status_code=IppStatus.SUCCESSFUL_OK,
            request_id=req.request_id,
            status_message="successful-ok",
            groups=[group],
        )

    def _handle_get_job_attributes(self, req: IppRequest, ver: tuple[int, int]) -> bytes:
        job_id = _first_int(req.operation_attrs, "job-id", -1)
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is None:
                return encode_ipp_response(
                    version=ver,
                    status_code=IppStatus.CLIENT_ERROR_NOT_FOUND,
                    request_id=req.request_id,
                    status_message=f"Job {job_id} not found",
                )
            group = self._job_attrs_group(rec)
        return encode_ipp_response(
            version=ver,
            status_code=IppStatus.SUCCESSFUL_OK,
            request_id=req.request_id,
            status_message="successful-ok",
            groups=[group],
        )

    def _handle_get_jobs(self, req: IppRequest, ver: tuple[int, int]) -> bytes:
        which = _first_str(req.operation_attrs, "which-jobs", "not-completed").lower()
        if which not in _VALID_WHICH_JOBS:
            return encode_ipp_response(
                version=ver,
                status_code=IppStatus.CLIENT_ERROR_ATTRIBUTES_OR_VALUES_NOT_SUPPORTED,
                request_id=req.request_id,
                status_message=f"Unsupported which-jobs value: {which}",
            )
        limit = _first_int(req.operation_attrs, "limit", 0)
        groups: list[tuple[int, list[tuple[int, str, Any]]]] = []
        with self._lock:
            for rec in self._jobs.values():
                if which == "not-completed" and rec.state in _TERMINAL_JOB_STATES:
                    continue
                if which == "completed" and rec.state not in _TERMINAL_JOB_STATES:
                    continue
                if which == "canceled" and rec.state != IppJobState.CANCELED:
                    continue
                if which == "aborted" and rec.state != IppJobState.ABORTED:
                    continue
                if which == "pending" and rec.state != IppJobState.PENDING:
                    continue
                if which == "pending-held" and rec.state != IppJobState.PENDING_HELD:
                    continue
                if which == "processing" and rec.state != IppJobState.PROCESSING:
                    continue
                if which == "processing-stopped" and rec.state != IppJobState.PROCESSING_STOPPED:
                    continue
                groups.append(self._job_attrs_group(rec))
                if limit > 0 and len(groups) >= limit:
                    break
        return encode_ipp_response(
            version=ver,
            status_code=IppStatus.SUCCESSFUL_OK,
            request_id=req.request_id,
            status_message="successful-ok",
            groups=groups,
        )

    def _create_job_record_locked(self, req: IppRequest) -> IppJobRecord:
        jid = self._next_job_id
        self._next_job_id += 1
        media_req = self._extract_requested_media(req.job_attrs)
        media_kw = self._resolve_media_keyword(media_req) or self._default_media_kw
        orient_vals = req.job_attrs.get("orientation-requested")
        orientation = _parse_orientation(orient_vals[0] if orient_vals else None)
        color_mode = _parse_color_mode(
            _first_str(req.job_attrs, "print-color-mode", "auto"),
            color_supported=self.config.color_supported,
        )
        copies = max(
            1,
            min(_first_int(req.job_attrs, "copies", 1), self.config.limits.max_copies_per_job),
        )
        rec = IppJobRecord(
            job_id=jid,
            job_name=_first_str(req.operation_attrs, "job-name", f"ipp-job-{jid}"),
            originating_user=_first_str(req.operation_attrs, "requesting-user-name", "anonymous"),
            media_keyword=media_kw,
            orientation=orientation,
            color_mode=color_mode,
            copies=copies,
            dpi=self._resolve_dpi(req.job_attrs),
            state=IppJobState.PENDING_HELD,
            state_reasons=["job-data-insufficient"],
            created_at_s=self._uptime_seconds(),
        )
        self._jobs[jid] = rec
        self._prune_old_terminal_jobs_locked()
        return rec

    def _enqueue_job_locked(self, rec: IppJobRecord) -> None:
        if self.state.status in BLOCKING_PRINTER_STATUSES:
            rec.state = IppJobState.PROCESSING_STOPPED
            rec.state_reasons = ["printer-stopped"]
        else:
            rec.state = IppJobState.PENDING
            rec.state_reasons = ["none"]
        self._queue.append(rec.job_id)
        self.state.jobs_received += 1
        self._state_cv.notify_all()

    # ------------------------------------------------------------------
    # Background Rendering & Fault/Cancel Worker
    # ------------------------------------------------------------------

    def _worker_loop(self) -> None:
        while True:
            with self._state_cv:
                while not self._stop_event.is_set():
                    if not self._queue:
                        self._state_cv.wait(timeout=0.1)
                        continue
                    if (
                        self.state.status in BLOCKING_PRINTER_STATUSES
                        and not self.config.abort_jobs_on_fault
                    ):
                        for qid in self._queue:
                            qrec = self._jobs.get(qid)
                            if qrec is not None and qrec.state == IppJobState.PENDING:
                                qrec.state = IppJobState.PROCESSING_STOPPED
                                qrec.state_reasons = ["printer-stopped"]
                        self._state_cv.wait(timeout=0.1)
                        continue
                    break
                if self._stop_event.is_set():
                    return
                jid = self._queue.pop(0)
                rec = self._jobs.get(jid)
                if rec is None or rec.cancel_event.is_set() or rec.state in _TERMINAL_JOB_STATES:
                    continue
                fault_status = (
                    self.state.status
                    if (
                        self.config.abort_jobs_on_fault
                        and self.state.status in BLOCKING_PRINTER_STATUSES
                    )
                    else None
                )
                self._active_job_id = jid
                rec.state = IppJobState.PROCESSING
                rec.state_reasons = ["job-printing"]
                rec.processing_at_s = self._uptime_seconds()
                delay_s = self._processing_delay

            try:
                self._process_job_record(rec, delay_s=delay_s, fault_status=fault_status)
            finally:
                with self._state_cv:
                    if self._active_job_id == jid:
                        self._active_job_id = None
                    self._state_cv.notify_all()

    def _process_job_record(
        self,
        rec: IppJobRecord,
        *,
        delay_s: float,
        fault_status: PrinterStatus | None,
    ) -> None:
        with self._lock:
            docs_snapshot = list(rec.documents)

        media = MediaConfig.from_pwg_media_keyword(rec.media_keyword, dpi=rec.dpi)
        store_job_id = f"{self.config.device_id}-ipp-{rec.job_id}"

        if fault_status is not None:
            raw_joined = b"".join(d.data for d in docs_snapshot)
            job = PrintJob(
                job_id=store_job_id,
                device_id=self.config.device_id,
                language="ipp",
                backend_name="virtrig_ipp_server",
                media=media,
                raw_bytes=raw_joined,
                completeness=RenderCompleteness.FAILED,
                printer_status_at_ingest=fault_status,
                copies=rec.copies,
                diagnostics=[
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="PRINTER_FAULT",
                        command=_STATUS_TO_IPP_REASON.get(fault_status, "other-error"),
                        message=f"Job aborted due to simulated printer fault: {fault_status.value}",
                    )
                ],
            )
            with self._lock:
                self.store.add(job)
                self.state.jobs_failed += 1
                self.state.last_error = job.diagnostics[-1].message
                rec.store_job_id = store_job_id
                rec.state = IppJobState.ABORTED
                rec.state_reasons = ["aborted-by-system"]
                rec.completed_at_s = self._uptime_seconds()
                rec.documents.clear()
            if self._on_job_finished is not None:
                with contextlib.suppress(Exception):
                    self._on_job_finished(job)
            return

        if delay_s > 0.0 and rec.cancel_event.wait(timeout=delay_s):
            return

        if rec.cancel_event.is_set():
            return

        combined_pages: list[RenderedPage] = []
        combined_diags: list[RenderDiagnostic] = []
        combined_raw = bytearray()
        total_duration_ms = 0.0
        any_failed = False
        any_partial = False
        backend_used = "virtrig_ipp_server"
        total_pixels = 0

        for doc in docs_snapshot:
            if not self._wait_if_faulted_during_processing(rec):
                return
            if rec.cancel_event.is_set():
                return
            remaining_pages = self.config.limits.max_pages_per_job - len(combined_pages)
            if remaining_pages <= 0:
                any_partial = True
                combined_diags.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="PAGE_LIMIT_EXCEEDED",
                        message=(
                            f"Document #{doc.document_number} ({doc.document_name!r}) truncated at "
                            f"max_pages_per_job={self.config.limits.max_pages_per_job}."
                        ),
                    )
                )
                break

            doc_limits = self.config.limits.model_copy(
                update={"max_pages_per_job": remaining_pages}
            )
            opts = DocumentRenderOptions(
                media=media,
                dpi=rec.dpi,
                orientation=rec.orientation,
                color_mode=rec.color_mode,
                copies=rec.copies,
                job_name=doc.document_name,
                isolate_process=self.config.isolate_render_process,
            )
            doc_job = render_document_bytes(
                doc.data,
                doc.content_type,
                device_id=self.config.device_id,
                job_id=f"{store_job_id}-d{doc.document_number}",
                limits=doc_limits,
                options=opts,
                cancel_event=rec.cancel_event,
            )
            if rec.cancel_event.is_set():
                return

            backend_used = doc_job.backend_name
            total_duration_ms += doc_job.render_duration_ms
            combined_raw.extend(doc.data)
            combined_diags.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.INFO,
                    code="IPP_DOCUMENT_METADATA",
                    command=doc.content_type,
                    message=(
                        f"document_number={doc.document_number} "
                        f"document_name={doc.document_name!r} "
                        f"pages={doc_job.page_count} completeness={doc_job.completeness.value}"
                    ),
                )
            )
            combined_diags.extend(doc_job.diagnostics)
            if doc_job.completeness == RenderCompleteness.FAILED:
                any_failed = True
            elif doc_job.completeness == RenderCompleteness.PARTIAL:
                any_partial = True

            for pg in doc_job.pages:
                total_pixels += pg.width_px * pg.height_px
                if total_pixels > self.config.limits.max_total_pixels_per_job:
                    any_partial = True
                    combined_diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="MAX_TOTAL_PIXELS_EXCEEDED",
                            message=(
                                f"Cumulative pixels ({total_pixels}) exceeded "
                                "max_total_pixels_per_job "
                                f"({self.config.limits.max_total_pixels_per_job})."
                            ),
                        )
                    )
                    break
                combined_pages.append(
                    RenderedPage(
                        page_index=len(combined_pages),
                        width_px=pg.width_px,
                        height_px=pg.height_px,
                        dpi=pg.dpi,
                        width_mm=pg.width_mm,
                        height_mm=pg.height_mm,
                        png_bytes=pg.png_bytes,
                        pdf_bytes=pg.pdf_bytes,
                        svg_text=pg.svg_text,
                        clipped=pg.clipped,
                        extracted_texts=pg.extracted_texts,
                        element_boxes=pg.element_boxes,
                        cut_performed=pg.cut_performed,
                    )
                )

        if rec.cancel_event.is_set():
            return

        if not combined_pages and any_failed:
            completeness = RenderCompleteness.FAILED
        elif any_failed or any_partial:
            completeness = RenderCompleteness.PARTIAL
        else:
            completeness = RenderCompleteness.COMPLETE

        final_job = PrintJob(
            job_id=store_job_id,
            device_id=self.config.device_id,
            language="ipp",
            backend_name=backend_used,
            media=media,
            raw_bytes=bytes(combined_raw),
            completeness=completeness,
            printer_status_at_ingest=PrinterStatus.READY,
            copies=rec.copies,
            pages=combined_pages,
            diagnostics=combined_diags,
            render_duration_ms=total_duration_ms,
        )

        if (
            self._on_job_rendered is not None
            and not rec.cancel_event.is_set()
            and rec.state != IppJobState.CANCELED
        ):
            with contextlib.suppress(Exception):
                self._on_job_rendered(final_job)

        with self._lock:
            if rec.cancel_event.is_set() or rec.state == IppJobState.CANCELED:
                return
            self.store.add(final_job)
            rec.store_job_id = store_job_id
            rec.impressions_completed = len(combined_pages) * rec.copies
            rec.completed_at_s = self._uptime_seconds()
            rec.documents.clear()
            if completeness == RenderCompleteness.FAILED:
                self.state.jobs_failed += 1
                self.state.last_error = (
                    combined_diags[-1].message if combined_diags else "IPP job failed"
                )
                rec.state = IppJobState.ABORTED
                rec.state_reasons = ["aborted-by-system"]
            else:
                self.state.jobs_rendered += 1
                self.state.pages_printed += len(combined_pages) * rec.copies
                rec.state = IppJobState.COMPLETED
                rec.state_reasons = ["job-completed-successfully"]
        if self._on_job_finished is not None:
            with contextlib.suppress(Exception):
                self._on_job_finished(final_job)

    def _wait_if_faulted_during_processing(self, rec: IppJobRecord) -> bool:
        """Pause active job cleanly if a blocking fault is injected mid-processing."""
        with self._state_cv:
            while (
                not self._stop_event.is_set()
                and not rec.cancel_event.is_set()
                and self.state.status in BLOCKING_PRINTER_STATUSES
                and self.state.status != PrinterStatus.BUFFER_FULL
            ):
                if self.config.abort_jobs_on_fault:
                    rec.state = IppJobState.ABORTED
                    rec.state_reasons = ["aborted-by-system"]
                    rec.completed_at_s = self._uptime_seconds()
                    rec.documents.clear()
                    self.state.jobs_failed += 1
                    self.state.last_error = f"Job aborted mid-processing: {self.state.status.value}"
                    return False
                rec.state = IppJobState.PROCESSING_STOPPED
                rec.state_reasons = ["printer-stopped"]
                self._state_cv.wait(timeout=0.1)
            if self._stop_event.is_set() or rec.cancel_event.is_set():
                return False
            if rec.state == IppJobState.PROCESSING_STOPPED:
                rec.state = IppJobState.PROCESSING
                rec.state_reasons = ["job-printing"]
            return True
