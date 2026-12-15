"""Standard JSON Lines (.jsonl) simulated-device traffic recording, redaction, and bounded replay.

Uses only the Python standard library (``json``, ``re``, ``pathlib``) to record
structured communication traces from VirtRig's ``EventBus`` (traffic between
clients and VirtRig **simulated** devices), apply configured pattern/byte
redaction before writing to disk, and replay bounded request/response exchanges.

Scope & honest engineering boundaries (see ``docs/TRAFFIC_RECORDING_AND_REPLAY.md``):
- **Simulated-device recording vs. physical-device proxy:** ``TrafficRecorder``
  records traffic observed on VirtRig virtual devices via ``EventBus``. It is
  NOT a transparent MITM TCP proxy for capturing traffic from physical hardware
  devices; use dedicated capture tools (e.g., ``tshark``/``tcpdump``,
  ``mitmproxy``, ``socat``) to capture physical-device sessions.
- **Redaction boundaries:** ``RedactionRule`` applies configured regex patterns
  and exact hex byte masks to recorded frame payloads (both ``hex`` and
  ``preview``) and string values inside recorded event ``data`` payloads. It is
  best-effort for the configured rules and cannot detect secrets split across
  frame boundaries, encoded/compressed/encrypted payloads, or unmatched formats.
- **Replay boundaries:** ``ReplayProtocolAdapter`` reproduces recorded
  request/response pairs; it does NOT synthesize general stateful device
  behavior, dynamic authentication nonces, TLS sessions, or rolling checksums
  beyond optional Modbus TCP MBAP Transaction ID echoing.
"""

from __future__ import annotations

import collections.abc
import contextlib
import json
import logging
import re
import tempfile
from collections import defaultdict, deque
from collections.abc import Callable, Sequence, Set
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import TracebackType
from typing import IO, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from virtrig._cleanup import preserve_error
from virtrig.config import FramingConfig
from virtrig.events import Event, EventBus
from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext
from virtrig.transport.socketcan import (
    CAN_EFF_MASK,
    CAN_ERR_FLAG,
    CANFD_BRS,
    CANFD_ESI,
    CanFrame,
    encode_can_frame,
)

TRACE_SCHEMA_VERSION = "1.0"
DEFAULT_MAX_RECORDS = 100_000
DEFAULT_MAX_FILE_BYTES = 50 * 1024 * 1024  # 50 MiB
DEFAULT_MAX_FRAME_BYTES = 65_536
DEFAULT_MAX_REPLAY_PAIRS = 100_000
DEFAULT_MAX_PENDING_REQUESTS = 10_000

_LOGGER = logging.getLogger("virtrig.recording")

DEFAULT_RECORDED_EVENTS: frozenset[str] = frozenset(
    {
        "connection.opened",
        "connection.closed",
        "frame.received",
        "frame.sent",
        "frame.dropped",
        "fault.triggered",
        "state.changed",
    }
)


class RedactionRule(BaseModel):
    """Redacts configured text (regex) or binary (hex) sequences from recorded traces."""

    model_config = ConfigDict(extra="forbid")

    pattern: str | None = None
    replacement: str = "[REDACTED]"
    hex_pattern: str | None = None
    replacement_hex: str | None = None

    @model_validator(mode="after")
    def _validate_rule(self) -> RedactionRule:
        if self.pattern is None and self.hex_pattern is None:
            raise ValueError("RedactionRule requires at least one of 'pattern' or 'hex_pattern'")
        if self.pattern is not None:
            try:
                re.compile(self.pattern)
            except re.error as exc:
                raise ValueError(f"Invalid redaction regex {self.pattern!r}: {exc}") from exc
        if self.hex_pattern is not None:
            try:
                target = bytes.fromhex(self.hex_pattern)
            except ValueError as exc:
                raise ValueError(f"Invalid hex_pattern: {exc}") from exc
            if not target:
                raise ValueError("hex_pattern must decode to at least 1 byte")
        if self.replacement_hex is not None:
            try:
                bytes.fromhex(self.replacement_hex)
            except ValueError as exc:
                raise ValueError(f"Invalid replacement_hex: {exc}") from exc
        return self

    def apply(self, raw: bytes, *, preserve_length: bool = False) -> tuple[bytes, bool]:
        """Return (redacted_bytes, changed). Fixed-size frames mask regex spans with zeros."""
        changed = False
        current = raw

        if self.hex_pattern is not None:
            target = bytes.fromhex(self.hex_pattern)
            repl = (
                bytes.fromhex(self.replacement_hex)
                if self.replacement_hex is not None
                else b"\x00" * len(target)
            )
            if preserve_length and len(repl) != len(target):
                raise ValueError("replacement_hex must have the same byte length as hex_pattern")
            if target in current:
                current = current.replace(target, repl)
                changed = True

        if self.pattern is not None:
            pat_bytes = self.pattern.encode("utf-8")
            if preserve_length:
                replaced, count = re.subn(pat_bytes, lambda m: bytes(len(m[0])), current)
            else:
                replaced, count = re.subn(pat_bytes, self.replacement.encode("utf-8"), current)
            if count > 0:
                current = replaced
                changed = True

        return current, changed

    def apply_text(self, text: str) -> tuple[str, bool]:
        """Apply regex text redaction to a string value (used for non-frame event metadata)."""
        if self.pattern is None:
            return text, False
        replaced, count = re.subn(self.pattern, self.replacement, text)
        return replaced, count > 0


