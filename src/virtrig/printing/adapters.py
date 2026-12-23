"""VirtRig protocol adapters for stateful ZPL II and Epson ESC/POS virtual printers."""

from __future__ import annotations

import asyncio
import contextlib
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from virtrig._cleanup import finish_cleanup
from virtrig.config import FramingConfig
from virtrig.printing.backends import (
    PillowEscPosBackend,
    PillowTsplBackend,
    PillowZplBackend,
    RenderBackend,
)
from virtrig.printing.barcodes import require_printing_extras
from virtrig.printing.escpos_parser import DLE, next_stream_command
from virtrig.printing.media import MediaConfig, Orientation
from virtrig.printing.models import (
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
from virtrig.printing.tspl_parser import (
    TsplParserState,
    extract_next_tspl_command,
    is_tspl_terminator,
)
from virtrig.printing.zpl_parser import ZplGraphicStore, parse_zpl
from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext

_RenderResult = tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness, int]

# Registration belongs to a running adapter. IDs can be reused by separate harnesses.
_STORES_LOCK = threading.RLock()
_DEVICE_STORES: dict[str, dict[object, PrintJobStore]] = {}


def _register_printer_store(device_id: str, owner: object, store: PrintJobStore) -> None:
    with _STORES_LOCK:
        _DEVICE_STORES.setdefault(device_id, {})[owner] = store


def _unregister_printer_store(device_id: str, owner: object) -> None:
    with _STORES_LOCK:
        owners = _DEVICE_STORES.get(device_id)
        if owners is not None:
            owners.pop(owner, None)
            if not owners:
                del _DEVICE_STORES[device_id]


def get_printer_store(device_id: str) -> PrintJobStore | None:
    """Return the unique active store, or None for an inactive or ambiguous ID."""
    with _STORES_LOCK:
        owners = _DEVICE_STORES.get(device_id)
        if owners is None or len(owners) != 1:
            return None
        return next(iter(owners.values()))


def _resolve_media(options: dict[str, Any], default_preset: str) -> MediaConfig:
    raw_media = options.get("media")
    if isinstance(raw_media, MediaConfig):
        return raw_media
    if isinstance(raw_media, dict):
        return MediaConfig.model_validate(raw_media)
    preset_name = str(options.get("media_preset", default_preset))
    dpi = int(options.get("dpi", 203))
    dpmm_raw = options.get("dpmm")
    dpmm = float(dpmm_raw) if dpmm_raw is not None else None
    orient_raw = options.get("orientation")
    orientation = (
        orient_raw
        if isinstance(orient_raw, Orientation)
        else (
            Orientation(str(orient_raw).strip().lower())
            if orient_raw is not None
            else Orientation.PORTRAIT
        )
    )
    return MediaConfig.preset(preset_name, dpi=dpi, dpmm=dpmm, orientation=orientation)


def _resolve_limits(options: dict[str, Any]) -> SecurityLimits:
    raw = options.get("limits")
    if isinstance(raw, SecurityLimits):
        return raw
    if isinstance(raw, dict):
        return SecurityLimits.model_validate(raw)
    return SecurityLimits()


