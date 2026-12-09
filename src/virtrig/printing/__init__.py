"""VirtRig Virtual Printing Lab — optional offline printer simulation & rendering subsystem."""

from __future__ import annotations

from virtrig.printing.adapters import (
    EscPosPrinterAdapter,
    ZplPrinterAdapter,
    get_printer_store,
)
from virtrig.printing.backends import PillowEscPosBackend, PillowZplBackend, RenderBackend
from virtrig.printing.barcodes import (
    decode_barcodes_from_image,
    decode_barcodes_from_png,
)
from virtrig.printing.escpos_parser import EscPosParsedJob, parse_escpos
from virtrig.printing.inspector import PrintJobInspectorServer
from virtrig.printing.media import MediaConfig, MediaType, Orientation
from virtrig.printing.models import (
    DecodedBarcode,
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
from virtrig.printing.testing import PrintAssertions, VisualDiffResult, compare_png_images
from virtrig.printing.zpl_parser import ZplParsedJob, parse_zpl

__all__ = [
    "DecodedBarcode",
    "DiagnosticSeverity",
    "EscPosParsedJob",
    "EscPosPrinterAdapter",
    "MediaConfig",
    "MediaType",
    "Orientation",
    "PillowEscPosBackend",
    "PillowZplBackend",
    "PrintAssertions",
    "PrintJob",
    "PrintJobInspectorServer",
    "PrintJobStore",
    "PrinterState",
    "PrinterStatus",
    "RenderBackend",
    "RenderCompleteness",
    "RenderDiagnostic",
    "RenderedPage",
    "SecurityLimits",
    "VisualDiffResult",
    "ZplParsedJob",
    "ZplPrinterAdapter",
    "compare_png_images",
    "decode_barcodes_from_image",
    "decode_barcodes_from_png",
    "get_printer_store",
    "parse_escpos",
    "parse_zpl",
]
