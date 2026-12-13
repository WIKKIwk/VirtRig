"""VirtRig protocol adapters for stateful ZPL II and Epson ESC/POS virtual printers."""

from __future__ import annotations

import contextlib
import threading
import time
import uuid
from pathlib import Path
from typing import Any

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
    SecurityLimits,
)
from virtrig.printing.store import PrintJobStore
from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext

# Registration belongs to a running adapter. IDs can be reused by separate harnesses.
_STORES_LOCK = threading.RLock()
_DEVICE_STORES: dict[str, dict[object, PrintJobStore]] = {}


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

    def _ingest_and_render_job(
        self,
        raw_bytes: bytes,
        state: DeviceStateStore,
        *,
        interrupted: bool = False,
    ) -> PrintJob:
        self._sync_state_from_store(state)
        self.printer_state.jobs_received += 1
        job_id = (
            f"{self.protocol_name}-{self.printer_state.jobs_received:04d}-{uuid.uuid4().hex[:6]}"
        )
        status_at_ingest = self.printer_state.status

        if (
            self.printer_state.status == PrinterStatus.READY
            and self.printer_state.media_remaining_labels is not None
            and self.printer_state.media_remaining_labels <= 0
        ):
            self.printer_state.status = PrinterStatus.MEDIA_OUT
            status_at_ingest = PrinterStatus.MEDIA_OUT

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

        self.printer_state.status = PrinterStatus.PRINTING
        t0 = time.monotonic()
        pages, diagnostics, completeness, copies = self.backend.render(
            raw_bytes,
            self.media,
            limits=self.limits,
            include_pdf=self.include_pdf,
            include_svg=self.include_svg,
        )
        duration_ms = (time.monotonic() - t0) * 1000.0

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
            self._ingest_and_render_job(bytes(buf), state, interrupted=True)
        else:
            self._publish_state(state)


class ZplPrinterAdapter(_BaseVirtualPrinterAdapter):
    """Stateful ZPL II virtual label printer adapter with local rendering.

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
            self.printer_state.buffer_used_bytes = 0
            self.printer_state.status = PrinterStatus.BUFFER_FULL
            self.printer_state.jobs_failed += 1
            self.printer_state.last_error = (
                f"Incoming ZPL stream exceeded max_job_bytes ({self.limits.max_job_bytes})."
            )
            self._publish_state(state)
            return ProtocolResponse()

        buf.extend(frame)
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
            self._ingest_and_render_job(raw_job, state, interrupted=False)

        return ProtocolResponse()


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
            if st in (PrinterStatus.PAPER_JAM, PrinterStatus.MARK_SENSOR_ERROR):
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
                replies.extend(self._build_dle_eot_reply(buf[cursor + 2]))
                del buf[cursor:end]
                continue
            raw_job = bytes(buf[:end])
            del buf[:end]
            cursor = 0
            self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())
            self._ingest_and_render_job(raw_job, state, interrupted=False)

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
            self._ingest_and_render_job(bytes(buf), state, interrupted=False)
        else:
            self._publish_state(state)


class TsplPrinterAdapter(_BaseVirtualPrinterAdapter):
    """Stateful TSPL / TSPL2 virtual label printer adapter with local rendering.

    Jobs are accumulated line by line and rendered on a ``PRINT`` / ``END``
    terminator, or on client disconnect (interrupted). Integrates with the
    shared fault lifecycle (``MEDIA_OUT``, ``COVER_OPEN``, ``PAPER_JAM``, ...).
    """

    protocol_name = "tspl_printer"
    default_media_preset = "50x70"

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        opts = dict(options or {})
        backend: RenderBackend = opts.get("backend") or PillowTsplBackend()
        super().__init__(opts, backend=backend)
        self._pending_lines: dict[str, list[bytes]] = {}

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
            self.printer_state.buffer_used_bytes = 0
            self.printer_state.status = PrinterStatus.BUFFER_FULL
            self.printer_state.jobs_failed += 1
            self.printer_state.last_error = (
                f"Incoming TSPL stream exceeded max_job_bytes ({self.limits.max_job_bytes})."
            )
            self._publish_state(state)
            return ProtocolResponse()

        buf.extend(frame)
        self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())

        data = bytes(buf)
        complete_lines, leftover = self._split_complete_lines(data)
        del buf[: len(data) - len(leftover)]
        self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())

        pending = self._pending_lines.setdefault(context.connection_id, [])
        for line in complete_lines:
            line = line.strip(b"\r")
            if not line.strip():
                continue
            pending.append(line)
            upper = line.upper()
            if upper.startswith(b"PRINT") or upper.startswith(b"END"):
                raw_job = b"\n".join(pending)
                pending.clear()
                self._ingest_and_render_job(raw_job, state, interrupted=False)

        self._pending_lines[context.connection_id] = pending
        return ProtocolResponse()

    async def on_disconnect(
        self,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> None:
        self._sync_state_from_store(state)
        buf = self._buffers.pop(context.connection_id, None)
        pending = self._pending_lines.pop(context.connection_id, [])
        self.printer_state.buffer_used_bytes = sum(len(b) for b in self._buffers.values())

        chunks = [p for p in pending if p]
        if buf and bytes(buf).strip():
            chunks.append(bytes(buf))
        raw_job = b"\n".join(chunks)
        if raw_job.strip():
            self._ingest_and_render_job(raw_job, state, interrupted=True)
        else:
            self._publish_state(state)

    @staticmethod
    def _split_complete_lines(data: bytes) -> tuple[list[bytes], bytes]:
        """Split ``data`` into ``\n``-terminated lines plus a trailing partial line."""
        parts = data.split(b"\n")
        return parts[:-1], parts[-1] if parts else b""