class _BaseVirtualPrinterAdapter(ProtocolAdapter):
    """Shared stateful job ingestion, rendering, and fault lifecycle for virtual printers."""

    default_media_preset: str = "50x70"

    def __init__(
        self,
        options: dict[str, Any] | None = None,
        *,
        backend: RenderBackend,
    ) -> None:
        # Fail early with an actionable message if optional [printing] deps are missing
        require_printing_extras()
        opts = dict(options or {})
        self._options = opts
        self.media = _resolve_media(opts, self.default_media_preset)
        self.limits = _resolve_limits(opts)
        self.backend = backend
        self.include_pdf = bool(opts.get("include_pdf", False))
        self.include_svg = bool(opts.get("include_svg", False))
        self.output_dir = Path(opts["output_dir"]) if opts.get("output_dir") else None
        self.device_label = str(opts.get("device_id", self.protocol_name))

        existing_store = opts.get("store")
        self.store: PrintJobStore = (
            existing_store
            if isinstance(existing_store, PrintJobStore)
            else PrintJobStore(limits=self.limits)
        )
        self._registered_id: str | None = None

        init_status = PrinterStatus(str(opts.get("initial_status", PrinterStatus.READY.value)))
        media_labels = opts.get("media_remaining_labels")
        ribbon_pct = opts.get("ribbon_remaining_pct", 100)
        self.printer_state = PrinterState(
            status=init_status,
            media_remaining_labels=int(media_labels) if media_labels is not None else None,
            ribbon_remaining_pct=int(ribbon_pct) if ribbon_pct is not None else None,
        )
        self._render_lock = asyncio.Lock()
        self._buffers: dict[str, bytearray] = {}

    def bind_device_id(self, device_id: str) -> None:
        """Bind the adapter's PrintJobStore to its configured VirtRig ``device_id``."""
        if device_id and device_id != self.device_label:
            self.device_label = device_id

    async def on_start(self, state: DeviceStateStore) -> None:
        self.bind_device_id(state.device_id)
        with _STORES_LOCK:
            self._registered_id = self.device_label
            _DEVICE_STORES.setdefault(self.device_label, {})[self] = self.store

    async def on_stop(self, state: DeviceStateStore) -> None:
        with _STORES_LOCK:
            if self._registered_id is not None:
                owners = _DEVICE_STORES[self._registered_id]
                owners.pop(self)
                if not owners:
                    del _DEVICE_STORES[self._registered_id]
                self._registered_id = None
        self._buffers.clear()
        self.printer_state.buffer_used_bytes = 0

    def default_framing(self) -> FramingConfig:
        return FramingConfig(mode="raw")

    def _sync_state_from_store(self, state: DeviceStateStore) -> None:
        """Sync printer fault overrides injected via ``harness.set_state(...)``."""
        if state.device_id and state.device_id != self.device_label:
            self.bind_device_id(state.device_id)

        override_status = state.get("printer_status")
        if isinstance(override_status, str):
            with contextlib.suppress(ValueError):
                self.printer_state.status = PrinterStatus(override_status)
        override_labels = state.get("media_remaining_labels")
        if isinstance(override_labels, int):
            self.printer_state.media_remaining_labels = override_labels
        override_ribbon = state.get("ribbon_remaining_pct")
        if isinstance(override_ribbon, int):
            self.printer_state.ribbon_remaining_pct = override_ribbon

    def _publish_state(self, state: DeviceStateStore, *, last_job_id: str | None = None) -> None:
        snapshot = self.printer_state.to_dict()
        for k, v in snapshot.items():
            state.set(f"printer_{k}" if k == "status" else k, v, source=self.protocol_name)
        if last_job_id is not None:
            state.set("last_job_id", last_job_id, source=self.protocol_name)

    def _render(self, raw_bytes: bytes) -> tuple[_RenderResult, float]:
        started = time.monotonic()
        output = self.backend.render(
            raw_bytes,
            self.media,
            limits=self.limits,
            include_pdf=self.include_pdf,
            include_svg=self.include_svg,
        )
        return output, (time.monotonic() - started) * 1000.0

    def _refresh_status(self, state: DeviceStateStore) -> None:
        self._sync_state_from_store(state)
        if (
            self.printer_state.status == PrinterStatus.READY
            and self.printer_state.media_remaining_labels is not None
            and self.printer_state.media_remaining_labels <= 0
        ):
            self.printer_state.status = PrinterStatus.MEDIA_OUT

    async def _render_job(
        self, raw_bytes: bytes, state: DeviceStateStore, *, interrupted: bool
    ) -> None:
        # Once a job leaves the receive buffer, join it even on disconnect.
        # Only the renderer runs off-loop. State, events and stock stay on the owner loop.
        async def process() -> None:
            async with self._render_lock:
                self._refresh_status(state)
                result = None
                if not self.printer_state.is_blocked:
                    result = await asyncio.to_thread(self._render, raw_bytes)
                self._ingest_and_render_job(
                    raw_bytes, state, interrupted=interrupted, rendered=result
                )

        await finish_cleanup(process(), prefer_failure=True)

    def _ingest_and_render_job(
        self,
        raw_bytes: bytes,
        state: DeviceStateStore,
        *,
        interrupted: bool = False,
        rendered: tuple[_RenderResult, float] | None = None,
    ) -> PrintJob:
        # Recheck faults and media changes made while the renderer was busy.
        self._refresh_status(state)
        self.printer_state.jobs_received += 1
        job_id = (
            f"{self.protocol_name}-{self.printer_state.jobs_received:04d}-{uuid.uuid4().hex[:6]}"
        )
        status_at_ingest = self.printer_state.status

        if self.printer_state.is_blocked:
            self.printer_state.jobs_failed += 1
            msg = f"Printer rejected job while in fault/blocked state: {status_at_ingest.value}"
            self.printer_state.last_error = msg
            job = PrintJob(
                job_id=job_id,
                device_id=self.device_label,
                language=self.backend.language,
                backend_name=self.backend.backend_name,
                media=self.media,
                raw_bytes=raw_bytes,
                completeness=RenderCompleteness.FAILED,
                printer_status_at_ingest=status_at_ingest,
                diagnostics=[
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="PRINTER_BLOCKED",
                        message=msg,
                    )
                ],
                interrupted=interrupted,
            )
            self._publish_state(state, last_job_id=job_id)
            self.store.add(job)
            return job

        output, duration_ms = rendered if rendered is not None else self._render(raw_bytes)
        pages, diagnostics, completeness, copies = output

        if interrupted:
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="INTERRUPTED_JOB",
                    message="Client disconnected before completing print job terminator.",
                )
            )
            if completeness == RenderCompleteness.COMPLETE:
                completeness = RenderCompleteness.PARTIAL

        if completeness == RenderCompleteness.FAILED:
            self.printer_state.jobs_failed += 1
            self.printer_state.last_error = (
                diagnostics[-1].message if diagnostics else "Print rendering failed"
            )
        else:
            self.printer_state.jobs_rendered += 1
            printed_units = len(pages) * copies
            self.printer_state.pages_printed += printed_units
            self.printer_state.last_error = None
            if self.printer_state.media_remaining_labels is not None:
                self.printer_state.media_remaining_labels = max(
                    0, self.printer_state.media_remaining_labels - printed_units
                )

        if (
            self.printer_state.media_remaining_labels is not None
            and self.printer_state.media_remaining_labels <= 0
        ):
            self.printer_state.status = PrinterStatus.MEDIA_OUT
        else:
            self.printer_state.status = PrinterStatus.READY

        job = PrintJob(
            job_id=job_id,
            device_id=self.device_label,
            language=self.backend.language,
            backend_name=self.backend.backend_name,
            media=self.media,
            raw_bytes=raw_bytes,
            completeness=completeness,
            printer_status_at_ingest=status_at_ingest,
            copies=copies,
            pages=pages,
            diagnostics=diagnostics,
            render_duration_ms=duration_ms,
            interrupted=interrupted,
        )
        self._publish_state(state, last_job_id=job_id)
        self.store.add(job)
        if self.output_dir is not None and pages and self.store.get(job_id) is job:
            export_fmts: list[str] = ["png"]
            if self.include_pdf:
                export_fmts.append("pdf")
            if self.include_svg:
                export_fmts.append("svg")
            self.store.export_job(job.job_id, self.output_dir, formats=tuple(export_fmts))

        return job

    async def on_connect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> bytes | None:
        self._buffers[context.connection_id] = bytearray()
        self._sync_state_from_store(state)
        self._publish_state(state)
        return None

    async def on_disconnect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> None:
        self._sync_state_from_store(state)
        buf = self._buffers.pop(context.connection_id, None)
        self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
        if buf and bytes(buf).strip():
            await self._render_job(bytes(buf), state, interrupted=True)
        else:
            self._publish_state(state)


