"""Offline, process-isolated physical document rendering for driverless IPP printing.

Supports:
    - ``application/pdf`` via Google PDFium (``pypdfium2``, Apache-2.0 / BSD-3-Clause)
    - ``image/jpeg`` and ``image/png`` via Pillow (MIT-CMU)
    - ``image/pwg-raster`` via deterministic PWG 5102.4 ``RaS2`` header + PackBits decoder
    - ``text/plain`` via Pillow paginated sheet renderer
    - Explicit safe rejection of ``application/postscript`` (never executes Ghostscript)

All untrusted document inputs are bounded by ``SecurityLimits`` (``max_job_bytes``,
``max_pages_per_job``, ``max_pixels``, ``max_render_seconds``) and executed inside an
isolated worker subprocess by default.
"""

from __future__ import annotations

import base64
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from io import BytesIO
from pathlib import Path
from typing import Any

from virtrig.printing.media import MM_PER_INCH, MediaConfig, Orientation
from virtrig.printing.models import (
    DiagnosticSeverity,
    PrinterStatus,
    PrintJob,
    RenderCompleteness,
    RenderDiagnostic,
    RenderedPage,
    SecurityLimits,
)

PT_PER_INCH = 72.0
MM_PER_PT = MM_PER_INCH / PT_PER_INCH

_PROXY_ENV_KEYS: frozenset[str] = frozenset({"http_proxy", "https_proxy", "all_proxy", "no_proxy"})


def require_ipp_render_extras() -> tuple[Any, Any]:
    """Import and return ``(PIL.Image, pypdfium2)`` or raise an actionable install error."""
    missing: list[str] = []
    image_mod: Any = None
    pdfium_mod: Any = None
    try:
        from PIL import Image as pil_image

        image_mod = pil_image
    except ImportError:
        missing.append("pillow")
    try:
        import pypdfium2 as pdfium_pkg

        pdfium_mod = pdfium_pkg
    except ImportError:
        missing.append("pypdfium2")
    if missing:
        joined = ", ".join(missing)
        raise RuntimeError(
            f"Optional driverless IPP rendering dependencies missing ({joined}). "
            'Install them with `pip install "virtrig[printing-ipp]"`.'
        )
    return image_mod, pdfium_mod


class ColorMode(StrEnum):
    """Requested output color mode for document rendering."""

    AUTO = "auto"
    COLOR = "color"
    MONOCHROME = "monochrome"


@dataclass(frozen=True)
class DocumentRenderOptions:
    """Rendering parameters derived from IPP job attributes or direct SDK calls."""

    media: MediaConfig | None = None
    dpi: int = 150
    orientation: Orientation | None = None
    color_mode: ColorMode = ColorMode.AUTO
    copies: int = 1
    job_name: str = ""
    isolate_process: bool = True


@dataclass(frozen=True)
class SyntheticPdfPage:
    """Specification for generating a synthetic multi-page vector PDF page."""

    width_mm: float
    height_mm: float
    title: str
    lines: tuple[str, ...] = ()
    accent_rgb: tuple[float, float, float] = (0.12, 0.36, 0.72)
    grayscale: bool = False


