"""Optional barcode generation and independent ``zxing-cpp`` decoding helpers.

All optional printing libraries (``pillow``, ``python-barcode``, ``segno``,
``zxing-cpp``) are imported lazily inside functions so importing ``virtrig`` core
requires zero printing dependencies.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from virtrig.printing.media import DEFAULT_MAX_PIXELS
from virtrig.printing.models import DecodedBarcode, DiagnosticSeverity, RenderDiagnostic

INSTALL_HINT = "Install optional printing support with: pip install 'virtrig[printing]'"


class RasterLimitError(ValueError):
    """A requested raster exceeds the caller's preallocation limit."""

    def diagnostic(self, command: str) -> RenderDiagnostic:
        return RenderDiagnostic(
            severity=DiagnosticSeverity.ERROR,
            code="RASTER_TOO_LARGE",
            command=command,
            message=str(self),
        )


def check_raster(width: int, height: int, max_pixels: int) -> None:
    if width < 1 or height < 1 or width * height > max_pixels:
        raise RasterLimitError(f"Raster {width}x{height} outside max_pixels ({max_pixels}).")


def require_printing_extras() -> tuple[Any, Any, Any, Any]:
    """Import and return ``(PIL.Image, barcode, segno, zxingcpp)`` or raise an actionable error."""
    try:
        import barcode
        import segno
        import zxingcpp
        from PIL import Image
    except ImportError as exc:
        raise ImportError(
            f"VirtRig Virtual Printing Lab requires optional dependencies ({exc}). {INSTALL_HINT}"
        ) from exc
    return Image, barcode, segno, zxingcpp


def render_1d_barcode(
    symbology: str,
    data: str,
    *,
    module_width: int = 2,
    height_px: int = 60,
    quiet_zone_px: int = 10,
    max_pixels: int = DEFAULT_MAX_PIXELS,
) -> Any:
    """Render a crisp 1D barcode (code128, code39, ean13, upca) as an ``L`` PIL Image.

    Uses pure-Python ``python-barcode`` (MIT) bit-pattern encoding directly onto a
    monochrome raster so exact integer pixel module widths are preserved with zero
    anti-aliasing blur, ensuring reliable decoding by independent decoders.
    """
    image_mod, barcode_mod, _, _ = require_printing_extras()
    sym = symbology.lower().strip()
    cls_map = {
        "code128": "code128",
        "gs1_128": "gs1_128",
        "code39": "code39",
        "ean13": "ean13",
        "upca": "upca",
    }
    if sym not in cls_map:
        raise ValueError(f"Unsupported 1D barcode symbology: {symbology!r}")

    bc_cls = barcode_mod.get_barcode_class(cls_map[sym])
    kwargs: dict[str, Any] = {}
    if sym == "code39":
        kwargs["add_checksum"] = False

    # Normalize EAN-13 / UPC-A length (python-barcode computes check digit on 12 / 11 digits)
    clean_data = data.strip()
    if sym == "ean13" and len(clean_data) == 13 and clean_data.isdigit():
        clean_data = clean_data[:12]
    elif sym == "upca" and len(clean_data) == 12 and clean_data.isdigit():
        clean_data = clean_data[:11]

    bc = bc_cls(clean_data, **kwargs)
    code_lines: list[str] = bc.build()
    bits = code_lines[0]

    mod = max(1, int(module_width))
    bar_h = max(16, int(height_px))
    qz = 0 if int(quiet_zone_px) <= 0 else max(mod * 4, int(quiet_zone_px))

    width_px = len(bits) * mod + 2 * qz
    check_raster(width_px, bar_h, max_pixels)
    # Build a single scanline and replicate across bar_h rows (pixel-identical,
    # avoids O(width * height) Python pixel-assignment loop allocations).
    row = bytearray([255]) * width_px
    for idx, bit in enumerate(bits):
        if bit == "1":
            x0 = qz + idx * mod
            row[x0 : x0 + mod] = b"\x00" * mod
    return image_mod.frombytes("L", (width_px, bar_h), bytes(row) * bar_h)


