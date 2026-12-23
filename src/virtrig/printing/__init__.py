"""VirtRig Virtual Printing Lab — optional offline printer simulation & rendering subsystem."""

from __future__ import annotations

from virtrig.printing.adapters import (
    EscPosPrinterAdapter,
    TsplPrinterAdapter,
    ZplPrinterAdapter,
    get_printer_store,
)
from virtrig.printing.backends import (
    PillowEscPosBackend,
    PillowTsplBackend,
    PillowZplBackend,
    RenderBackend,
)
from virtrig.printing.barcodes import (
    decode_barcodes_from_image,
    decode_barcodes_from_png,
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
from virtrig.printing.ipp_adapter import IppServerAdapter
from virtrig.printing.ipp_server import (
    IppJobRecord,
    IppJobState,
    IppOperation,
    IppPrinterState,
    IppServerConfig,
    IppStatus,
    VirtualIppServer,
    build_ipp_request_bytes,
    decode_ipp_response,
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
from virtrig.printing.tspl_parser import TsplParsedJob, parse_tspl
from virtrig.printing.zpl_parser import (
    ZplGraphicStore,
    ZplParsedJob,
    ZplStoredGraphic,
    encode_zpl_b64,
    encode_zpl_z64,
    parse_zpl,
    zpl_crc16_ccitt,
)

__all__ = [
    "ColorMode",
    "CupsQueueManager",
    "DecodedBarcode",
    "DiagnosticSeverity",
    "DocumentRenderOptions",
    "EscPosParsedJob",
    "EscPosPrinterAdapter",
    "IppJobRecord",
    "IppJobState",
    "IppOperation",
    "IppPrinterConfig",
    "IppPrinterState",
    "IppProviderInfo",
    "IppServerAdapter",
    "IppServerConfig",
    "IppStatus",
    "MediaConfig",
    "MediaType",
    "Orientation",
    "OsPrintingCapabilities",
    "PillowEscPosBackend",
    "PillowTsplBackend",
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
    "TsplParsedJob",
    "TsplPrinterAdapter",
    "VirtualIppPrinter",
    "VirtualIppServer",
    "VisualDiffResult",
    "ZplGraphicStore",
    "ZplParsedJob",
    "ZplPrinterAdapter",
    "ZplStoredGraphic",
    "build_ipp_request_bytes",
    "build_synthetic_pdf",
    "compare_png_images",
    "decode_barcodes_from_image",
    "decode_barcodes_from_png",
    "decode_ipp_response",
    "detect_ippeveprinter",
    "detect_os_printing_capabilities",
    "discover_ipp_services_ippfind",
    "encode_pwg_raster_page",
    "encode_zpl_b64",
    "encode_zpl_z64",
    "format_os_registration_instructions",
    "generate_ipp_ppd",
    "get_printer_store",
    "parse_escpos",
    "parse_tspl",
    "parse_zpl",
    "render_document_bytes",
    "zpl_crc16_ccitt",
]