def _pdf_escape(text: str) -> str:
    """Escape ASCII text for a PDF literal string."""
    ascii_safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_synthetic_pdf(pages: Sequence[SyntheticPdfPage]) -> bytes:
    """Build a valid, deterministic PDF 1.4 document with exact MediaBox page sizes.

    Uses standard Type1 Helvetica fonts and vector graphics only, requiring zero
    third-party PDF writer dependencies. Every page's ``/MediaBox`` matches the
    exact physical dimensions in PDF points (``mm * 72 / 25.4``).
    """
    if not pages:
        raise ValueError("build_synthetic_pdf requires at least one page")

    objects: list[bytes] = []

    def _add_obj(payload: bytes) -> int:
        objects.append(payload)
        return len(objects)

    # Reserve 1: Catalog, 2: Pages, 3: Font Helvetica, 4: Font Helvetica-Bold
    _add_obj(b"")
    _add_obj(b"")
    font_regular_id = _add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    font_bold_id = _add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )

    page_ids: list[int] = []
    for idx, spec in enumerate(pages, start=1):
        w_pt = round(spec.width_mm / MM_PER_PT, 2)
        h_pt = round(spec.height_mm / MM_PER_PT, 2)
        margin = 28.0
        banner_h = 34.0
        r, g, b = spec.accent_rgb
        if spec.grayscale:
            lum = round(0.299 * r + 0.587 * g + 0.114 * b, 3)
            fill_cmd = f"{lum} g"
            border_cmd = "0.25 G"
            text_rgb = "0.0 g"
            banner_text = "1.0 g"
        else:
            fill_cmd = f"{r:.3f} {g:.3f} {b:.3f} rg"
            border_cmd = f"{r:.3f} {g:.3f} {b:.3f} RG"
            text_rgb = "0.08 0.08 0.10 rg"
            banner_text = "1.0 1.0 1.0 rg"

        cmds: list[str] = [
            "1.0 w",
            border_cmd,
            f"{margin:.2f} {margin:.2f} {max(10.0, w_pt - 2 * margin):.2f} "
            f"{max(10.0, h_pt - 2 * margin):.2f} re S",
            fill_cmd,
            f"{margin:.2f} {h_pt - margin - banner_h:.2f} "
            f"{max(10.0, w_pt - 2 * margin):.2f} {banner_h:.2f} re f",
            "BT",
            f"/F2 14 Tf {banner_text}",
            f"{margin + 10.0:.2f} {h_pt - margin - 22.0:.2f} Td",
            f"({_pdf_escape(spec.title)}) Tj",
            "ET",
        ]

        y_cursor = h_pt - margin - banner_h - 24.0
        meta_line = (
            f"Page {idx}/{len(pages)} | Physical Size: "
            f"{spec.width_mm:.1f} x {spec.height_mm:.1f} mm ({w_pt:.1f} x {h_pt:.1f} pt)"
        )
        all_lines = (meta_line, *spec.lines)
        for line_i, line in enumerate(all_lines):
            if y_cursor < margin + 16.0:
                break
            font_ref = "/F2 10 Tf" if line_i == 0 else "/F1 11 Tf"
            cmds.extend(
                [
                    "BT",
                    f"{font_ref} {text_rgb}",
                    f"{margin + 10.0:.2f} {y_cursor:.2f} Td",
                    f"({_pdf_escape(line)}) Tj",
                    "ET",
                ]
            )
            y_cursor -= 18.0

        stream_bytes = ("\n".join(cmds) + "\n").encode("ascii")
        content_id = _add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"endstream"
        )
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 {w_pt:.2f} {h_pt:.2f}] "
            f"/Resources << /Font << /F1 {font_regular_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_ids.append(_add_obj(page_dict))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj_num, payload in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{obj_num} 0 obj\n".encode("ascii"))
        out.extend(payload)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


def encode_pwg_raster_page(
    rgb_bytes: bytes,
    width: int,
    height: int,
    *,
    dpi: int = 150,
    grayscale: bool = False,
) -> bytes:
    """Encode a single RGB or grayscale bitmap into PWG 5102.4 ``RaS2`` PWG Raster format.

    Useful for generating deterministic synthetic ``image/pwg-raster`` test jobs.
    """
    bpp_bytes = 1 if grayscale else 3
    expected_len = width * height * bpp_bytes
    if len(rgb_bytes) != expected_len:
        raise ValueError(f"Expected {expected_len} pixel bytes, got {len(rgb_bytes)}")

    header = bytearray(1796)
    struct.pack_into(">II", header, 276, dpi, dpi)  # HWResolution
    struct.pack_into(">I", header, 372, width)  # cupsWidth
    struct.pack_into(">I", header, 376, height)  # cupsHeight
    struct.pack_into(">I", header, 384, 8)  # cupsBitsPerColor
    struct.pack_into(">I", header, 388, 8 * bpp_bytes)  # cupsBitsPerPixel
    struct.pack_into(">I", header, 392, width * bpp_bytes)  # cupsBytesPerLine
    struct.pack_into(">I", header, 400, 18 if grayscale else 19)  # sGray=18, sRGB=19

    out = bytearray(b"RaS2")
    out.extend(header)
    stride = width * bpp_bytes
    for row in range(height):
        out.append(0)  # repeat line 1 time (0 + 1)
        row_data = rgb_bytes[row * stride : (row + 1) * stride]
        px_idx = 0
        while px_idx < width:
            # Literal run of up to 128 pixels
            run_len = min(128, width - px_idx)
            out.append(257 - run_len)
            start = px_idx * bpp_bytes
            out.extend(row_data[start : start + run_len * bpp_bytes])
            px_idx += run_len
    return bytes(out)


def _require_pillow() -> Any:
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - optional extra guard
        raise ImportError(
            "Pillow is required for document rendering. "
            'Install: pip install "virtrig[printing-ipp]"'
        ) from exc
    return Image


def _require_pypdfium2() -> Any:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:  # pragma: no cover - optional extra guard
        raise ImportError(
            "pypdfium2 is required for offline PDF rendering. "
            'Install optional extra: pip install "virtrig[printing-ipp]"'
        ) from exc
    return pdfium