def _ascii_preview(payload: bytes, max_bytes: int = 128) -> str:
    sample = payload[:max_bytes]
    return "".join(chr(b) if 32 <= b < 127 else "." for b in sample)


def _redact_structured_data(
    value: Any,
    rules: Sequence[RedactionRule],
) -> tuple[Any, bool]:
    """Recursively apply text ``RedactionRule`` patterns to strings in event data."""
    if not rules:
        return value, False
    if isinstance(value, str):
        current = value
        changed = False
        for rule in rules:
            current, did_change = rule.apply_text(current)
            if did_change:
                changed = True
        return current, changed
    if isinstance(value, dict):
        out_dict: dict[Any, Any] = {}
        changed = False
        for k, v in value.items():
            rk, ck = _redact_structured_data(k, rules) if isinstance(k, str) else (k, False)
            rv, cv = _redact_structured_data(v, rules)
            out_dict[rk] = rv
            if ck or cv:
                changed = True
        return out_dict, changed
    if isinstance(value, list):
        out_list: list[Any] = []
        changed = False
        for item in value:
            ri, ci = _redact_structured_data(item, rules)
            out_list.append(ri)
            if ci:
                changed = True
        return out_list, changed
    return value, False


class TrafficRecorder:
    """Subscribes to ``EventBus`` and writes bounded JSON Lines (``.jsonl``) traces.

    Records simulated-device traffic emitted by VirtRig virtual devices (not a
    physical-device MITM TCP proxy). Enforces ``max_records``, ``max_file_bytes``,
    and ``max_frame_bytes`` to prevent unbounded disk growth under load.
    """

    def __init__(
        self,
        event_bus: EventBus,
        output_path: str | Path,
        *,
        device_ids: Sequence[str] | None = None,
        events: Sequence[str] | None = None,
        redaction_rules: Sequence[RedactionRule] = (),
        max_records: int | None = DEFAULT_MAX_RECORDS,
        max_file_bytes: int | None = DEFAULT_MAX_FILE_BYTES,
        max_frame_bytes: int = DEFAULT_MAX_FRAME_BYTES,
    ) -> None:
        if max_records is not None and max_records < 1:
            raise ValueError("max_records must be >= 1 or None")
        if max_file_bytes is not None and max_file_bytes < 1:
            raise ValueError("max_file_bytes must be >= 1 or None")
        if max_frame_bytes < 1:
            raise ValueError("max_frame_bytes must be >= 1")

        self._event_bus = event_bus
        self._output_path = Path(output_path)
        self._device_filter: set[str] | None = set(device_ids) if device_ids is not None else None
        self._event_filter: frozenset[str] = (
            frozenset(events) if events is not None else DEFAULT_RECORDED_EVENTS
        )
        self._redaction_rules = list(redaction_rules)
        self._max_records = max_records
        self._max_file_bytes = max_file_bytes
        self._max_frame_bytes = max_frame_bytes

        self._file: IO[str] | None = None
        self._unsubscribe: Callable[[], None] | None = None
        self._reset_counts()

    def _reset_counts(self) -> None:
        self._first_ts: float | None = None
        self._seq = 0
        self._bytes_written = 0
        self._redacted_count = 0
        self._dropped_count = 0
        self._limit_reached = False

    @property
    def output_path(self) -> Path:
        return self._output_path

    @property
    def record_count(self) -> int:
        return self._seq

    @property
    def bytes_written(self) -> int:
        return self._bytes_written

    @property
    def redacted_count(self) -> int:
        return self._redacted_count

    @property
    def dropped_count(self) -> int:
        return self._dropped_count

    @property
    def limit_reached(self) -> bool:
        return self._limit_reached

    def start(self) -> TrafficRecorder:
        if self._unsubscribe is not None:
            return self
        self._output_path.parent.mkdir(parents=True, exist_ok=True)
        self._file = self._output_path.open("w", encoding="utf-8")
        try:
            self._unsubscribe = self._event_bus.subscribe(self._on_event, on_close=self.close)
        except BaseException as exc:
            with preserve_error(exc):
                self.close()
            raise
        self._reset_counts()
        return self

    def close(self) -> None:
        unsubscribe, self._unsubscribe = self._unsubscribe, None
        handle, self._file = self._file, None
        with contextlib.ExitStack() as cleanup:
            if handle is not None:
                cleanup.callback(handle.close)
            if unsubscribe is not None:
                unsubscribe()
            if handle is not None:
                handle.flush()

    def __enter__(self) -> TrafficRecorder:
        return self.start()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        with preserve_error(exc):
            self.close()

    def _on_event(self, event: Event) -> None:
        if self._file is None:
            return
        if event.kind not in self._event_filter:
            return
        if self._device_filter is not None and event.device_id not in self._device_filter:
            return

        if self._limit_reached or (
            self._max_records is not None and self._seq >= self._max_records
        ):
            if not self._limit_reached:
                self._limit_reached = True
                _LOGGER.warning(
                    "TrafficRecorder reached max_records (%s) for %s; dropping further events",
                    self._max_records,
                    self._output_path,
                )
            self._dropped_count += 1
            return

        if self._first_ts is None:
            self._first_ts = event.timestamp
        relative_ms = round((event.timestamp - self._first_ts) * 1000.0, 3)
        next_seq = self._seq + 1

        record: dict[str, Any] = {
            "schema_version": TRACE_SCHEMA_VERSION,
            "seq": next_seq,
            "relative_ms": relative_ms,
            "kind": event.kind,
            "device_id": event.device_id,
            "connection_id": event.connection_id,
        }

        redacted = False
        if event.kind in ("frame.received", "frame.sent"):
            raw_hex = event.data.get("payload_hex") or event.data.get("hex") or ""
            raw_bytes = bytes.fromhex(raw_hex) if isinstance(raw_hex, str) and raw_hex else b""
            frame_truncated = len(raw_bytes) > self._max_frame_bytes
            if frame_truncated:
                raw_bytes = raw_bytes[: self._max_frame_bytes]
            for rule in self._redaction_rules:
                raw_bytes, did_change = rule.apply(raw_bytes)
                if did_change:
                    redacted = True
            record["bytes"] = len(raw_bytes)
            record["hex"] = raw_bytes.hex()
            record["preview"] = _ascii_preview(raw_bytes)
            record["redacted"] = redacted
            if frame_truncated:
                record["frame_truncated"] = True
            if "request_number" in event.data:
                record["request_number"] = event.data["request_number"]
            extra_meta = {
                k: v
                for k, v in event.data.items()
                if k
                not in {"bytes", "hex", "payload_hex", "preview", "truncated", "request_number"}
            }
            if extra_meta:
                redacted_meta, meta_changed = _redact_structured_data(
                    extra_meta, self._redaction_rules
                )
                if meta_changed:
                    redacted = True
                    record["redacted"] = True
                record["metadata"] = redacted_meta
        else:
            redacted_data, data_changed = _redact_structured_data(event.data, self._redaction_rules)
            if data_changed:
                redacted = True
            record["redacted"] = redacted
            record["data"] = redacted_data

        line = json.dumps(record, default=str) + "\n"
        line_bytes = len(line.encode("utf-8"))
        if (
            self._max_file_bytes is not None
            and self._bytes_written + line_bytes > self._max_file_bytes
        ):
            self._limit_reached = True
            self._dropped_count += 1
            _LOGGER.warning(
                "TrafficRecorder reached max_file_bytes (%s) for %s; dropping further events",
                self._max_file_bytes,
                self._output_path,
            )
            return

        self._seq = next_seq
        if redacted:
            self._redacted_count += 1
        self._file.write(line)
        self._file.flush()
        self._bytes_written += line_bytes