_ZB64_COMPLETE_RE = re.compile(
    rb":(?:Z64|B64):.*:[0-9A-Fa-f]{4}[ \t\r]*$",
    re.IGNORECASE | re.DOTALL,
)


class ZplPrinterAdapter(_BaseVirtualPrinterAdapter):
    """Stateful ZPL II virtual label printer adapter with local rendering.

    Supports bounded in-memory ``~DG``/``^XG`` graphic storage and real-time ZPL
    host control commands (``~HS`` Host Status Return, ``~HI`` Host Identification,
    ``~JA`` Cancel All / buffer-full recovery, ``~PP`` Pause, ``~PS`` Print Start).

    Distinct from community Issue #11 (which is a zero-dependency ``generic_tcp``
    YAML host-status stub under ``examples/profiles/``). This adapter belongs to
    the optional ``virtrig[printing]`` rendering subsystem.
    """

    protocol_name = "zpl_printer"
    default_media_preset = "50x70"

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        opts = dict(options or {})
        backend: RenderBackend = opts.get("backend") or PillowZplBackend()
        super().__init__(opts, backend=backend)
        self._graphic_store = ZplGraphicStore(limits=self.limits)

    @property
    def graphic_store(self) -> ZplGraphicStore:
        """Bounded in-memory ``~DG`` graphic store owned by this virtual printer."""
        return self._graphic_store

    async def on_stop(self, state: DeviceStateStore) -> None:
        self._graphic_store.clear()
        await super().on_stop(state)

    def _build_hs_reply(self, *, partial_format: bool = False) -> bytes:
        """Build official 3-line Zebra ZPL II ``~HS`` Host Status Return response."""
        st = self.printer_state.status
        paper_out = (
            1
            if st
            in (
                PrinterStatus.MEDIA_OUT,
                PrinterStatus.PAPER_JAM,
                PrinterStatus.MARK_SENSOR_ERROR,
            )
            else 0
        )
        paused = 1 if st in (PrinterStatus.PAUSED, PrinterStatus.OFFLINE) else 0
        label_len = min(9999, max(1, self.media.height_dots))
        formats_in_buf = 1 if partial_format else 0
        buf_full = 1 if st == PrinterStatus.BUFFER_FULL else 0
        partial_flag = 1 if partial_format else 0
        head_up = 1 if st == PrinterStatus.COVER_OPEN else 0
        ribbon_out = 1 if st == PrinterStatus.RIBBON_OUT else 0
        graphics_count = min(999, len(self._graphic_store))

        line1 = (
            f"\x02030,{paper_out},{paused},{label_len:04d},{formats_in_buf:03d},"
            f"{buf_full},0,{partial_flag},000,0,0,0\x03\r\n"
        )
        line2 = f"\x02000,0,{head_up},{ribbon_out},1,2,0,0,00000000,1,{graphics_count:03d}\x03\r\n"
        line3 = "\x021234,0\x03\r\n"
        return (line1 + line2 + line3).encode("ascii")

    def _build_hi_reply(self) -> bytes:
        """Build Zebra ZPL II ``~HI`` Host Identification response."""
        dpmm_int = max(1, round(self.media.dots_per_mm))
        mem_kb = max(1, self.limits.max_total_graphic_store_bytes // 1024)
        return f"\x02VirtRig-ZPL,V0.7,{dpmm_int},{mem_kb}KB\x03\r\n".encode("ascii")

    def _extract_immediate_control_commands(self, buf: bytearray, state: DeviceStateStore) -> bytes:
        """Consume immediate ZPL ``~HS``/``~HI``/``~JA``/``~PP``/``~PS`` commands from ``buf``."""
        replies = bytearray()
        i = 0
        while i < len(buf):
            if buf[i] != 0x7E:  # '~'
                i += 1
                continue
            if i + 3 > len(buf):
                break
            cmd = bytes(buf[i : i + 3]).upper()
            if cmd == b"~HS":
                del buf[i : i + 3]
                partial = b"^XA" in bytes(buf).upper()
                replies.extend(self._build_hs_reply(partial_format=partial))
                continue
            if cmd == b"~HI":
                del buf[i : i + 3]
                replies.extend(self._build_hi_reply())
                continue
            if cmd == b"~JA":
                # Cancel all formats in buffer and clear BUFFER_FULL fault
                del buf[: i + 3]
                i = 0
                if self.printer_state.status == PrinterStatus.BUFFER_FULL:
                    self.printer_state.status = PrinterStatus.READY
                    self.printer_state.last_error = None
                self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
                self._publish_state(state)
                continue
            if cmd == b"~PP":
                del buf[i : i + 3]
                if self.printer_state.status == PrinterStatus.READY:
                    self.printer_state.status = PrinterStatus.PAUSED
                    self._publish_state(state)
                continue
            if cmd == b"~PS":
                del buf[i : i + 3]
                if self.printer_state.status == PrinterStatus.PAUSED:
                    self.printer_state.status = PrinterStatus.READY
                    self.printer_state.last_error = None
                    self._publish_state(state)
                continue
            i += 1
        return bytes(replies)

    async def _consume_standalone_dg(self, buf: bytearray, *, eof: bool) -> bool:
        """Process complete standalone ``~DG`` downloads safely under ``_render_lock``."""
        consumed_any = False
        while True:
            lead = 0
            while lead < len(buf) and buf[lead] in (0x0A, 0x0D, 0x20, 0x09):
                lead += 1
            if lead > 0:
                del buf[:lead]
            if len(buf) < 3 or bytes(buf[:3]).upper() != b"~DG":
                break
            # End of ~DG: next '^'/'~', newline after complete :Z64:/:B64:...:CRC, or EOF
            end_idx = -1
            for pos in range(3, len(buf)):
                if buf[pos] in (0x5E, 0x7E):  # '^' or '~'
                    end_idx = pos
                    break
            if end_idx == -1:
                search_from = 3
                while True:
                    nl = buf.find(b"\n", search_from)
                    if nl == -1:
                        break
                    if _ZB64_COMPLETE_RE.search(bytes(buf[:nl])):
                        end_idx = nl + 1
                        break
                    search_from = nl + 1
                if end_idx == -1:
                    if eof:
                        end_idx = len(buf)
                    else:
                        break
            dg_bytes = bytes(buf[:end_idx])
            del buf[:end_idx]
            async with self._render_lock:
                parsed = parse_zpl(dg_bytes, limits=self.limits, graphic_store=self._graphic_store)
                if parsed.diagnostics:
                    self.printer_state.last_error = parsed.diagnostics[-1].message
            consumed_any = True
        return consumed_any

    def _render_zpl_snapshot(
        self,
        raw_bytes: bytes,
        graphic_store_snapshot: ZplGraphicStore,
    ) -> tuple[_RenderResult, float, ZplGraphicStore]:
        assert isinstance(self.backend, PillowZplBackend)
        started = time.monotonic()
        output = self.backend.render(
            raw_bytes,
            self.media,
            limits=self.limits,
            include_pdf=self.include_pdf,
            include_svg=self.include_svg,
            graphic_store=graphic_store_snapshot,
        )
        return output, (time.monotonic() - started) * 1000.0, graphic_store_snapshot

    async def _render_job(
        self, raw_bytes: bytes, state: DeviceStateStore, *, interrupted: bool
    ) -> None:
        if not isinstance(self.backend, PillowZplBackend):
            await super()._render_job(raw_bytes, state, interrupted=interrupted)
            return

        async def process() -> None:
            async with self._render_lock:
                self._refresh_status(state)
                result: tuple[_RenderResult, float] | None = None
                updated_graphics: ZplGraphicStore | None = None
                rev_before = self._graphic_store.revision
                if not self.printer_state.is_blocked:
                    output, duration_ms, updated_graphics = await asyncio.to_thread(
                        self._render_zpl_snapshot,
                        raw_bytes,
                        self._graphic_store.clone(),
                    )
                    result = (output, duration_ms)
                self._refresh_status(state)
                if (
                    updated_graphics is not None
                    and updated_graphics.revision != rev_before
                    and not self.printer_state.is_blocked
                ):
                    self._graphic_store = updated_graphics
                self._ingest_and_render_job(
                    raw_bytes, state, interrupted=interrupted, rendered=result
                )

        await finish_cleanup(process(), prefer_failure=True)

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        self._sync_state_from_store(state)
        buf = self._buffers.setdefault(context.connection_id, bytearray())

        if len(buf) + len(frame) > self.limits.max_job_bytes:
            buf.clear()
            self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
            self.printer_state.status = PrinterStatus.BUFFER_FULL
            self.printer_state.jobs_failed += 1
            self.printer_state.last_error = (
                f"Incoming ZPL stream exceeded max_job_bytes ({self.limits.max_job_bytes})."
            )
            self._publish_state(state)
            return ProtocolResponse()

        buf.extend(frame)
        dg_updated = await self._consume_standalone_dg(buf, eof=False)
        self._sync_state_from_store(state)
        replies = self._extract_immediate_control_commands(buf, state)
        if (await self._consume_standalone_dg(buf, eof=False)) or dg_updated:
            self._sync_state_from_store(state)
            self._publish_state(state)
        self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())

        while True:
            upper = bytes(buf).upper()
            end_idx = upper.find(b"^XZ")
            if end_idx == -1:
                break
            job_end = end_idx + 3
            raw_job = bytes(buf[:job_end])
            del buf[:job_end]
            while buf and buf[0] in (0x0A, 0x0D, 0x20, 0x09):
                del buf[0]
            self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
            await self._render_job(raw_job, state, interrupted=False)
            if await self._consume_standalone_dg(buf, eof=False):
                self._sync_state_from_store(state)
                self._publish_state(state)

        if replies:
            return ProtocolResponse(payload=replies, encode_frame=False)
        return ProtocolResponse()

    async def on_disconnect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> None:
        self._sync_state_from_store(state)
        buf = self._buffers.pop(context.connection_id, None)
        if buf:
            self._extract_immediate_control_commands(buf, state)
            await self._consume_standalone_dg(buf, eof=True)
            self._sync_state_from_store(state)
        self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
        if buf and bytes(buf).strip():
            await self._render_job(bytes(buf), state, interrupted=True)
        else:
            self._publish_state(state)