def _apply_orientation_and_color(
    pil_img: Any,
    *,
    width_mm: float,
    height_mm: float,
    orientation: Orientation | None,
    color_mode: ColorMode,
) -> tuple[Any, float, float]:
    image_mod = _require_pillow()
    img = pil_img
    if orientation == Orientation.LANDSCAPE and img.height > img.width:
        rotated = img.transpose(image_mod.Transpose.ROTATE_270)
        if rotated is not img:
            img.close()
        img = rotated
        width_mm, height_mm = height_mm, width_mm
    elif orientation == Orientation.PORTRAIT and img.width > img.height:
        rotated = img.transpose(image_mod.Transpose.ROTATE_90)
        if rotated is not img:
            img.close()
        img = rotated
        width_mm, height_mm = height_mm, width_mm

    if color_mode == ColorMode.MONOCHROME:
        if img.mode != "L":
            converted = img.convert("L")
            img.close()
            img = converted
    elif img.mode not in ("RGB", "L"):
        converted = img.convert("RGB")
        img.close()
        img = converted
    return img, width_mm, height_mm


def _render_pdf_in_process(
    raw_bytes: bytes,
    options: DocumentRenderOptions,
    limits: SecurityLimits,
) -> tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness]:
    pdfium = _require_pypdfium2()
    diagnostics: list[RenderDiagnostic] = []
    pages: list[RenderedPage] = []

    try:
        doc = pdfium.PdfDocument(raw_bytes)
    except Exception as exc:
        diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.ERROR,
                code="PDF_LOAD_ERROR",
                message=f"Failed to parse PDF document: {exc}",
            )
        )
        return [], diagnostics, RenderCompleteness.FAILED

    try:
        total_pages = len(doc)
        if total_pages == 0:
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="EMPTY_DOCUMENT",
                    message="PDF document contains 0 pages.",
                )
            )
            return [], diagnostics, RenderCompleteness.FAILED

        pages_to_render = total_pages
        completeness = RenderCompleteness.COMPLETE
        if total_pages > limits.max_pages_per_job:
            pages_to_render = limits.max_pages_per_job
            completeness = RenderCompleteness.PARTIAL
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="PAGE_LIMIT_EXCEEDED",
                    message=(
                        f"PDF has {total_pages} pages; truncated to "
                        f"max_pages_per_job={limits.max_pages_per_job}."
                    ),
                )
            )

        scale = options.dpi / PT_PER_INCH
        cumulative_pixels = 0
        for idx in range(pages_to_render):
            page = doc[idx]
            try:
                w_pt, h_pt = page.get_size()
                width_mm = round(float(w_pt) * MM_PER_PT, 2)
                height_mm = round(float(h_pt) * MM_PER_PT, 2)
                est_px = round(w_pt * scale) * round(h_pt * scale)
                if est_px > limits.max_pixels:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="MAX_PIXELS_EXCEEDED",
                            message=(
                                f"Page {idx + 1} at {options.dpi} DPI requires ~{est_px} pixels, "
                                f"exceeding max_pixels={limits.max_pixels}."
                            ),
                        )
                    )
                    return pages, diagnostics, RenderCompleteness.FAILED
                if cumulative_pixels + est_px > limits.max_total_pixels_per_job:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="MAX_TOTAL_PIXELS_EXCEEDED",
                            message=(
                                f"Cumulative job pixels ({cumulative_pixels + est_px}) exceed "
                                f"max_total_pixels_per_job={limits.max_total_pixels_per_job}."
                            ),
                        )
                    )
                    return pages, diagnostics, RenderCompleteness.FAILED
                cumulative_pixels += est_px

                bitmap = page.render(scale=scale)
                try:
                    pil_img = bitmap.to_pil()
                finally:
                    bitmap.close()

                extracted: tuple[str, ...] = ()
                try:
                    textpage = page.get_textpage()
                    try:
                        raw_text = textpage.get_text_bounded() or ""
                    finally:
                        textpage.close()
                    extracted = tuple(
                        line.strip() for line in raw_text.splitlines() if line.strip()
                    )
                except Exception:
                    extracted = ()

                pil_img, out_w_mm, out_h_mm = _apply_orientation_and_color(
                    pil_img,
                    width_mm=width_mm,
                    height_mm=height_mm,
                    orientation=options.orientation,
                    color_mode=options.color_mode,
                )

                try:
                    buf = BytesIO()
                    pil_img.save(buf, format="PNG", dpi=(options.dpi, options.dpi))
                    pages.append(
                        RenderedPage(
                            page_index=idx,
                            width_px=pil_img.width,
                            height_px=pil_img.height,
                            dpi=options.dpi,
                            width_mm=out_w_mm,
                            height_mm=out_h_mm,
                            png_bytes=buf.getvalue(),
                            clipped=False,
                            extracted_texts=extracted,
                        )
                    )
                finally:
                    pil_img.close()
            finally:
                page.close()
    finally:
        doc.close()

    return pages, diagnostics, completeness


