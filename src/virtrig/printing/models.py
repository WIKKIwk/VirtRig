"""Core data models for Virtual Printing Lab jobs, diagnostics, printer state, and limits."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from virtrig.printing.media import DEFAULT_MAX_PIXELS, MediaConfig


class DiagnosticSeverity(StrEnum):
    """Severity of a command parsing or rendering diagnostic."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class RenderCompleteness(StrEnum):
    """Explicit fidelity classification distinguishing complete vs partial rendering."""

    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"


class PrinterStatus(StrEnum):
    """Simulated virtual printer operational and fault states.

    Note: Represents simulated software state only, not physical printhead mechanics.
    """

    READY = "ready"
    PRINTING = "printing"
    PAUSED = "paused"
    MEDIA_OUT = "media_out"
    COVER_OPEN = "cover_open"
    RIBBON_OUT = "ribbon_out"
    PAPER_JAM = "paper_jam"
    MARK_SENSOR_ERROR = "mark_sensor_error"
    BUFFER_FULL = "buffer_full"
    OFFLINE = "offline"


BLOCKING_PRINTER_STATUSES: frozenset[PrinterStatus] = frozenset(
    {
        PrinterStatus.PAUSED,
        PrinterStatus.MEDIA_OUT,
        PrinterStatus.COVER_OPEN,
        PrinterStatus.RIBBON_OUT,
        PrinterStatus.PAPER_JAM,
        PrinterStatus.MARK_SENSOR_ERROR,
        PrinterStatus.BUFFER_FULL,
        PrinterStatus.OFFLINE,
    }
)


class SecurityLimits(BaseModel):
    """Hard resource bounds enforced when ingesting and rendering untrusted print jobs."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_job_bytes: int = Field(default=2 * 1024 * 1024, ge=1024, le=32 * 1024 * 1024)
    max_pixels: int = Field(default=DEFAULT_MAX_PIXELS, ge=10_000, le=36_000_000)
    max_total_pixels_per_job: int = Field(default=64_000_000, ge=10_000, le=256_000_000)
    max_copies_per_job: int = Field(default=50, ge=1, le=500)
    max_pages_per_job: int = Field(default=50, ge=1, le=500)
    max_elements_per_page: int = Field(default=2_000, ge=10, le=20_000)
    max_stored_jobs: int = Field(default=100, ge=1, le=2_000)
    max_store_bytes: int = Field(default=64 * 1024 * 1024, ge=1024 * 1024, le=512 * 1024 * 1024)
    max_render_seconds: float = Field(default=10.0, gt=0.1, le=60.0)
    max_stored_graphics: int = Field(default=32, ge=1, le=256)
    max_stored_graphic_bytes: int = Field(default=512 * 1024, ge=1024, le=8 * 1024 * 1024)
    max_total_graphic_store_bytes: int = Field(
        default=4 * 1024 * 1024, ge=4096, le=32 * 1024 * 1024
    )


@dataclass(frozen=True)
class RenderDiagnostic:
    """Structured diagnostic emitted whenever a command is unsupported, clipped, or invalid."""

    severity: DiagnosticSeverity
    code: str
    message: str
    command: str | None = None
    offset: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity.value,
            "code": self.code,
            "message": self.message,
            "command": self.command,
            "offset": self.offset,
        }


@dataclass(frozen=True)
class DecodedBarcode:
    """Barcode or 2D symbol independently decoded from rendered output pixels."""

    format_name: str
    text: str
    position: tuple[int, int, int, int] | None = None  # (left, top, right, bottom)
    content_type: str | None = None
    symbology_identifier: str | None = None


@dataclass(frozen=True)
class RenderedPage:
    """A single rendered physical label, receipt, or document page."""

    page_index: int
    width_px: int
    height_px: int
    dpi: int
    width_mm: float
    height_mm: float
    png_bytes: bytes
    pdf_bytes: bytes | None = None
    svg_text: str | None = None
    clipped: bool = False
    extracted_texts: tuple[str, ...] = ()
    element_boxes: tuple[tuple[str, tuple[int, int, int, int]], ...] = ()
    cut_performed: bool = False


@dataclass
class PrinterState:
    """Mutable operational state of a simulated virtual printer."""

    status: PrinterStatus = PrinterStatus.READY
    media_remaining_labels: int | None = None
    ribbon_remaining_pct: int | None = 100
    jobs_received: int = 0
    jobs_rendered: int = 0
    jobs_failed: int = 0
    pages_printed: int = 0
    buffer_used_bytes: int = 0
    last_error: str | None = None

    @property
    def is_ready(self) -> bool:
        return self.status == PrinterStatus.READY

    @property
    def is_blocked(self) -> bool:
        return self.status in BLOCKING_PRINTER_STATUSES

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "media_remaining_labels": self.media_remaining_labels,
            "ribbon_remaining_pct": self.ribbon_remaining_pct,
            "jobs_received": self.jobs_received,
            "jobs_rendered": self.jobs_rendered,
            "jobs_failed": self.jobs_failed,
            "pages_printed": self.pages_printed,
            "buffer_used_bytes": self.buffer_used_bytes,
            "last_error": self.last_error,
        }


@dataclass
class PrintJob:
    """Immutable-after-render record of a captured, parsed, and rendered print job."""

    job_id: str
    device_id: str
    language: str
    backend_name: str
    media: MediaConfig
    raw_bytes: bytes
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completeness: RenderCompleteness = RenderCompleteness.COMPLETE
    printer_status_at_ingest: PrinterStatus = PrinterStatus.READY
    copies: int = 1
    pages: list[RenderedPage] = field(default_factory=list)
    diagnostics: list[RenderDiagnostic] = field(default_factory=list)
    render_duration_ms: float = 0.0
    interrupted: bool = False

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def has_clipping(self) -> bool:
        return any(page.clipped for page in self.pages)

    @property
    def unsupported_commands(self) -> list[str]:
        return [
            d.command
            for d in self.diagnostics
            if d.code == "UNSUPPORTED_COMMAND" and d.command is not None
        ]

    @property
    def storage_bytes(self) -> int:
        total = len(self.raw_bytes)
        for p in self.pages:
            total += len(p.png_bytes)
            if p.pdf_bytes:
                total += len(p.pdf_bytes)
            if p.svg_text:
                total += len(p.svg_text.encode("utf-8"))
        return total

    def summary_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "device_id": self.device_id,
            "language": self.language,
            "backend_name": self.backend_name,
            "created_at": self.created_at.isoformat(),
            "completeness": self.completeness.value,
            "printer_status_at_ingest": self.printer_status_at_ingest.value,
            "raw_byte_length": len(self.raw_bytes),
            "copies": self.copies,
            "page_count": self.page_count,
            "has_clipping": self.has_clipping,
            "interrupted": self.interrupted,
            "render_duration_ms": round(self.render_duration_ms, 2),
            "media": {
                "name": self.media.name,
                "width_mm": self.media.effective_width_mm,
                "height_mm": self.media.effective_height_mm,
                "dpi": self.media.effective_dpi,
                "media_type": self.media.media_type.value,
            },
            "pages": [
                {
                    "page_index": p.page_index,
                    "width_px": p.width_px,
                    "height_px": p.height_px,
                    "width_mm": round(p.width_mm, 2),
                    "height_mm": round(p.height_mm, 2),
                    "dpi": p.dpi,
                    "clipped": p.clipped,
                    "cut_performed": p.cut_performed,
                    "extracted_texts": list(p.extracted_texts),
                }
                for p in self.pages
            ],
            "diagnostics": [d.to_dict() for d in self.diagnostics],
        }