class EscPosPrinterAdapter(_BaseVirtualPrinterAdapter):
    """Stateful Epson ESC/POS virtual receipt printer adapter with local rendering.

    Supports real-time status queries (``DLE EOT n``, ``n=1..4`` per Epson ESC/POS
    specification) and renders complete receipts on paper-cut (``GS V``) or client
    disconnect.
    """

    protocol_name = "escpos_printer"
    default_media_preset = "receipt_80mm"

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        opts = dict(options or {})
        backend: RenderBackend = opts.get("backend") or PillowEscPosBackend()
        super().__init__(opts, backend=backend)

        self._scan_offsets: dict[str, int] = {}

    async def on_stop(self, state: DeviceStateStore) -> None:
        self._scan_offsets.clear()
        await super().on_stop(state)

    def _build_dle_eot_reply(self, n: int) -> bytes:
        """Build spec-accurate 1-byte Epson ESC/POS DLE EOT n real-time status byte.

        Bit 4 (0x10) and bit 1 (0x02) are fixed ON per Epson ESC/POS DLE EOT spec.
        """
        st = self.printer_state.status
        base = 0x12
        if n == 1:
            if st not in (PrinterStatus.READY, PrinterStatus.PRINTING):
                base |= 0x08  # Offline bit 3
        elif n == 2:
            if st == PrinterStatus.COVER_OPEN:
                base |= 0x04  # Cover open bit 2
            if st == PrinterStatus.MEDIA_OUT:
                base |= 0x20  # Printing stopped due to paper-end bit 5
            if st in (
                PrinterStatus.PAPER_JAM,
                PrinterStatus.MARK_SENSOR_ERROR,
                PrinterStatus.BUFFER_FULL,
            ):
                base |= 0x40  # Error occurred bit 6
        elif n == 3:
            if st == PrinterStatus.PAPER_JAM:
                base |= 0x08  # Auto-cutter / jam error bit 3
            if st in (PrinterStatus.MARK_SENSOR_ERROR, PrinterStatus.BUFFER_FULL):
                base |= 0x20  # Unrecoverable error bit 5
        elif n == 4:
            if st == PrinterStatus.MEDIA_OUT:
                base |= 0x60  # Paper not present bits 5+6
            elif (
                self.printer_state.media_remaining_labels is not None
                and self.printer_state.media_remaining_labels <= 2
            ):
                base |= 0x0C  # Paper near-end bits 2+3
        return bytes([base])

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        self._sync_state_from_store(state)

        buf = self._buffers.setdefault(context.connection_id, bytearray())
        if len(buf) + len(frame) > self.limits.max_job_bytes:
            buf.clear()
            self._scan_offsets.pop(context.connection_id, None)
            self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
            self.printer_state.status = PrinterStatus.BUFFER_FULL
            self.printer_state.jobs_failed += 1
            self.printer_state.last_error = (
                f"Incoming ESC/POS stream exceeded max_job_bytes ({self.limits.max_job_bytes})."
            )
            self._publish_state(state)
            return ProtocolResponse()

        buf.extend(frame)
        cursor = self._scan_offsets.get(context.connection_id, 0)
        replies = bytearray()
        while True:
            cursor, end = next_stream_command(buf, cursor)
            if end is None:
                break
            if buf[cursor] == DLE:
                sub = buf[cursor + 1]
                arg = buf[cursor + 2]
                if sub == 0x04:
                    replies.extend(self._build_dle_eot_reply(arg))
                    del buf[cursor:end]
                    continue
                if sub == 0x05:
                    # Epson ESC/POS DLE ENQ n recovery (1=resume, 2=clear buffer & recover)
                    del buf[cursor:end]
                    if arg == 2:
                        del buf[:cursor]
                        cursor = 0
                        if self.printer_state.status in (
                            PrinterStatus.BUFFER_FULL,
                            PrinterStatus.PAUSED,
                        ):
                            self.printer_state.status = PrinterStatus.READY
                            self.printer_state.last_error = None
                    elif arg == 1 and self.printer_state.status == PrinterStatus.PAUSED:
                        self.printer_state.status = PrinterStatus.READY
                        self.printer_state.last_error = None
                    self._publish_state(state)
                    continue
            raw_job = bytes(buf[:end])
            del buf[:end]
            cursor = 0
            self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
            await self._render_job(raw_job, state, interrupted=False)

        self._scan_offsets[context.connection_id] = cursor
        self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
        if replies:
            return ProtocolResponse(payload=bytes(replies), encode_frame=False)
        return ProtocolResponse()

    async def on_disconnect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> None:
        self._sync_state_from_store(state)
        self._scan_offsets.pop(context.connection_id, None)
        buf = self._buffers.pop(context.connection_id, None)
        self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
        if buf and len(buf) > 0:
            await self._render_job(bytes(buf), state, interrupted=False)
        else:
            self._publish_state(state)