def _render_image_in_process(
    raw_bytes: bytes,
    options: DocumentRenderOptions,
    limits: SecurityLimits,
    *,
    allowed_formats: tuple[str, ...] = ("PNG", "JPEG"),
) -> tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness]:
    image_mod = _require_pillow()
    image_mod.MAX_IMAGE_PIXELS = limits.max_pixels
    diagnostics: list[RenderDiagnostic] = []
    try:
        with image_mod.open(BytesIO(raw_bytes), formats=list(allowed_formats)) as opened:
            opened.load()
            if opened.width * opened.height > limits.max_pixels:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="MAX_PIXELS_EXCEEDED",
                        message=(
                            f"Image {opened.width}x{opened.height} exceeds "
                            f"max_pixels={limits.max_pixels}."
                        ),
                    )
                )
                return [], diagnostics, RenderCompleteness.FAILED
            dpi_info = opened.info.get("dpi")
            dpi = (
                round(dpi_info[0])
                if isinstance(dpi_info, tuple) and len(dpi_info) >= 1 and dpi_info[0] >= 72
                else options.dpi
            )
            width_mm = round(opened.width * MM_PER_INCH / dpi, 2)
            height_mm = round(opened.height * MM_PER_INCH / dpi, 2)
            img, out_w_mm, out_h_mm = _apply_orientation_and_color(
                opened.copy(),
                width_mm=width_mm,
                height_mm=height_mm,
                orientation=options.orientation,
                color_mode=options.color_mode,
            )
            try:
                buf = BytesIO()
                img.save(buf, format="PNG", dpi=(dpi, dpi))
                return (
                    [
                        RenderedPage(
                            page_index=0,
                            width_px=img.width,
                            height_px=img.height,
                            dpi=dpi,
                            width_mm=out_w_mm,
                            height_mm=out_h_mm,
                            png_bytes=buf.getvalue(),
                        )
                    ],
                    diagnostics,
                    RenderCompleteness.COMPLETE,
                )
            finally:
                img.close()
    except Exception as exc:
        diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.ERROR,
                code="IMAGE_DECODE_ERROR",
                message=f"Failed to decode image document: {exc}",
            )
        )
        return [], diagnostics, RenderCompleteness.FAILED