def load_replay_pairs(
    trace_path: str | Path,
    *,
    device_id: str | None = None,
    max_trace_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_pairs: int = DEFAULT_MAX_REPLAY_PAIRS,
    max_pending_requests: int = DEFAULT_MAX_PENDING_REQUESTS,
) -> list[tuple[bytes, bytes]]:
    """Extract ordered ``(request_bytes, response_bytes)`` pairs from a JSONL trace file.

    Enforces ``max_trace_bytes``, ``max_pairs``, and ``max_pending_requests`` to
    bound memory consumption when loading untrusted or large trace files.
    """
    path = Path(trace_path)
    file_size = path.stat().st_size
    if file_size > max_trace_bytes:
        raise ValueError(
            f"Trace file {path} size ({file_size} bytes) exceeds max_trace_bytes "
            f"({max_trace_bytes} bytes)"
        )

    pending_by_key: dict[tuple[str | None, str | None, int | None], bytes] = {}
    pending_by_conn: dict[tuple[str | None, str | None], deque[bytes]] = defaultdict(deque)
    pairs: list[tuple[bytes, bytes]] = []

    with path.open("r", encoding="utf-8") as fh:
        for line_no, raw_line in enumerate(fh, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in trace {path} line {line_no}: {exc}") from exc

            ev_dev = entry.get("device_id")
            if device_id is not None and ev_dev != device_id:
                continue

            kind = entry.get("kind")
            conn_id = entry.get("connection_id")
            req_num = entry.get("request_number")
            hex_data = entry.get("hex", "")
            payload = bytes.fromhex(hex_data) if isinstance(hex_data, str) and hex_data else b""

            if kind == "frame.received":
                pending_total = len(pending_by_key) + sum(len(q) for q in pending_by_conn.values())
                if pending_total >= max_pending_requests:
                    raise ValueError(
                        f"Trace {path} exceeds max_pending_requests ({max_pending_requests}) "
                        f"unmatched frames at line {line_no}"
                    )
                if req_num is not None:
                    pending_by_key[(ev_dev, conn_id, int(req_num))] = payload
                else:
                    pending_by_conn[(ev_dev, conn_id)].append(payload)
            elif kind == "frame.sent":
                meta = entry.get("metadata") or {}
                if meta.get("greeting") or meta.get("stream"):
                    continue
                req_bytes: bytes | None = None
                if req_num is not None:
                    req_bytes = pending_by_key.pop((ev_dev, conn_id, int(req_num)), None)
                if req_bytes is None and pending_by_conn[(ev_dev, conn_id)]:
                    req_bytes = pending_by_conn[(ev_dev, conn_id)].popleft()
                if req_bytes is not None:
                    if len(pairs) >= max_pairs:
                        raise ValueError(
                            f"Trace {path} exceeds max_pairs ({max_pairs}) at line {line_no}"
                        )
                    pairs.append((req_bytes, payload))

    return pairs


class ReplayPairConfig(BaseModel):
    """Inline hex request/response pair for deterministic replay without an external trace file."""

    model_config = ConfigDict(extra="forbid")

    request_hex: str
    response_hex: str

    @model_validator(mode="after")
    def _validate_hex(self) -> ReplayPairConfig:
        bytes.fromhex(self.request_hex)
        bytes.fromhex(self.response_hex)
        return self


class ReplayOptions(BaseModel):
    """Validated configuration options for ``ReplayProtocolAdapter``."""

    model_config = ConfigDict(extra="forbid")

    trace_path: str | None = None
    source_device_id: str | None = None
    pairs: list[ReplayPairConfig] = Field(default_factory=list)
    match_mode: Literal["exact_hex", "sequential"] = "exact_hex"
    cursor_scope: Literal["global", "per_connection"] = "global"
    loop: bool = True
    modbus_mbap_echo_tid: bool = False
    unmatched_response_hex: str | None = None
    max_trace_bytes: int = Field(default=DEFAULT_MAX_FILE_BYTES, ge=1)
    max_pairs: int = Field(default=DEFAULT_MAX_REPLAY_PAIRS, ge=1)

    @model_validator(mode="after")
    def _validate_source(self) -> ReplayOptions:
        if self.trace_path is None and not self.pairs:
            raise ValueError("ReplayOptions requires either 'trace_path' or non-empty 'pairs'")
        if self.unmatched_response_hex is not None:
            bytes.fromhex(self.unmatched_response_hex)
        return self


class ReplayProtocolAdapter(ProtocolAdapter):
    """Bounded protocol replay adapter executing recorded JSONL request/response exchanges.

    Responses emitted from recorded traces are already wire-encoded, so
    ``ReplayProtocolAdapter`` returns ``ProtocolResponse(payload=..., encode_frame=False)``.
    Configure matching ``framing`` on the replay ``DeviceConfig`` (e.g.,
    ``delimiter``, ``length_prefix``, ``modbus_mbap``, or ``modbus_rtu``) so
    fragmented TCP streams are reassembled identically to the recorded session.
    """

    protocol_name = "replay"

    def __init__(self, options: ReplayOptions | dict[str, Any]) -> None:
        if isinstance(options, ReplayOptions):
            self._options = options
        else:
            self._options = ReplayOptions.model_validate(options)

        pairs: list[tuple[bytes, bytes]] = []
        if self._options.trace_path is not None:
            pairs.extend(
                load_replay_pairs(
                    self._options.trace_path,
                    device_id=self._options.source_device_id,
                    max_trace_bytes=self._options.max_trace_bytes,
                    max_pairs=self._options.max_pairs,
                )
            )
        for inline in self._options.pairs:
            if len(pairs) >= self._options.max_pairs:
                raise ValueError(f"Replay pairs exceed max_pairs ({self._options.max_pairs})")
            pairs.append((bytes.fromhex(inline.request_hex), bytes.fromhex(inline.response_hex)))

        self._pairs: list[tuple[bytes, bytes]] = pairs
        self._global_seq_index = 0
        self._conn_seq_indices: dict[str, int] = {}
        self._exact_queues: dict[bytes, list[bytes]] = defaultdict(list)
        self._global_exact_cursors: dict[bytes, int] = defaultdict(int)
        self._conn_exact_cursors: dict[str, dict[bytes, int]] = {}
        for req, resp in self._pairs:
            key = self._normalize_key(req)
            self._exact_queues[key].append(resp)

        self._unmatched: bytes | None = (
            bytes.fromhex(self._options.unmatched_response_hex)
            if self._options.unmatched_response_hex is not None
            else None
        )

    @property
    def pair_count(self) -> int:
        return len(self._pairs)

    def default_framing(self) -> FramingConfig:
        if self._options.modbus_mbap_echo_tid:
            return FramingConfig(mode="modbus_mbap", max_frame_bytes=260)
        return FramingConfig(mode="raw")

    async def on_disconnect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> None:
        """Clean up per-connection replay cursors on disconnect to bound memory."""
        self._conn_seq_indices.pop(context.connection_id, None)
        self._conn_exact_cursors.pop(context.connection_id, None)

    def _normalize_key(self, frame: bytes) -> bytes:
        if self._options.modbus_mbap_echo_tid and len(frame) >= 8 and frame[2:4] == b"\x00\x00":
            return b"\x00\x00" + frame[2:]
        return frame

    def _adapt_response(self, request_frame: bytes, response_frame: bytes) -> bytes:
        if (
            self._options.modbus_mbap_echo_tid
            and len(request_frame) >= 8
            and len(response_frame) >= 8
            and request_frame[2:4] == b"\x00\x00"
            and response_frame[2:4] == b"\x00\x00"
        ):
            # Echo live client Transaction ID into bytes 0..1 of replayed MBAP response.
            return request_frame[0:2] + response_frame[2:]
        return response_frame

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        if not self._pairs:
            return ProtocolResponse(payload=self._unmatched, encode_frame=False)

        if self._options.match_mode == "sequential":
            if self._options.cursor_scope == "per_connection":
                seq_idx = self._conn_seq_indices.get(context.connection_id, 0)
            else:
                seq_idx = self._global_seq_index

            if seq_idx >= len(self._pairs):
                if not self._options.loop:
                    return ProtocolResponse(payload=self._unmatched, encode_frame=False)
                seq_idx = 0
            _, resp = self._pairs[seq_idx]
            next_idx = seq_idx + 1
            if self._options.cursor_scope == "per_connection":
                self._conn_seq_indices[context.connection_id] = next_idx
            else:
                self._global_seq_index = next_idx
            return ProtocolResponse(
                payload=self._adapt_response(frame, resp),
                encode_frame=False,
            )

        key = self._normalize_key(frame)
        candidates = self._exact_queues.get(key)
        if not candidates:
            return ProtocolResponse(payload=self._unmatched, encode_frame=False)

        if self._options.cursor_scope == "per_connection":
            cursors = self._conn_exact_cursors.setdefault(context.connection_id, defaultdict(int))
        else:
            cursors = self._global_exact_cursors

        idx = cursors[key]
        if idx >= len(candidates):
            if not self._options.loop:
                return ProtocolResponse(payload=self._unmatched, encode_frame=False)
            idx = len(candidates) - 1
        else:
            cursors[key] = idx + 1

        resp = candidates[idx]
        return ProtocolResponse(
            payload=self._adapt_response(frame, resp),
            encode_frame=False,
        )


@dataclass(frozen=True, slots=True)
class ImportTraceReport:
    """Summary returned after importing an external capture into VirtRig JSONL format."""

    output_path: Path
    records_written: int
    redacted_count: int
    skipped_packets: int


def _extract_tshark_field(layers: dict[str, Any], field: str, nested_section: str) -> str | None:
    """Extract a field from either ``tshark -T json -e ...`` or full ``tshark -T json`` layers."""
    raw = layers.get(field)
    if raw is None:
        sec = layers.get(nested_section)
        if isinstance(sec, dict):
            raw = sec.get(field)
    if isinstance(raw, list):
        return str(raw[0]) if raw else None
    if raw is not None:
        return str(raw)
    return None


@contextlib.contextmanager
def _staged_trace(destination: Path) -> collections.abc.Iterator[IO[str]]:
    """Commit only complete, closed files and never follow destination symlinks."""
    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        staged = Path(directory) / "trace.jsonl"
        with staged.open("w", encoding="utf-8") as handle:
            yield handle
        staged.chmod(0o600)
        staged.replace(destination)


def import_tshark_json(
    input_path: str | Path,
    output_path: str | Path,
    *,
    device_port: int,
    device_id: str = "imported-device",
    redaction_rules: Sequence[RedactionRule] = (),
    max_input_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_records: int = DEFAULT_MAX_RECORDS,
    max_frame_bytes: int = DEFAULT_MAX_FRAME_BYTES,
) -> ImportTraceReport:
    """Convert an authorized ``tshark -T json`` TCP capture into VirtRig's JSONL trace schema.

    Reuses Wireshark's ``tshark`` for packet capture rather than reinventing a TCP proxy.
    Only import captures collected with explicit authorization; never capture production
    or sensitive traffic without permission.

    Expected ``tshark`` command:
        ``tshark -r capture.pcap -Y "tcp.payload && tcp.port == <port>" -T json \
          -e frame.time_epoch -e tcp.stream -e tcp.srcport -e tcp.dstport -e tcp.payload``
    """
    if not (1 <= device_port <= 65535):
        raise ValueError(f"device_port must be in 1..65535 (got {device_port})")

    src_path = Path(input_path)
    size = src_path.stat().st_size
    if size > max_input_bytes:
        raise ValueError(
            f"Input capture {src_path} size ({size} bytes) exceeds max_input_bytes "
            f"({max_input_bytes} bytes)"
        )

    try:
        packets = json.loads(src_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in tshark capture {src_path}: {exc}") from exc

    if not isinstance(packets, list):
        raise ValueError("tshark JSON capture must be a top-level JSON array of packet objects")

    dst_path = Path(output_path)
    if dst_path.exists() and src_path.samefile(dst_path):
        raise ValueError("Input and output must be different files")
    dst_path.parent.mkdir(parents=True, exist_ok=True)

    first_epoch: float | None = None
    seq = 0
    redacted_count = 0
    skipped = 0
    stream_req_counters: dict[str, int] = defaultdict(int)
    stream_last_req: dict[str, int | None] = defaultdict(lambda: None)

    with _staged_trace(dst_path) as fh:
        for pkt in packets:
            if seq >= max_records:
                skipped += 1
                continue
            if not isinstance(pkt, dict):
                skipped += 1
                continue
            source = pkt.get("_source")
            layers = source.get("layers") if isinstance(source, dict) else pkt.get("layers")
            if not isinstance(layers, dict):
                skipped += 1
                continue

            payload_str = _extract_tshark_field(layers, "tcp.payload", "tcp")
            srcport_str = _extract_tshark_field(layers, "tcp.srcport", "tcp")
            dstport_str = _extract_tshark_field(layers, "tcp.dstport", "tcp")
            if not payload_str or not srcport_str or not dstport_str:
                skipped += 1
                continue

            try:
                src_port = int(srcport_str)
                dst_port = int(dstport_str)
                raw_bytes = bytes.fromhex(payload_str.replace(":", "").strip())
            except ValueError:
                skipped += 1
                continue

            if not raw_bytes:
                skipped += 1
                continue

            if dst_port == device_port:
                kind = "frame.received"
            elif src_port == device_port:
                kind = "frame.sent"
            else:
                skipped += 1
                continue

            stream_id = _extract_tshark_field(layers, "tcp.stream", "tcp") or "0"
            conn_id = f"{device_id}-stream-{stream_id}"

            epoch_str = _extract_tshark_field(layers, "frame.time_epoch", "frame")
            relative_ms = 0.0
            if epoch_str is not None:
                try:
                    epoch = float(epoch_str)
                    if first_epoch is None:
                        first_epoch = epoch
                    relative_ms = round(max(0.0, (epoch - first_epoch) * 1000.0), 3)
                except ValueError:
                    relative_ms = 0.0

            frame_truncated = len(raw_bytes) > max_frame_bytes
            if frame_truncated:
                raw_bytes = raw_bytes[:max_frame_bytes]

            redacted = False
            for rule in redaction_rules:
                raw_bytes, did_change = rule.apply(raw_bytes)
                if did_change:
                    redacted = True
            if redacted:
                redacted_count += 1

            seq += 1
            record: dict[str, Any] = {
                "schema_version": TRACE_SCHEMA_VERSION,
                "seq": seq,
                "relative_ms": relative_ms,
                "kind": kind,
                "device_id": device_id,
                "connection_id": conn_id,
                "bytes": len(raw_bytes),
                "hex": raw_bytes.hex(),
                "preview": _ascii_preview(raw_bytes),
                "redacted": redacted,
            }
            if frame_truncated:
                record["frame_truncated"] = True

            if kind == "frame.received":
                stream_req_counters[conn_id] += 1
                req_num = stream_req_counters[conn_id]
                stream_last_req[conn_id] = req_num
                record["request_number"] = req_num
            else:
                last_req = stream_last_req.get(conn_id)
                if last_req is not None:
                    record["request_number"] = last_req
                    stream_last_req[conn_id] = None

            fh.write(json.dumps(record) + "\n")

    return ImportTraceReport(
        output_path=dst_path,
        records_written=seq,
        redacted_count=redacted_count,
        skipped_packets=skipped,
    )


_CANDUMP_LINE = re.compile(
    rb"\(([0-9]{1,19})\.([0-9]{6})\)[ \t]+([!-~]{1,15})[ \t]+"
    rb"([0-9A-Fa-f]{3}|[0-9A-Fa-f]{8})#(?:(R[0-9]?)|(?:#([0-7]))?((?:[0-9A-Fa-f]{2}){0,64}))"
    rb"(?:[ \t]+[RT])?"
)


def _parse_candump_line(line: bytes) -> tuple[int, str, CanFrame]:
    match = _CANDUMP_LINE.fullmatch(line)
    if match is None:
        raise ValueError("expected (epoch.usec) interface ID#data or ID##flagsdata")
    seconds, micros, interface, identifier, rtr, flag_digit, payload = match.groups()
    arbitration_id = int(identifier, 16)
    if arbitration_id & CAN_ERR_FLAG:
        raise ValueError("unsupported CAN error frame")
    if rtr is not None:
        raise ValueError("unsupported RTR frame")
    flags = int(flag_digit or b"0", 16)
    frame = CanFrame(
        arbitration_id=arbitration_id,
        data=bytes.fromhex(payload.decode("ascii")),
        is_extended=len(identifier) == 8,
        is_fd=flag_digit is not None,
        bitrate_switch=bool(flags & CANFD_BRS),
        error_state_indicator=bool(flags & CANFD_ESI),
    )
    return int(seconds) * 1_000_000 + int(micros), interface.decode("ascii"), frame


def import_candump_log(
    input_path: str | Path,
    output_path: str | Path,
    *,
    request_ids: Set[int],
    response_ids: Set[int],
    device_id: str = "imported-device",
    redaction_rules: Sequence[RedactionRule] = (),
    max_input_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_output_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_records: int = DEFAULT_MAX_RECORDS,
    max_frame_bytes: int = DEFAULT_MAX_FRAME_BYTES,
) -> ImportTraceReport:
    """Convert an authorized candump -l data log into SocketCAN replay records.

    Numeric IDs select direction; load_replay_pairs pairs records FIFO per interface.
    Only replace the destination after the entire input passes validation.
    """
    if not request_ids or not response_ids or not request_ids.isdisjoint(response_ids):
        raise ValueError("request_ids and response_ids must be nonempty and disjoint")
    if any(
        type(value) is not int or not 0 <= value <= CAN_EFF_MASK
        for value in request_ids | response_ids
    ):
        raise ValueError("CAN arbitration IDs must be in 0..0x1FFFFFFF")
    if type(max_output_bytes) is not int or max_output_bytes < 1:
        raise ValueError("max_output_bytes must be a positive integer")
    if min(max_records, max_input_bytes, max_frame_bytes) < 0:
        raise ValueError("Capture limits must be nonnegative")

    src, dst = Path(input_path), Path(output_path)
    if src.stat().st_size > max_input_bytes:
        raise ValueError(f"Input capture exceeds max_input_bytes ({max_input_bytes})")
    if dst.exists() and src.samefile(dst):
        raise ValueError("Input and output must be different files")
    dst.parent.mkdir(parents=True, exist_ok=True)
    first_us: int | None = None
    pending: set[str] = set()
    seq = skipped = redacted_count = consumed = written = 0
    with TemporaryDirectory(dir=dst.parent) as staging:
        temp = Path(staging) / "trace.jsonl"
        with src.open("rb") as source, temp.open("wb") as output:
            # Even a maximal FD line fits comfortably within 256 bytes.
            for line_no, line in enumerate(iter(lambda: source.readline(257), b""), 1):
                consumed += len(line)
                if consumed > max_input_bytes:
                    raise ValueError(f"Input capture exceeds max_input_bytes ({max_input_bytes})")
                try:
                    if len(line) > 256:
                        raise ValueError("line exceeds 256 bytes")
                    timestamp, interface, frame = _parse_candump_line(line.strip(b" \t\r\n"))
                    # Check IDs and legal data lengths even for filtered frames.
                    raw = encode_can_frame(frame)
                except ValueError as exc:
                    raise ValueError(f"Invalid candump line {line_no}: {exc}") from exc
                if seq >= max_records or (
                    frame.arbitration_id not in request_ids
                    and frame.arbitration_id not in response_ids
                ):
                    skipped += 1
                    continue
                if len(raw) > max_frame_bytes:
                    raise ValueError(
                        f"candump line {line_no} exceeds max_frame_bytes ({max_frame_bytes})"
                    )

                # Without correlation metadata, a second request can shift every later pair.
                is_request = frame.arbitration_id in request_ids
                if is_request:
                    if interface in pending:
                        raise ValueError(f"candump line {line_no}: previous unmatched request")
                    pending.add(interface)
                elif interface not in pending:
                    raise ValueError(f"candump line {line_no}: unsolicited response")
                else:
                    pending.remove(interface)

                data = frame.data
                redacted = False
                for rule in redaction_rules:
                    data, changed = rule.apply(data, preserve_length=True)
                    redacted |= changed
                if redacted:
                    raw = encode_can_frame(replace(frame, data=data))
                    redacted_count += 1
                if first_us is None:
                    first_us = timestamp
                seq += 1
                record = {
                    "schema_version": TRACE_SCHEMA_VERSION,
                    "seq": seq,
                    "relative_ms": max(0, timestamp - first_us) / 1000,
                    "kind": "frame.received" if is_request else "frame.sent",
                    "device_id": device_id,
                    "connection_id": f"{device_id}-{interface}",
                    "bytes": len(raw),
                    "hex": raw.hex(),
                    "preview": _ascii_preview(raw),
                    "redacted": redacted,
                }
                encoded = (json.dumps(record) + "\n").encode("utf-8")
                if written + len(encoded) > max_output_bytes:
                    raise ValueError(f"Output trace exceeds max_output_bytes ({max_output_bytes})")
                output.write(encoded)
                written += len(encoded)
        # Do not expose the imported trace through a permissive default umask.
        temp.chmod(0o600)
        temp.replace(dst)
    return ImportTraceReport(dst, seq, redacted_count, skipped)
