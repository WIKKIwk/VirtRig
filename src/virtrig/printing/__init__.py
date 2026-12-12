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
from virtrig.printing.binarykits_backend import (
    BINARYKITS_VIEWER_VERSION,
    BinaryKitsUnavailableError,
    BinaryKitsZplBackend,
    binarykits_available,
)
from virtrig.printing.document_renderer import (
    ColorMode,
    DocumentRenderOptions,
    SyntheticPdfPage,
    build_synthetic_pdf,
    encode_pwg_raster_page,
    render_document_bytes,
)
from virtrig.printing.escpos_parser import EscPosParsedJob, parse_escpos
from virtrig.printing.inspector import PrintJobInspectorServer
from virtrig.printing.ipp import (
    IppPrinterConfig,
    IppProviderInfo,
    VirtualIppPrinter,
    detect_ippeveprinter,
    generate_ipp_ppd,
)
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
from virtrig.printing.os_integration import (
    CupsQueueManager,
    OsPrintingCapabilities,
    detect_os_printing_capabilities,
    discover_ipp_services_ippfind,
    format_os_registration_instructions,
)
from virtrig.printing.store import PrintJobStore
from virtrig.printing.testing import PrintAssertions, VisualDiffResult, compare_png_images
from virtrig.printing.zpl_parser import ZplParsedJob, parse_zpl

__all__ = [
    "BINARYKITS_VIEWER_VERSION",
    "BinaryKitsUnavailableError",
    "BinaryKitsZplBackend",
    "ColorMode",
    "CupsQueueManager",
    "DecodedBarcode",
    "DiagnosticSeverity",
    "DocumentRenderOptions",
    "EscPosParsedJob",
    "EscPosPrinterAdapter",
    "IppPrinterConfig",
    "IppProviderInfo",
    "MediaConfig",
    "MediaType",
    "Orientation",
    "OsPrintingCapabilities",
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
    "SyntheticPdfPage",
    "VirtualIppPrinter",
    "VisualDiffResult",
    "ZplParsedJob",
    "ZplPrinterAdapter",
    "binarykits_available",
    "build_synthetic_pdf",
    "compare_png_images",
    "decode_barcodes_from_image",
    "decode_barcodes_from_png",
    "detect_ippeveprinter",
    "detect_os_printing_capabilities",
    "discover_ipp_services_ippfind",
    "encode_pwg_raster_page",
    "format_os_registration_instructions",
    "generate_ipp_ppd",
    "get_printer_store",
    "parse_escpos",
    "parse_zpl",
    "render_document_bytes",
]