def _render_pwg_raster_in_process(
    raw_bytes: bytes,
    options: DocumentRenderOptions,
    limits: SecurityLimits,
) -> tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness]:
    """Deterministic PWG 5102.4 ``RaS2`` header + PackBits RLE decoder."""
    image_mod = _require_pillow()
    diagnostics: list[RenderDiagnostic] = []
    if len(raw_bytes) < 4 + 1796:
        diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.ERROR,
                code="INVALID_PWG_RASTER",
                message="PWG Raster stream is shorter than the 1800-byte header.",
            )
        )
        return [], diagnostics, RenderCompleteness.FAILED

    sync = raw_bytes[:4]
    if sync == b"RaS2":
        endian = ">"
    elif sync == b"2SaR":
        endian = "<"
    else:
        diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.ERROR,
                code="INVALID_PWG_RASTER",
                message=f"Unexpected PWG Raster sync word: {sync!r}",
            )
        )
        return [], diagnostics, RenderCompleteness.FAILED

    pos = 4
    pages: list[RenderedPage] = []
    completeness = RenderCompleteness.COMPLETE
    data_len = len(raw_bytes)
    cumulative_pixels = 0

    while pos + 1796 <= data_len:
        if len(pages) >= limits.max_pages_per_job:
            completeness = RenderCompleteness.PARTIAL
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="PAGE_LIMIT_EXCEEDED",
                    message=(
                        f"PWG Raster truncated at max_pages_per_job={limits.max_pages_per_job}."
                    ),
                )
            )
            break

        hdr = raw_bytes[pos : pos + 1796]
        pos += 1796
        x_dpi, y_dpi = struct.unpack_from(f"{endian}II", hdr, 276)
        width = struct.unpack_from(f"{endian}I", hdr, 372)[0]
        height = struct.unpack_from(f"{endian}I", hdr, 376)[0]
        bpc = struct.unpack_from(f"{endian}I", hdr, 384)[0]
        bpp = struct.unpack_from(f"{endian}I", hdr, 388)[0]
        color_space = struct.unpack_from(f"{endian}I", hdr, 400)[0]

        if width == 0 or height == 0 or width * height > limits.max_pixels:
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="MAX_PIXELS_EXCEEDED",
                    message=(
                        f"PWG Raster page dimensions {width}x{height} invalid or exceed "
                        f"max_pixels={limits.max_pixels}."
                    ),
                )
            )
            return pages, diagnostics, RenderCompleteness.FAILED
        if cumulative_pixels + (width * height) > limits.max_total_pixels_per_job:
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="MAX_TOTAL_PIXELS_EXCEEDED",
                    message=(
                        f"Cumulative PWG Raster pixels ({cumulative_pixels + width * height}) "
                        f"exceed max_total_pixels_per_job={limits.max_total_pixels_per_job}."
                    ),
                )
            )
            return pages, diagnostics, RenderCompleteness.FAILED
        cumulative_pixels += width * height

        if bpc != 8 or bpp not in (8, 24):
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="UNSUPPORTED_PWG_RASTER_MODE",
                    message=f"Unsupported PWG Raster bit depth: bpc={bpc}, bpp={bpp}.",
                )
            )
            return pages, diagnostics, RenderCompleteness.FAILED

        bytes_per_px = bpp // 8
        row_bytes = width * bytes_per_px
        raster = bytearray()
        y = 0
        while y < height:
            if pos >= data_len:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="TRUNCATED_PWG_RASTER",
                        message="PWG Raster stream ended unexpectedly mid-page.",
                    )
                )
                return pages, diagnostics, RenderCompleteness.FAILED
            line_repeat = raw_bytes[pos] + 1
            pos += 1
            line = bytearray()
            while len(line) < row_bytes:
                if pos >= data_len:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="TRUNCATED_PWG_RASTER",
                            message="PWG Raster PackBits stream truncated.",
                        )
                    )
                    return pages, diagnostics, RenderCompleteness.FAILED
                ctrl = raw_bytes[pos]
                pos += 1
                if ctrl <= 127:
                    count = ctrl + 1
                    if pos + bytes_per_px > data_len:
                        return pages, diagnostics, RenderCompleteness.FAILED
                    px = raw_bytes[pos : pos + bytes_per_px]
                    pos += bytes_per_px
                    line.extend(px * count)
                else:
                    count = 257 - ctrl
                    byte_count = count * bytes_per_px
                    if pos + byte_count > data_len:
                        return pages, diagnostics, RenderCompleteness.FAILED
                    line.extend(raw_bytes[pos : pos + byte_count])
                    pos += byte_count
            if len(line) > row_bytes:
                del line[row_bytes:]
            for _ in range(min(line_repeat, height - y)):
                raster.extend(line)
                y += 1

        mode = "L" if bytes_per_px == 1 else "RGB"
        img = image_mod.frombytes(mode, (width, height), bytes(raster))
        if color_space == 3 and mode == "L":  # PWG K (black=255) -> invert to sGray
            from PIL import ImageOps

            inv_img = ImageOps.invert(img)
            img.close()
            img = inv_img

        dpi = x_dpi if x_dpi >= 72 else options.dpi
        y_res = y_dpi if y_dpi >= 72 else dpi
        width_mm = round(width * MM_PER_INCH / dpi, 2)
        height_mm = round(height * MM_PER_INCH / y_res, 2)
        img, out_w_mm, out_h_mm = _apply_orientation_and_color(
            img,
            width_mm=width_mm,
            height_mm=height_mm,
            orientation=options.orientation,
            color_mode=options.color_mode,
        )
        try:
            buf = BytesIO()
            img.save(buf, format="PNG", dpi=(dpi, dpi))
            pages.append(
                RenderedPage(
                    page_index=len(pages),
                    width_px=img.width,
                    height_px=img.height,
                    dpi=dpi,
                    width_mm=out_w_mm,
                    height_mm=out_h_mm,
                    png_bytes=buf.getvalue(),
                )
            )
        finally:
            img.close()

    return pages, diagnostics, completeness