def render_qr_code(
    data: str,
    *,
    scale: int = 4,
    error_correction: str = "M",
    border_modules: int = 4,
    max_pixels: int = DEFAULT_MAX_PIXELS,
) -> Any:
    """Render an ISO/IEC 18004 QR code via ``segno`` (BSD-3-Clause) as an ``L`` PIL Image."""
    image_mod, _, segno_mod, _ = require_printing_extras()
    ecc = error_correction.lower() if error_correction.upper() in ("L", "M", "Q", "H") else "m"
    qr = segno_mod.make(data, error=ecc, micro=False)
    scale = max(1, int(scale))
    border = max(4, int(border_modules))
    width, height = qr.symbol_size(scale=scale, border=border)
    check_raster(width, height, max_pixels)
    buf = BytesIO()
    qr.save(buf, kind="png", scale=scale, border=border)
    buf.seek(0)
    with image_mod.open(buf, formats=["PNG"]) as opened:
        return opened.convert("L")


def render_datamatrix(
    data: str,
    *,
    scale: int = 4,
    quiet_zone_px: int = 8,
    max_pixels: int = DEFAULT_MAX_PIXELS,
) -> Any:
    """Render a Data Matrix 2D symbol via ``zxing-cpp`` (Apache-2.0) as an ``L`` PIL Image."""
    image_mod, _, _, zxing_mod = require_printing_extras()
    bc = zxing_mod.create_barcode(data, zxing_mod.BarcodeFormat.DataMatrix)
    # Generated symbols have inclusive module coordinates and the ZXing
    # renderer adds one quiet module to each edge, including rectangular codes.
    scale = max(2, int(scale))
    qz = max(4, int(quiet_zone_px))
    corner = bc.position.bottom_right
    check_raster((corner.x + 3) * scale + 2 * qz, (corner.y + 3) * scale + 2 * qz, max_pixels)
    arr = zxing_mod.write_barcode_to_image(bc, scale=scale)
    raw_img = image_mod.fromarray(arr)
    try:
        gray_img = raw_img.convert("L")
    finally:
        raw_img.close()
    try:
        canvas = image_mod.new("L", (gray_img.width + 2 * qz, gray_img.height + 2 * qz), 255)
        canvas.paste(gray_img, (qz, qz))
        return canvas
    finally:
        gray_img.close()


def decode_barcodes_from_image(pil_image: Any) -> list[DecodedBarcode]:
    """Independently decode all 1D/2D barcodes from a PIL image using ``zxing-cpp``."""
    _, _, _, zxing_mod = require_printing_extras()
    results = zxing_mod.read_barcodes(pil_image)
    decoded: list[DecodedBarcode] = []
    for item in results:
        pos_box: tuple[int, int, int, int] | None = None
        if getattr(item, "position", None) is not None:
            p = item.position
            xs = [p.top_left.x, p.top_right.x, p.bottom_right.x, p.bottom_left.x]
            ys = [p.top_left.y, p.top_right.y, p.bottom_right.y, p.bottom_left.y]
            pos_box = (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)))
        ct_obj = getattr(item, "content_type", None)
        ct_name = str(ct_obj.name) if ct_obj is not None and hasattr(ct_obj, "name") else None
        sym_id_raw = getattr(item, "symbology_identifier", None)
        sym_id = str(sym_id_raw) if sym_id_raw else None
        decoded.append(
            DecodedBarcode(
                format_name=str(item.format.name),
                text=str(item.text),
                position=pos_box,
                content_type=ct_name,
                symbology_identifier=sym_id,
            )
        )
    return decoded


def decode_barcodes_from_png(png_bytes: bytes) -> list[DecodedBarcode]:
    """Independently decode all 1D/2D barcodes from PNG bytes using ``zxing-cpp``."""
    image_mod, _, _, _ = require_printing_extras()
    with image_mod.open(BytesIO(png_bytes), formats=["PNG"]) as img:
        gray = img.convert("L")
        try:
            return decode_barcodes_from_image(gray)
        finally:
            gray.close()