class TsplPrinterAdapter(_BaseVirtualPrinterAdapter):
    """Stateful TSPL / TSPL2 virtual label printer adapter with local rendering."""

    protocol_name = "tspl_printer"
    default_media_preset = "50x70"

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        opts = dict(options or {})
        backend: RenderBackend = opts.get("backend") or PillowTsplBackend()
        super().__init__(opts, backend=backend)
        self._pending_jobs: dict[str, bytearray] = {}
        self._tspl_state = TsplParserState()

    def _total_buffered_bytes(self) -> int:
        return sum(len(b) for b in self._buffers.values()) + sum(
            len(p) for p in self._pending_jobs.values()
        )

    async def on_stop(self, state: DeviceStateStore) -> None:
        self._pending_jobs.clear()
        await super().on_stop(state)

    def _sync_media_from_tspl_state(self, new_state: TsplParserState) -> None:
        self._tspl_state = new_state.clone()
        width_mm: float | None = None
        height_mm: float | None = None
        if new_state.width_dots is not None and new_state.height_dots is not None:
            width_mm = round(self.media.dots_to_mm(new_state.width_dots), 4)
            height_mm = round(self.media.dots_to_mm(new_state.height_dots), 4)
        elif new_state.width_mm is not None and new_state.height_mm is not None:
            width_mm = new_state.width_mm
            height_mm = new_state.height_mm

        updates: dict[str, Any] = {}
        if width_mm is not None and height_mm is not None:
            updates["width_mm"] = width_mm
            updates["height_mm"] = height_mm
            updates["name"] = f"tspl-{width_mm:g}x{height_mm:g}"
        resolved_gap = (
            round(new_state.gap_dots / self.media.dots_per_mm, 4)
            if new_state.gap_dots is not None
            else new_state.gap_mm
        )
        if resolved_gap is not None:
            updates["gap_mm"] = resolved_gap
        resolved_bline = (
            round(new_state.bline_dots / self.media.dots_per_mm, 4)
            if new_state.bline_dots is not None
            else new_state.bline_mm
        )
        if resolved_bline is not None and resolved_bline > 0.0:
            updates["black_mark_mm"] = resolved_bline

        if updates:
            with contextlib.suppress(ValueError):
                self.media = self.media.model_copy(update=updates)

    def _render_tspl_snapshot(
        self,
        raw_bytes: bytes,
        media: MediaConfig,
        initial_state: TsplParserState,
    ) -> tuple[_RenderResult, float, TsplParserState]:
        assert isinstance(self.backend, PillowTsplBackend)
        started = time.monotonic()
        pages, diagnostics, completeness, copies, final_state = self.backend.render_with_state(
            raw_bytes,
            media,
            limits=self.limits,
            include_pdf=self.include_pdf,
            include_svg=self.include_svg,
            initial_state=initial_state,
        )
        return (
            (pages, diagnostics, completeness, copies),
            (time.monotonic() - started) * 1000.0,
            final_state,
        )

    def _render(self, raw_bytes: bytes) -> tuple[_RenderResult, float]:
        if isinstance(self.backend, PillowTsplBackend):
            output, duration_ms, final_state = self._render_tspl_snapshot(
                raw_bytes, self.media, self._tspl_state
            )
            self._sync_media_from_tspl_state(final_state)
            return output, duration_ms
        return super()._render(raw_bytes)

    async def _render_job(
        self, raw_bytes: bytes, state: DeviceStateStore, *, interrupted: bool
    ) -> None:
        if not isinstance(self.backend, PillowTsplBackend):
            await super()._render_job(raw_bytes, state, interrupted=interrupted)
            return

        async def process() -> None:
            async with self._render_lock:
                self._refresh_status(state)
                result: tuple[_RenderResult, float] | None = None
                final_state: TsplParserState | None = None
                if not self.printer_state.is_blocked:
                    output, duration_ms, final_state = await asyncio.to_thread(
                        self._render_tspl_snapshot,
                        raw_bytes,
                        self.media,
                        self._tspl_state.clone(),
                    )
                    result = (output, duration_ms)
                self._refresh_status(state)
                if final_state is not None and not self.printer_state.is_blocked:
                    self._sync_media_from_tspl_state(final_state)
                self._ingest_and_render_job(
                    raw_bytes, state, interrupted=interrupted, rendered=result
                )

        await finish_cleanup(process(), prefer_failure=True)

    def _build_tspl_status_byte(self) -> bytes:
        """Build official 1-byte TSC TSPL/TSPL2 ``<ESC>!?`` immediate status bitmask."""
        st = self.printer_state.status
        mapping = {
            PrinterStatus.READY: 0x00,
            PrinterStatus.COVER_OPEN: 0x01,  # Head opened
            PrinterStatus.PAPER_JAM: 0x02,  # Paper jam
            PrinterStatus.MEDIA_OUT: 0x04,  # Out of paper
            PrinterStatus.RIBBON_OUT: 0x08,  # Out of ribbon
            PrinterStatus.PAUSED: 0x10,  # Pause
            PrinterStatus.PRINTING: 0x20,  # Printing
            PrinterStatus.MARK_SENSOR_ERROR: 0x80,  # Other error
            PrinterStatus.BUFFER_FULL: 0x80,  # Other error
            PrinterStatus.OFFLINE: 0x80,  # Other error
        }
        return bytes([mapping.get(st, 0x80)])

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        self._sync_state_from_store(state)
        buf = self._buffers.setdefault(context.connection_id, bytearray())
        pending = self._pending_jobs.setdefault(context.connection_id, bytearray())

        if len(pending) + len(buf) + len(frame) > self.limits.max_job_bytes:
            buf.clear()
            pending.clear()
            self.printer_state.buffer_used_bytes = self._total_buffered_bytes()
            self.printer_state.jobs_failed += 1
            self.printer_state.last_error = (
                f"Incoming TSPL stream exceeded max_job_bytes ({self.limits.max_job_bytes})."
            )
            if self.printer_state.status == PrinterStatus.BUFFER_FULL:
                self.printer_state.status = PrinterStatus.READY
            self._publish_state(state)
            return ProtocolResponse()

        buf.extend(frame)
        replies = bytearray()
        offset = 0
        while offset < len(buf):
            while offset < len(buf) and buf[offset] in (0x0A, 0x0D):
                offset += 1
            if offset >= len(buf):
                break
            # Immediate TSC TSPL2 <ESC>!? (0x1B 0x21 0x3F) status query at command boundary
            if buf[offset] == 0x1B:
                rem = len(buf) - offset
                if rem < 3:
                    if bytes(buf[offset:]) in (b"\x1b", b"\x1b!"):
                        break
                elif bytes(buf[offset : offset + 3]) == b"\x1b!?":
                    self._sync_state_from_store(state)
                    replies.extend(self._build_tspl_status_byte())
                    offset += 3
                    continue
            next_offset, cmd_bytes, is_complete = extract_next_tspl_command(
                buf,
                offset,
                eof=False,
                max_bitmap_bytes=self.limits.max_job_bytes,
            )
            if not is_complete:
                break
            offset = next_offset
            if cmd_bytes is None or not cmd_bytes.strip():
                continue
            pending.extend(cmd_bytes)
            pending.append(0x0A)
            if is_tspl_terminator(cmd_bytes):
                raw_job = bytes(pending)
                pending.clear()
                del buf[:offset]
                offset = 0
                self.printer_state.buffer_used_bytes = self._total_buffered_bytes()
                await self._render_job(raw_job, state, interrupted=False)

        if offset > 0:
            del buf[:offset]

        self._sync_state_from_store(state)
        self.printer_state.buffer_used_bytes = self._total_buffered_bytes()
        self._publish_state(state)
        if replies:
            return ProtocolResponse(payload=bytes(replies), encode_frame=False)
        return ProtocolResponse()

    async def on_disconnect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> None:
        self._sync_state_from_store(state)
        buf = self._buffers.pop(context.connection_id, None)
        pending = self._pending_jobs.pop(context.connection_id, None)
        self.printer_state.buffer_used_bytes = self._total_buffered_bytes()

        raw_parts = bytearray()
        if pending:
            raw_parts.extend(pending)
        if buf and bytes(buf).strip():
            raw_parts.extend(buf)
        raw_job = bytes(raw_parts)
        if raw_job.strip():
            await self._render_job(raw_job, state, interrupted=True)
        else:
            self._publish_state(state)