def _render_text_in_process(
    raw_bytes: bytes,
    options: DocumentRenderOptions,
    limits: SecurityLimits,
) -> tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness]:
    image_mod = _require_pillow()
    from PIL import ImageDraw, ImageFont

    media = options.media or MediaConfig.preset("a4", dpi=options.dpi)
    if options.orientation is not None and media.orientation != options.orientation:
        media = media.model_copy(update={"orientation": options.orientation})

    if media.width_dots * media.height_dots > limits.max_pixels:
        return (
            [],
            [
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="MAX_PIXELS_EXCEEDED",
                    message=(
                        f"Text page {media.width_dots}x{media.height_dots} exceeds "
                        f"max_pixels={limits.max_pixels}."
                    ),
                )
            ],
            RenderCompleteness.FAILED,
        )

    text = raw_bytes.decode("utf-8", errors="replace")
    all_lines = text.splitlines() or [""]
    font = ImageFont.load_default()
    line_height = max(14, round(options.dpi * 0.14))
    left, top, right, bottom = media.printable_box_dots
    lines_per_page = max(1, (bottom - top) // line_height)

    pages: list[RenderedPage] = []
    diagnostics: list[RenderDiagnostic] = []
    completeness = RenderCompleteness.COMPLETE
    mode = "L" if options.color_mode == ColorMode.MONOCHROME else "RGB"
    bg = 255 if mode == "L" else (255, 255, 255)
    fg = 0 if mode == "L" else (15, 15, 15)

    for start in range(0, len(all_lines), lines_per_page):
        if len(pages) >= limits.max_pages_per_job:
            completeness = RenderCompleteness.PARTIAL
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="PAGE_LIMIT_EXCEEDED",
                    message=(
                        f"Text document truncated at max_pages_per_job={limits.max_pages_per_job}."
                    ),
                )
            )
            break
        chunk = all_lines[start : start + lines_per_page]
        img = image_mod.new(mode, (media.width_dots, media.height_dots), bg)
        try:
            draw = ImageDraw.Draw(img)
            y = top
            clipped = False
            for line in chunk:
                bbox = draw.textbbox((left, y), line, font=font)
                if bbox[2] > right:
                    clipped = True
                draw.text((left, y), line, fill=fg, font=font)
                y += line_height
            buf = BytesIO()
            img.save(buf, format="PNG", dpi=(media.effective_dpi, media.effective_dpi))
            pages.append(
                RenderedPage(
                    page_index=len(pages),
                    width_px=img.width,
                    height_px=img.height,
                    dpi=media.effective_dpi,
                    width_mm=media.effective_width_mm,
                    height_mm=media.effective_height_mm,
                    png_bytes=buf.getvalue(),
                    clipped=clipped,
                    extracted_texts=tuple(line.strip() for line in chunk if line.strip()),
                )
            )
        finally:
            img.close()
        if clipped:
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="CONTENT_CLIPPED",
                    message=f"Text extended past printable right margin on page {len(pages)}.",
                )
            )

    return pages, diagnostics, completeness


def _detect_content_type(raw_bytes: bytes, declared_type: str) -> str:
    norm = declared_type.split(";", 1)[0].strip().lower()
    if norm and norm != "application/octet-stream":
        return norm
    if raw_bytes.startswith(b"%PDF-"):
        return "application/pdf"
    if raw_bytes.startswith((b"RaS2", b"2SaR")):
        return "image/pwg-raster"
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw_bytes.startswith(b"%!PS-Adobe"):
        return "application/postscript"
    return "text/plain"


def render_document_in_process(
    raw_bytes: bytes,
    content_type: str,
    *,
    device_id: str = "ipp-printer",
    job_id: str = "ipp-job-1",
    limits: SecurityLimits | None = None,
    options: DocumentRenderOptions | None = None,
) -> PrintJob:
    """Render an IPP document payload in-process (used directly or inside the isolated worker)."""
    lim = limits or SecurityLimits()
    opts = options or DocumentRenderOptions()
    media = opts.media or MediaConfig.preset("a4", dpi=opts.dpi)
    t0 = time.perf_counter()

    if len(raw_bytes) > lim.max_job_bytes:
        return PrintJob(
            job_id=job_id,
            device_id=device_id,
            language="ipp",
            backend_name="document_renderer",
            media=media,
            raw_bytes=raw_bytes[: min(len(raw_bytes), 4096)],
            completeness=RenderCompleteness.FAILED,
            copies=min(max(1, opts.copies), lim.max_copies_per_job),
            diagnostics=[
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="MAX_JOB_BYTES_EXCEEDED",
                    message=(
                        f"Document size ({len(raw_bytes)} B) exceeds "
                        f"max_job_bytes ({lim.max_job_bytes} B)."
                    ),
                )
            ],
            render_duration_ms=(time.perf_counter() - t0) * 1000.0,
        )

    effective_type = _detect_content_type(raw_bytes, content_type)
    diagnostics: list[RenderDiagnostic] = []
    copies = max(1, opts.copies)
    if copies > lim.max_copies_per_job:
        diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.WARNING,
                code="COPIES_CLAMPED",
                message=(
                    f"Requested copies ({copies}) clamped to "
                    f"max_copies_per_job ({lim.max_copies_per_job})."
                ),
            )
        )
        copies = lim.max_copies_per_job

    backend_name = "document_renderer"
    if effective_type == "application/pdf":
        backend_name = "pypdfium2"
        pages, sub_diags, completeness = _render_pdf_in_process(raw_bytes, opts, lim)
    elif effective_type in ("image/jpeg", "image/png"):
        backend_name = "pillow_image"
        allowed_fmts = ("PNG",) if effective_type == "image/png" else ("JPEG",)
        pages, sub_diags, completeness = _render_image_in_process(
            raw_bytes, opts, lim, allowed_formats=allowed_fmts
        )
    elif effective_type == "image/pwg-raster":
        backend_name = "pwg_raster"
        pages, sub_diags, completeness = _render_pwg_raster_in_process(raw_bytes, opts, lim)
    elif effective_type == "text/plain":
        backend_name = "pillow_text"
        pages, sub_diags, completeness = _render_text_in_process(raw_bytes, opts, lim)
    else:
        pages = []
        sub_diags = [
            RenderDiagnostic(
                severity=DiagnosticSeverity.ERROR,
                code="UNSUPPORTED_FORMAT",
                command=effective_type,
                message=(
                    f"Document format {effective_type!r} is intentionally not executed by "
                    "VirtRig's safe offline renderer."
                ),
            )
        ]
        completeness = RenderCompleteness.FAILED

    diagnostics.extend(sub_diags)
    if pages:
        first = pages[0]
        resolved_media = MediaConfig(
            name=media.name,
            width_mm=max(6.0, min(420.0, first.width_mm)),
            height_mm=max(6.0, min(2000.0, first.height_mm)),
            dpi=max(72, min(1200, first.dpi)),
            media_type=media.media_type,
            orientation=Orientation.PORTRAIT,
            margin_left_mm=0.0,
            margin_right_mm=0.0,
            margin_top_mm=0.0,
            margin_bottom_mm=0.0,
            gap_mm=0.0,
        )
    else:
        resolved_media = media

    return PrintJob(
        job_id=job_id,
        device_id=device_id,
        language="ipp",
        backend_name=backend_name,
        media=resolved_media,
        raw_bytes=raw_bytes,
        completeness=completeness,
        printer_status_at_ingest=PrinterStatus.READY,
        copies=copies,
        pages=pages,
        diagnostics=diagnostics,
        render_duration_ms=(time.perf_counter() - t0) * 1000.0,
    )


def render_document_bytes(
    raw_bytes: bytes,
    content_type: str,
    *,
    device_id: str = "ipp-printer",
    job_id: str = "ipp-job-1",
    limits: SecurityLimits | None = None,
    options: DocumentRenderOptions | None = None,
    cancel_event: threading.Event | None = None,
) -> PrintJob:
    """Safely render an untrusted document payload, using an isolated subprocess by default."""
    lim = limits or SecurityLimits()
    opts = options or DocumentRenderOptions()
    if cancel_event is not None and cancel_event.is_set():
        media = opts.media or MediaConfig.preset("a4", dpi=opts.dpi)
        return PrintJob(
            job_id=job_id,
            device_id=device_id,
            language="ipp",
            backend_name="isolated_render_worker",
            media=media,
            raw_bytes=b"",
            completeness=RenderCompleteness.FAILED,
            copies=min(max(1, opts.copies), lim.max_copies_per_job),
            diagnostics=[
                RenderDiagnostic(
                    severity=DiagnosticSeverity.INFO,
                    code="RENDER_CANCELED",
                    message="Document rendering canceled before start.",
                )
            ],
        )
    if len(raw_bytes) > lim.max_job_bytes or not opts.isolate_process:
        return render_document_in_process(
            raw_bytes,
            content_type,
            device_id=device_id,
            job_id=job_id,
            limits=lim,
            options=opts,
        )

    t0 = time.perf_counter()
    media = opts.media or MediaConfig.preset("a4", dpi=opts.dpi)
    with tempfile.TemporaryDirectory(prefix="virtrig_render_") as tmp_str:
        tmp = Path(tmp_str)
        if os.name != "nt":
            os.chmod(tmp, 0o700)
        doc_path = tmp / "input.bin"
        req_path = tmp / "request.json"
        resp_path = tmp / "response.json"
        doc_path.write_bytes(raw_bytes)
        req_payload = {
            "doc_path": str(doc_path),
            "content_type": content_type,
            "device_id": device_id,
            "job_id": job_id,
            "limits": lim.model_dump(mode="json"),
            "options": {
                "media": media.model_dump(mode="json"),
                "dpi": opts.dpi,
                "orientation": opts.orientation.value if opts.orientation else None,
                "color_mode": opts.color_mode.value,
                "copies": opts.copies,
                "job_name": opts.job_name,
            },
        }
        req_path.write_text(json.dumps(req_payload), encoding="utf-8")

        clean_env = {k: v for k, v in os.environ.items() if k.lower() not in _PROXY_ENV_KEYS}
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "virtrig.printing._render_worker",
                str(req_path),
                str(resp_path),
            ],
            # The bounded response file is the worker protocol. Native library
            # output is untrusted and must not be accumulated in the parent.
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=clean_env,
        )
        deadline = time.monotonic() + lim.max_render_seconds
        timed_out = False
        canceled = False
        try:
            while proc.poll() is None:
                if cancel_event is not None and cancel_event.is_set():
                    canceled = True
                    break
                if time.monotonic() >= deadline:
                    timed_out = True
                    break
                if cancel_event is not None:
                    cancel_event.wait(timeout=0.02)
                else:
                    time.sleep(0.02)
            if canceled or timed_out:
                proc.terminate()
                try:
                    proc.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2.0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=2.0)

        if canceled:
            return PrintJob(
                job_id=job_id,
                device_id=device_id,
                language="ipp",
                backend_name="isolated_render_worker",
                media=media,
                raw_bytes=b"",
                completeness=RenderCompleteness.FAILED,
                copies=min(max(1, opts.copies), lim.max_copies_per_job),
                diagnostics=[
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.INFO,
                        code="RENDER_CANCELED",
                        message="Isolated document renderer terminated due to job cancellation.",
                    )
                ],
                render_duration_ms=(time.perf_counter() - t0) * 1000.0,
            )

        if timed_out:
            return PrintJob(
                job_id=job_id,
                device_id=device_id,
                language="ipp",
                backend_name="isolated_render_worker",
                media=media,
                raw_bytes=raw_bytes,
                completeness=RenderCompleteness.FAILED,
                copies=min(max(1, opts.copies), lim.max_copies_per_job),
                diagnostics=[
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="RENDER_TIMEOUT",
                        message=(
                            f"Isolated document renderer exceeded "
                            f"max_render_seconds={lim.max_render_seconds}s and was terminated."
                        ),
                    )
                ],
                render_duration_ms=(time.perf_counter() - t0) * 1000.0,
            )

        if proc.returncode != 0 or not resp_path.exists():
            return PrintJob(
                job_id=job_id,
                device_id=device_id,
                language="ipp",
                backend_name="isolated_render_worker",
                media=media,
                raw_bytes=raw_bytes,
                completeness=RenderCompleteness.FAILED,
                copies=min(max(1, opts.copies), lim.max_copies_per_job),
                diagnostics=[
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="RENDER_WORKER_ERROR",
                        message=f"Isolated render worker failed (exit code {proc.returncode}).",
                    )
                ],
                render_duration_ms=(time.perf_counter() - t0) * 1000.0,
            )

        max_resp_bytes = max(8 * 1024 * 1024, lim.max_store_bytes * 2)
        resp_size = resp_path.stat().st_size
        if resp_size > max_resp_bytes:
            return PrintJob(
                job_id=job_id,
                device_id=device_id,
                language="ipp",
                backend_name="isolated_render_worker",
                media=media,
                raw_bytes=raw_bytes,
                completeness=RenderCompleteness.FAILED,
                copies=min(max(1, opts.copies), lim.max_copies_per_job),
                diagnostics=[
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="RENDER_OUTPUT_TOO_LARGE",
                        message=(
                            f"Isolated render worker output ({resp_size} B) exceeded "
                            f"limit ({max_resp_bytes} B)."
                        ),
                    )
                ],
                render_duration_ms=(time.perf_counter() - t0) * 1000.0,
            )

        data = json.loads(resp_path.read_text(encoding="utf-8"))
        pages = [
            RenderedPage(
                page_index=int(p["page_index"]),
                width_px=int(p["width_px"]),
                height_px=int(p["height_px"]),
                dpi=int(p["dpi"]),
                width_mm=float(p["width_mm"]),
                height_mm=float(p["height_mm"]),
                png_bytes=base64.b64decode(p["png_b64"]),
                clipped=bool(p["clipped"]),
                extracted_texts=tuple(p["extracted_texts"]),
            )
            for p in data["pages"]
        ]
        diagnostics = [
            RenderDiagnostic(
                severity=DiagnosticSeverity(d["severity"]),
                code=str(d["code"]),
                message=str(d["message"]),
                command=d.get("command"),
                offset=d.get("offset"),
            )
            for d in data["diagnostics"]
        ]
        resolved_media = MediaConfig.model_validate(data["media"])
        return PrintJob(
            job_id=job_id,
            device_id=device_id,
            language="ipp",
            backend_name=str(data["backend_name"]),
            media=resolved_media,
            raw_bytes=raw_bytes,
            completeness=RenderCompleteness(data["completeness"]),
            printer_status_at_ingest=PrinterStatus.READY,
            copies=int(data["copies"]),
            pages=pages,
            diagnostics=diagnostics,
            render_duration_ms=(time.perf_counter() - t0) * 1000.0,
        )
