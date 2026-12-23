"""Pluggable print rendering backends (Pillow ZPL II & Epson ESC/POS rasterizers)."""

from __future__ import annotations

import contextlib
import html
import math
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any, Protocol

from virtrig.printing.barcodes import (
    RasterLimitError,
    check_raster,
    render_1d_barcode,
    render_datamatrix,
    render_qr_code,
    require_printing_extras,
)
from virtrig.printing.escpos_parser import (
    EscPosBarcodeItem,
    EscPosBitmapItem,
    EscPosFeedItem,
    EscPosLineItem,
    EscPosQrItem,
    parse_escpos,
)
from virtrig.printing.media import MediaConfig
from virtrig.printing.models import (
    DiagnosticSeverity,
    RenderCompleteness,
    RenderDiagnostic,
    RenderedPage,
    SecurityLimits,
)
from virtrig.printing.tspl_parser import (
    TsplBarcodeElement,
    TsplBarElement,
    TsplBitmapElement,
    TsplBoxElement,
    TsplCircleElement,
    TsplDataMatrixElement,
    TsplDiagonalElement,
    TsplEllipseElement,
    TsplLabel,
    TsplParserState,
    TsplQrElement,
    TsplTextElement,
    parse_tspl,
)
from virtrig.printing.zpl_parser import (
    ZplBarcodeElement,
    ZplBitmapElement,
    ZplBoxElement,
    ZplCircleElement,
    ZplEllipseElement,
    ZplGraphicStore,
    ZplLabel,
    ZplLineElement,
    ZplTextElement,
    parse_zpl,
)


class RenderBackend(Protocol):
    """Protocol for pluggable local or external virtual print rendering backends."""

    backend_name: str
    language: str

    def render(
        self,
        raw_bytes: bytes,
        media: MediaConfig,
        *,
        limits: SecurityLimits | None = None,
        include_pdf: bool = False,
        include_svg: bool = False,
    ) -> tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness, int]:
        """Render raw printer command bytes into physical pages plus diagnostics."""
        ...


_UNICODE_FONT_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    "C:/Windows/Fonts/arial.ttf",
)

_BOLD_FONT_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
)


_MONO_FONT_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    "/System/Library/Fonts/Courier.ttc",
    "C:/Windows/Fonts/consola.ttf",
)

_MONO_BOLD_FONT_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    "C:/Windows/Fonts/consolab.ttf",
)


def _fits_raster(
    width: int, height: int, limit: int, diagnostics: list[RenderDiagnostic], command: str
) -> bool:
    try:
        check_raster(width, height, limit)
    except RasterLimitError as exc:
        diagnostics.append(exc.diagnostic(command))
        return False
    return True


_FONT_POOL_MAX_KEYS = 24
_FONT_POOL_MAX_PER_KEY = 2
_FONT_POOL_LOCK = threading.Lock()
_FONT_POOL: OrderedDict[tuple[int, bool, bool, bool], list[Any]] = OrderedDict()
_FONT_PATH_CACHE: dict[tuple[bool, bool], str | None] = {}
_MEASURE_TLS = threading.local()


def _get_measure_draw(image_mod: Any, image_draw_mod: Any) -> Any:
    """Return a reusable thread-local 1x1 ImageDraw surface for textbbox measurement."""
    draw = getattr(_MEASURE_TLS, "measure_draw", None)
    if draw is None:
        img = image_mod.new("L", (1, 1), 255)
        draw = image_draw_mod.Draw(img)
        _MEASURE_TLS.measure_img = img
        _MEASURE_TLS.measure_draw = draw
    return draw


def _resolve_font_path(*, bold: bool, monospace: bool) -> str | None:
    cache_key = (bool(bold), bool(monospace))
    with _FONT_POOL_LOCK:
        if cache_key in _FONT_PATH_CACHE:
            return _FONT_PATH_CACHE[cache_key]
    if monospace:
        candidates = _MONO_BOLD_FONT_CANDIDATES if bold else _MONO_FONT_CANDIDATES
    else:
        candidates = _BOLD_FONT_CANDIDATES if bold else _UNICODE_FONT_CANDIDATES
    found: str | None = None
    for path_str in candidates:
        if Path(path_str).is_file():
            found = path_str
            break
    with _FONT_POOL_LOCK:
        _FONT_PATH_CACHE[cache_key] = found
    return found


def _create_font(
    size: int,
    *,
    bold: bool = False,
    needs_unicode: bool = False,
    monospace: bool = False,
) -> Any:
    from PIL import ImageFont

    clamped = max(8, min(240, int(size)))
    if monospace or bold or needs_unicode:
        path_str = _resolve_font_path(bold=bold, monospace=monospace)
        if path_str is not None:
            try:
                return ImageFont.truetype(path_str, size=clamped)
            except OSError:
                pass
    return ImageFont.load_default(size=clamped)


def _load_font(
    size: int,
    *,
    bold: bool = False,
    needs_unicode: bool = False,
    monospace: bool = False,
) -> Any:
    """Load a scalable TrueType font safely, falling back to Pillow's built-in FreeType font."""
    return _create_font(size, bold=bold, needs_unicode=needs_unicode, monospace=monospace)


@contextlib.contextmanager
def _checkout_font(
    size: int,
    *,
    bold: bool = False,
    needs_unicode: bool = False,
    monospace: bool = False,
) -> Iterator[Any]:
    """Borrow an exclusively-owned FreeTypeFont from a small process-wide bounded pool.

    Avoids duplicating mmap'd TrueType/TTC font tables across every thread-pool worker
    while guaranteeing a ``FreeTypeFont`` instance is never used concurrently by two threads.
    """
    clamped = max(8, min(240, int(size)))
    key = (clamped, bool(bold), bool(needs_unicode), bool(monospace))
    font: Any = None
    with _FONT_POOL_LOCK:
        bucket = _FONT_POOL.get(key)
        if bucket:
            font = bucket.pop()
            _FONT_POOL.move_to_end(key)
    if font is None:
        font = _create_font(clamped, bold=bold, needs_unicode=needs_unicode, monospace=monospace)
    try:
        yield font
    finally:
        with _FONT_POOL_LOCK:
            bucket = _FONT_POOL.get(key)
            if bucket is None:
                while len(_FONT_POOL) >= _FONT_POOL_MAX_KEYS:
                    _FONT_POOL.popitem(last=False)
                _FONT_POOL[key] = [font]
            elif len(bucket) < _FONT_POOL_MAX_PER_KEY:
                bucket.append(font)
                _FONT_POOL.move_to_end(key)


def _composite_bw(
    canvas: Any,
    patch: Any,
    x: int,
    y: int,
    *,
    reverse: bool = False,
    erase_white: bool = False,
    overwrite: bool = False,
) -> None:
    """Composite a grayscale ``L`` black-on-white ``patch`` onto ``canvas`` at ``(x, y)``.

    When ``overwrite=True``, both black and white pixels in ``patch`` replace the
    underlying ``canvas`` region directly (TSPL ``BITMAP`` mode ``0``). When
    ``erase_white=True``, dark pixels (``< 128``) in ``patch`` act as a knockout
    mask that erases existing black ink on ``canvas`` back to white (``255``), matching
    ZPL ``^GB`` / ``^GC`` white-color semantics.
    """
    from PIL import ImageChops

    pw, ph = patch.size
    cw, ch = canvas.size
    # Clip coordinates safely to canvas bounds
    src_x0 = max(0, -x)
    src_y0 = max(0, -y)
    dst_x0 = max(0, x)
    dst_y0 = max(0, y)
    copy_w = min(pw - src_x0, cw - dst_x0)
    copy_h = min(ph - src_y0, ch - dst_y0)
    if copy_w <= 0 or copy_h <= 0:
        return

    src_crop = patch.crop((src_x0, src_y0, src_x0 + copy_w, src_y0 + copy_h))
    dst_crop = canvas.crop((dst_x0, dst_y0, dst_x0 + copy_w, dst_y0 + copy_h))
    try:
        if overwrite:
            canvas.paste(src_crop, (dst_x0, dst_y0))
        elif reverse:
            # Invert canvas wherever patch has dark ink (< 128)
            ink_mask = src_crop.point(lambda v: 255 if v < 128 else 0)
            inverted_dst = ImageChops.invert(dst_crop)
            merged = dst_crop.copy()
            try:
                merged.paste(inverted_dst, (0, 0), ink_mask)
                canvas.paste(merged, (dst_x0, dst_y0))
            finally:
                ink_mask.close()
                inverted_dst.close()
                merged.close()
        elif erase_white:
            # Paint white (255) wherever patch shape mask has dark pixels (< 128)
            erase_mask = src_crop.point(lambda v: 255 if v < 128 else 0)
            merged = dst_crop.copy()
            try:
                merged.paste(255, (0, 0, copy_w, copy_h), erase_mask)
                canvas.paste(merged, (dst_x0, dst_y0))
            finally:
                erase_mask.close()
                merged.close()
        else:
            # Darken (thermal transfer deposits black ink onto white media)
            merged = ImageChops.darker(dst_crop, src_crop)
            try:
                canvas.paste(merged, (dst_x0, dst_y0))
            finally:
                merged.close()
    finally:
        src_crop.close()
        dst_crop.close()


def _wrap_text_to_pixels(
    text: str,
    max_width_px: int,
    font: Any,
    measure_draw: Any,
) -> list[str]:
    """Wrap ZPL ``^FB`` text using actual glyph pixel widths rather than heuristic char counts."""

    def _text_w(s: str) -> int:
        if not s:
            return 0
        bb = measure_draw.textbbox((0, 0), s, font=font)
        return max(0, int(bb[2] - bb[0]))

    def _split_long_token(token: str) -> list[str]:
        parts: list[str] = []
        cur = ""
        for ch in token:
            cand = cur + ch
            if cur and _text_w(cand) > max_width_px:
                parts.append(cur)
                cur = ch
            else:
                cur = cand
        if cur:
            parts.append(cur)
        return parts or [""]

    out: list[str] = []
    for para in text.split("\\&"):
        words = para.split()
        if not words:
            out.append("")
            continue
        cur_line = ""
        for word in words:
            cand = f"{cur_line} {word}" if cur_line else word
            if _text_w(cand) <= max_width_px:
                cur_line = cand
            elif not cur_line:
                chunks = _split_long_token(word)
                out.extend(chunks[:-1])
                cur_line = chunks[-1]
            else:
                out.append(cur_line)
                if _text_w(word) <= max_width_px:
                    cur_line = word
                else:
                    chunks = _split_long_token(word)
                    out.extend(chunks[:-1])
                    cur_line = chunks[-1]
        if cur_line:
            out.append(cur_line)
    return out or [""]


def _rotate_zpl_patch(patch: Any, orientation: str) -> Any:
    """Apply ZPL field orientation: N=0, R=90 CW, I=180, B=270 CW."""
    if orientation == "R":
        return patch.rotate(-90, expand=True, fillcolor=255)
    if orientation == "I":
        return patch.rotate(180, expand=True, fillcolor=255)
    if orientation == "B":
        return patch.rotate(90, expand=True, fillcolor=255)
    return patch


def _is_clipped(
    box: tuple[int, int, int, int],
    printable: tuple[int, int, int, int],
) -> bool:
    left, top, right, bottom = box
    p_left, p_top, p_right, p_bottom = printable
    return left < p_left or top < p_top or right > p_right or bottom > p_bottom


def _encode_png(image: Any, dpi: float) -> bytes:
    buf = BytesIO()
    image.save(buf, format="PNG", dpi=(float(dpi), float(dpi)))
    return buf.getvalue()


def _encode_pdf(image: Any, dpi: float) -> bytes:
    buf = BytesIO()
    rgb = image.convert("RGB")
    try:
        rgb.save(buf, format="PDF", resolution=float(dpi))
    finally:
        rgb.close()
    return buf.getvalue()


def _completeness_from_diagnostics(
    diagnostics: list[RenderDiagnostic],
    page_count: int,
) -> RenderCompleteness:
    if any(d.severity == DiagnosticSeverity.ERROR for d in diagnostics) or page_count == 0:
        return RenderCompleteness.FAILED
    if any(
        d.code
        in (
            "UNSUPPORTED_COMMAND",
            "SECURITY_BLOCKED_COMMAND",
            "BARCODE_RENDER_ERROR",
            "MALFORMED_GF",
            "GF_CRC_MISMATCH",
            "GF_DECOMPRESSION_LIMIT",
            "INVALID_GRAPHIC_NAME",
            "GRAPHIC_NOT_FOUND",
            "GRAPHIC_STORE_LIMIT",
            "MALFORMED_RASTER_IMAGE",
            "UNTERMINATED_LABEL",
        )
        for d in diagnostics
    ):
        return RenderCompleteness.PARTIAL
    return RenderCompleteness.COMPLETE


class PillowZplBackend:
    """Offline Apache-2.0-compatible ZPL II verified-subset rasterizer backed by Pillow."""

    backend_name: str = "pillow-zpl"
    language: str = "zpl"

    def render(
        self,
        raw_bytes: bytes,
        media: MediaConfig,
        *,
        limits: SecurityLimits | None = None,
        include_pdf: bool = False,
        include_svg: bool = False,
        graphic_store: ZplGraphicStore | None = None,
    ) -> tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness, int]:
        image_mod, _, _, _ = require_printing_extras()
        from PIL import ImageDraw

        sec = limits or SecurityLimits()
        t_start = time.monotonic()
        parsed = parse_zpl(raw_bytes, limits=sec, graphic_store=graphic_store)
        diagnostics = list(parsed.diagnostics)

        if not parsed.labels:
            return [], diagnostics, RenderCompleteness.FAILED, 1

        pages: list[RenderedPage] = []
        total_copies = max(label.copies for label in parsed.labels)
        cumulative_pixels = 0

        for label in parsed.labels:
            if time.monotonic() - t_start > sec.max_render_seconds:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="RENDER_TIMEOUT",
                        message=(
                            f"Rendering exceeded max_render_seconds ({sec.max_render_seconds}s)."
                        ),
                    )
                )
                break

            est_w = label.print_width_dots or media.width_dots
            est_h = label.label_length_dots or media.height_dots
            if cumulative_pixels + (est_w * est_h) > sec.max_total_pixels_per_job:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="MAX_TOTAL_PIXELS_EXCEEDED",
                        message=(
                            f"Cumulative label pixels ({cumulative_pixels + est_w * est_h}) "
                            f"exceed max_total_pixels_per_job ({sec.max_total_pixels_per_job})."
                        ),
                    )
                )
                break

            page, page_diags = self._render_label(
                label,
                media=media,
                limits=sec,
                image_mod=image_mod,
                image_draw_mod=ImageDraw,
                include_pdf=include_pdf,
                include_svg=include_svg,
            )
            diagnostics.extend(page_diags)
            if page is not None:
                cumulative_pixels += page.width_px * page.height_px
                pages.append(page)

        completeness = _completeness_from_diagnostics(diagnostics, len(pages))
        return pages, diagnostics, completeness, total_copies

    def _render_label(
        self,
        label: ZplLabel,
        *,
        media: MediaConfig,
        limits: SecurityLimits,
        image_mod: Any,
        image_draw_mod: Any,
        include_pdf: bool,
        include_svg: bool,
    ) -> tuple[RenderedPage | None, list[RenderDiagnostic]]:
        diags: list[RenderDiagnostic] = []
        width_px = label.print_width_dots or media.width_dots
        height_px = label.label_length_dots or media.height_dots

        if width_px * height_px > limits.max_pixels:
            diags.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="RASTER_TOO_LARGE",
                    message=(
                        f"Requested label raster {width_px}x{height_px} exceeds "
                        f"max_pixels ({limits.max_pixels})."
                    ),
                )
            )
            return None, diags

        canvas = image_mod.new("L", (width_px, height_px), 255)
        ox = media.origin_x_dots + media.mm_to_dots(media.margin_left_mm)
        oy = media.origin_y_dots + media.mm_to_dots(media.margin_top_mm)
        printable = (
            media.mm_to_dots(media.margin_left_mm),
            media.mm_to_dots(media.margin_top_mm),
            max(1, width_px - media.mm_to_dots(media.margin_right_mm)),
            max(1, height_px - media.mm_to_dots(media.margin_bottom_mm)),
        )

        clipped_any = False
        extracted_texts: list[str] = []
        element_boxes: list[tuple[str, tuple[int, int, int, int]]] = []
        svg_defs: list[str] = []
        svg_parts: list[str] = []
        if include_svg:
            svg_defs.append(
                f'<clipPath id="virtrig-page-clip">'
                f'<rect x="0" y="0" width="{width_px}" height="{height_px}"/>'
                f"</clipPath>"
            )

        for elem in label.elements:
            if isinstance(elem, ZplBoxElement):
                x0 = ox + elem.x
                y0 = oy + elem.y
                w = max(1, elem.width)
                h = max(1, elem.height)
                t = max(1, min(elem.thickness, min(w, h)))
                if not _fits_raster(w, h, limits.max_pixels, diags, "^GB"):
                    continue
                patch = image_mod.new("L", (w, h), 255)
                draw = image_draw_mod.Draw(patch)
                is_white = elem.color == "W"
                ink = 0  # Draw shape mask in dark ink; erase_white paints white onto canvas
                radius = int((elem.rounding / 8.0) * (min(w, h) / 2.0)) if elem.rounding > 0 else 0
                if t >= min(w, h):
                    if radius > 0:
                        draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=ink)
                    else:
                        draw.rectangle([0, 0, w - 1, h - 1], fill=ink)
                else:
                    if radius > 0:
                        draw.rounded_rectangle(
                            [0, 0, w - 1, h - 1], radius=radius, outline=ink, width=t
                        )
                    else:
                        draw.rectangle([0, 0, w - 1, h - 1], outline=ink, width=t)
                _composite_bw(
                    canvas,
                    patch,
                    x0,
                    y0,
                    reverse=elem.reverse,
                    erase_white=(is_white and not elem.reverse),
                )
                box = (x0, y0, x0 + w, y0 + h)
                element_boxes.append(("box", box))
                if include_svg:
                    fill = "black" if t >= min(w, h) and elem.color == "B" else "none"
                    stroke = "black" if elem.color == "B" else "white"
                    svg_parts.append(
                        f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" '
                        f'fill="{fill}" stroke="{stroke}" stroke-width="{t}" rx="{radius}"/>'
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="^GB",
                            message=(
                                f"Graphic box {box} extends outside printable area {printable}."
                            ),
                        )
                    )

            elif isinstance(elem, ZplCircleElement):
                x0 = ox + elem.x
                y0 = oy + elem.y
                d = max(3, elem.diameter)
                t = max(1, min(elem.thickness, d // 2))
                if not _fits_raster(d, d, limits.max_pixels, diags, "^GC"):
                    continue
                patch = image_mod.new("L", (d, d), 255)
                draw = image_draw_mod.Draw(patch)
                is_white = elem.color == "W"
                draw.ellipse([0, 0, d - 1, d - 1], outline=0, width=t)
                _composite_bw(
                    canvas,
                    patch,
                    x0,
                    y0,
                    reverse=elem.reverse,
                    erase_white=(is_white and not elem.reverse),
                )
                box = (x0, y0, x0 + d, y0 + d)
                element_boxes.append(("circle", box))
                if include_svg:
                    r = d / 2.0
                    svg_parts.append(
                        f'<circle cx="{x0 + r:.1f}" cy="{y0 + r:.1f}" r="{r:.1f}" '
                        f'fill="none" stroke="black" stroke-width="{t}"/>'
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="^GC",
                            message=f"Graphic circle {box} extends outside printable area.",
                        )
                    )

            elif isinstance(elem, ZplLineElement):
                gx0 = ox + elem.x1
                gy0 = oy + elem.y1
                gx1 = ox + elem.x2
                gy1 = oy + elem.y2
                x0 = min(gx0, gx1)
                y0 = min(gy0, gy1)
                w = max(1, abs(gx1 - gx0) + 1)
                h = max(1, abs(gy1 - gy0) + 1)
                t = max(1, elem.thickness)
                box = (x0, y0, x0 + w, y0 + h)
                if w * h > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command="^GD",
                            message=(
                                f"Graphic diagonal line {w}x{h} skipped due to "
                                f"max_pixels ({limits.max_pixels})."
                            ),
                        )
                    )
                    if _is_clipped(box, printable):
                        clipped_any = True
                    continue
                patch = image_mod.new("L", (w, h), 255)
                draw = image_draw_mod.Draw(patch)
                # Always draw the shape mask in black ink; white (^GD...W)
                # lines erase via _composite_bw's erase_white mask.
                draw.line(
                    [(gx0 - x0, gy0 - y0), (gx1 - x0, gy1 - y0)],
                    fill=0,
                    width=t,
                )
                _composite_bw(
                    canvas,
                    patch,
                    x0,
                    y0,
                    reverse=elem.reverse,
                    erase_white=(elem.color == "W" and not elem.reverse),
                )
                element_boxes.append(("line", box))
                if include_svg:
                    clip_id = f"virtrig-gd-clip-{len(svg_defs)}"
                    svg_defs.append(
                        f'<clipPath id="{clip_id}">'
                        f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}"/>'
                        f"</clipPath>"
                    )
                    svg_parts.append(
                        f'<line x1="{gx0}" y1="{gy0}" x2="{gx1}" y2="{gy1}" '
                        f'stroke="{"black" if elem.color == "B" else "white"}" '
                        f'stroke-width="{t}" stroke-linecap="square" '
                        f'clip-path="url(#{clip_id})"/>'
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="^GD",
                            message=f"Graphic diagonal line {box} extends outside printable area.",
                        )
                    )

            elif isinstance(elem, ZplEllipseElement):
                x0 = ox + elem.x
                y0 = oy + elem.y
                w = max(1, elem.width)
                h = max(1, elem.height)
                t = max(1, elem.thickness)
                box = (x0, y0, x0 + w, y0 + h)
                if w * h > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command="^GE",
                            message=(
                                f"Graphic ellipse {w}x{h} skipped due to "
                                f"max_pixels ({limits.max_pixels})."
                            ),
                        )
                    )
                    if _is_clipped(box, printable):
                        clipped_any = True
                    continue
                patch = image_mod.new("L", (w, h), 255)
                draw = image_draw_mod.Draw(patch)
                is_white = elem.color == "W"
                # Always draw the outline mask in black ink; white (^GE...W)
                # ellipses erase via _composite_bw's erase_white mask.
                draw.ellipse([0, 0, w - 1, h - 1], outline=0, width=t)
                _composite_bw(
                    canvas,
                    patch,
                    x0,
                    y0,
                    reverse=elem.reverse,
                    erase_white=(is_white and not elem.reverse),
                )
                element_boxes.append(("ellipse", box))
                if include_svg:
                    r_x = w / 2.0
                    r_y = h / 2.0
                    cx = x0 + r_x
                    cy = y0 + r_y
                    stroke_color = "black" if not is_white else "white"
                    inset_rx = r_x - (t / 2.0)
                    inset_ry = r_y - (t / 2.0)
                    if 2 * t >= min(w, h) or inset_rx <= 0.0 or inset_ry <= 0.0:
                        svg_parts.append(
                            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" '
                            f'rx="{r_x:.1f}" ry="{r_y:.1f}" '
                            f'fill="{stroke_color}" stroke="none"/>'
                        )
                    else:
                        svg_parts.append(
                            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" '
                            f'rx="{inset_rx:.1f}" ry="{inset_ry:.1f}" '
                            f'fill="none" '
                            f'stroke="{stroke_color}" '
                            f'stroke-width="{t}"/>'
                        )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="^GE",
                            message=f"Graphic ellipse {box} extends outside printable area.",
                        )
                    )

            elif isinstance(elem, ZplBitmapElement):
                x0 = ox + elem.x
                y0 = oy + elem.y
                bw = elem.bytes_per_row * 8
                bh = elem.total_rows
                sx = max(1, min(10, elem.scale_x))
                sy = max(1, min(10, elem.scale_y))
                out_w = bw * sx
                out_h = bh * sy
                cmd_tag = "^XG" if (sx > 1 or sy > 1) else "^GF"
                if not _fits_raster(out_w, out_h, limits.max_pixels, diags, cmd_tag):
                    continue
                patch = image_mod.new("L", (bw, bh), 255)
                px = patch.load()
                for row in range(bh):
                    row_off = row * elem.bytes_per_row
                    for byte_i in range(elem.bytes_per_row):
                        idx = row_off + byte_i
                        if idx >= len(elem.bitmap_bytes):
                            break
                        val = elem.bitmap_bytes[idx]
                        for bit in range(8):
                            if val & (0x80 >> bit):
                                px[byte_i * 8 + bit, row] = 0
                if sx > 1 or sy > 1:
                    patch = patch.resize((out_w, out_h), resample=image_mod.Resampling.NEAREST)
                _composite_bw(canvas, patch, x0, y0, reverse=elem.reverse)
                box = (x0, y0, x0 + out_w, y0 + out_h)
                element_boxes.append(("bitmap", box))
                if include_svg:
                    fill_col = "white" if elem.reverse else "black"
                    runs: list[str] = []
                    exceeded = False
                    for row in range(bh):
                        row_off = row * elem.bytes_per_row
                        run_start: int | None = None
                        for col in range(bw):
                            idx = row_off + (col // 8)
                            is_set = idx < len(elem.bitmap_bytes) and bool(
                                elem.bitmap_bytes[idx] & (0x80 >> (col % 8))
                            )
                            if is_set and run_start is None:
                                run_start = col
                            elif not is_set and run_start is not None:
                                rx = x0 + run_start * sx
                                ry = y0 + row * sy
                                rw = (col - run_start) * sx
                                runs.append(f"M{rx},{ry}h{rw}v{sy}h{-rw}Z")
                                run_start = None
                                if len(runs) > 4096:
                                    exceeded = True
                                    break
                        if exceeded:
                            break
                        if run_start is not None:
                            rx = x0 + run_start * sx
                            ry = y0 + row * sy
                            rw = (bw - run_start) * sx
                            runs.append(f"M{rx},{ry}h{rw}v{sy}h{-rw}Z")
                            if len(runs) > 4096:
                                exceeded = True
                                break
                    if not exceeded and runs:
                        svg_parts.append(
                            f'<path data-element="bitmap" d="{"".join(runs)}" fill="{fill_col}"/>'
                        )
                    else:
                        svg_parts.append(
                            f'<rect data-element="bitmap" x="{x0}" y="{y0}" '
                            f'width="{out_w}" height="{out_h}" fill="none" '
                            f'stroke="#666" stroke-dasharray="4 2"/>'
                        )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command=cmd_tag,
                            message=f"Graphic bitmap {box} extends outside printable area.",
                        )
                    )

            elif isinstance(elem, ZplTextElement):
                if not _fits_raster(
                    max(1, elem.block_width or 1),
                    elem.font_height + 4,
                    limits.max_pixels,
                    diags,
                    "text",
                ):
                    continue
                extracted_texts.append(elem.text)
                needs_uni = any(ord(c) > 127 for c in elem.text)
                scale_x = (
                    max(0.25, min(4.0, elem.font_width / float(elem.font_height)))
                    if elem.font_width > 0 and elem.font_height > 0
                    else 1.0
                )
                measure_draw = _get_measure_draw(image_mod, image_draw_mod)
                with _checkout_font(
                    elem.font_height,
                    bold=(elem.font_name == "0"),
                    needs_unicode=needs_uni,
                ) as font:
                    lines = [elem.text]
                    if elem.block_width is not None:
                        unscaled_block_w = max(1, round(elem.block_width / scale_x))
                        wrapped = _wrap_text_to_pixels(
                            elem.text, unscaled_block_w, font, measure_draw
                        )
                        lines = wrapped if elem.is_text_block else wrapped[: elem.block_max_lines]

                    line_step = max(8, elem.font_height + elem.block_line_spacing)
                    widths = []
                    for ln in lines:
                        bbox = measure_draw.textbbox((0, 0), ln, font=font)
                        widths.append(max(1, bbox[2] - bbox[0]))
                    if elem.is_text_block and elem.block_width is not None:
                        unscaled_w = max(1, round(elem.block_width / scale_x))
                        patch_h = max(1, elem.block_height or (elem.font_height + 4))
                    elif elem.block_width is not None:
                        unscaled_w = max(
                            max(1, round(elem.block_width / scale_x)), max(widths, default=1)
                        )
                        patch_h = max(elem.font_height + 4, line_step * len(lines) + 4)
                    else:
                        unscaled_w = max(widths, default=1) + 4
                        patch_h = max(elem.font_height + 4, line_step * len(lines) + 4)

                    if not _fits_raster(unscaled_w, patch_h, limits.max_pixels, diags, "text"):
                        continue
                    patch = image_mod.new("L", (unscaled_w, patch_h), 255)
                    draw = image_draw_mod.Draw(patch)
                    rendered_lines: list[tuple[int, int, str]] = []
                    for l_idx, ln in enumerate(lines):
                        ly = l_idx * line_step
                        if elem.is_text_block and ly >= patch_h:
                            break
                        lw = widths[l_idx]
                        if elem.block_width and elem.block_align == "C":
                            tx = max(0, (unscaled_w - lw) // 2)
                        elif elem.block_width and elem.block_align == "R":
                            tx = max(0, unscaled_w - lw)
                        else:
                            tx = 0
                        draw.text((tx, ly), ln, fill=0, font=font)
                        rendered_lines.append((tx, ly, ln))

                if abs(scale_x - 1.0) > 0.01:
                    scaled_w = max(1, round(unscaled_w * scale_x))
                    if elem.block_width is not None:
                        scaled_w = (
                            elem.block_width
                            if elem.is_text_block
                            else max(elem.block_width, scaled_w)
                        )
                    if not _fits_raster(scaled_w, patch_h, limits.max_pixels, diags, "text"):
                        patch.close()
                        continue
                    resized_patch = patch.resize(
                        (scaled_w, patch_h), resample=image_mod.Resampling.BILINEAR
                    )
                    patch.close()
                    patch = resized_patch
                rotated = _rotate_zpl_patch(patch, elem.orientation)
                try:
                    x0 = ox + elem.x
                    y0 = oy + elem.y - (rotated.height if elem.is_baseline else 0)
                    _composite_bw(canvas, rotated, x0, y0, reverse=elem.reverse)
                    rot_w, rot_h = rotated.width, rotated.height
                finally:
                    if rotated is not patch:
                        rotated.close()
                    patch.close()
                box = (x0, y0, x0 + rot_w, y0 + rot_h)
                element_boxes.append(("text", box))
                if include_svg:
                    svg_fill = "white" if elem.reverse else "black"
                    rot_deg = {"N": 0, "R": 90, "I": 180, "B": 270}.get(elem.orientation, 0)
                    if elem.is_text_block:
                        clip_id = f"virtrig-tb-{len(svg_defs)}"
                        svg_defs.append(
                            f'<clipPath id="{clip_id}">'
                            f'<rect x="{x0}" y="{y0}" width="{rot_w}" height="{rot_h}"/>'
                            f"</clipPath>"
                        )
                        tb_inner: list[str] = []
                        for _tx, ly, ln in rendered_lines:
                            tb_inner.append(
                                f'<text x="{x0}" y="{y0 + ly + elem.font_height}" '
                                f'font-family="sans-serif" font-size="{elem.font_height}" '
                                f'fill="{svg_fill}">{html.escape(ln)}</text>'
                            )
                        if rot_deg == 0:
                            svg_parts.append(
                                f'<g data-element="text-block" clip-path="url(#{clip_id})">'
                                f"{''.join(tb_inner)}</g>"
                            )
                        else:
                            cx = x0 + rot_w / 2.0
                            cy = y0 + rot_h / 2.0
                            svg_parts.append(
                                f'<g data-element="text-block" clip-path="url(#{clip_id})">'
                                f'<text x="{cx:.1f}" y="{cy:.1f}" '
                                f'font-family="sans-serif" font-size="{elem.font_height}" '
                                f'fill="{svg_fill}" text-anchor="middle" '
                                f'transform="rotate({rot_deg} {cx:.1f} {cy:.1f})">'
                                f"{html.escape(' '.join(ln for _, _, ln in rendered_lines))}"
                                f"</text></g>"
                            )
                    elif rot_deg == 0:
                        svg_parts.append(
                            f'<text x="{x0}" y="{y0 + elem.font_height}" '
                            f'font-family="sans-serif" font-size="{elem.font_height}" '
                            f'fill="{svg_fill}">{html.escape(elem.text)}</text>'
                        )
                    else:
                        cx = x0 + rot_w / 2.0
                        cy = y0 + rot_h / 2.0
                        svg_parts.append(
                            f'<text x="{cx:.1f}" y="{cy:.1f}" '
                            f'font-family="sans-serif" font-size="{elem.font_height}" '
                            f'fill="{svg_fill}" text-anchor="middle" '
                            f'transform="rotate({rot_deg} {cx:.1f} {cy:.1f})">'
                            f"{html.escape(elem.text)}</text>"
                        )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="^FD",
                            message=f"Text {elem.text!r} box {box} extends outside printable area.",
                        )
                    )

            elif isinstance(elem, ZplBarcodeElement):
                hri_label = elem.display_text if elem.display_text is not None else elem.data
                extracted_texts.append(hri_label)
                try:
                    if elem.symbology == "qr":
                        bc_img = render_qr_code(
                            elem.data,
                            scale=elem.magnification,
                            error_correction=elem.error_correction,
                            max_pixels=limits.max_pixels,
                        )
                    elif elem.symbology == "datamatrix":
                        bc_img = render_datamatrix(
                            elem.data, scale=elem.magnification, max_pixels=limits.max_pixels
                        )
                    else:
                        bars = render_1d_barcode(
                            elem.symbology,
                            elem.data,
                            module_width=elem.module_width,
                            height_px=elem.height,
                            quiet_zone_px=0,
                            max_pixels=limits.max_pixels,
                        )
                        if elem.print_interpretation:
                            with _checkout_font(max(12, min(22, elem.height // 3))) as hri_font:
                                m_draw = _get_measure_draw(image_mod, image_draw_mod)
                                tb = m_draw.textbbox((0, 0), hri_label, font=hri_font)
                                tw, th = tb[2] - tb[0], tb[3] + 4
                                total_w = max(bars.width, tw + 8)
                                total_h = bars.height + th + 6
                                check_raster(total_w, total_h, limits.max_pixels)
                                bc_img = image_mod.new("L", (total_w, total_h), 255)
                                d = image_draw_mod.Draw(bc_img)
                                bx = (total_w - bars.width) // 2
                                tx = (total_w - tw) // 2
                                if elem.interpretation_above:
                                    d.text((tx, 2), hri_label, fill=0, font=hri_font)
                                    bc_img.paste(bars, (bx, th + 4))
                                else:
                                    bc_img.paste(bars, (bx, 0))
                                    d.text((tx, bars.height + 2), hri_label, fill=0, font=hri_font)
                            bars.close()
                        else:
                            bc_img = bars
                except RasterLimitError as exc:
                    diags.append(exc.diagnostic(f"barcode:{elem.symbology}"))
                    continue
                except Exception as exc:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="BARCODE_RENDER_ERROR",
                            command=f"barcode:{elem.symbology}",
                            message=f"Failed to encode {elem.symbology} ({elem.data!r}): {exc}",
                        )
                    )
                    continue

                rotated = _rotate_zpl_patch(bc_img, elem.orientation)
                x0 = ox + elem.x
                y0 = oy + elem.y - (rotated.height if elem.is_baseline else 0)
                _composite_bw(canvas, rotated, x0, y0, reverse=elem.reverse)
                box = (x0, y0, x0 + rotated.width, y0 + rotated.height)
                element_boxes.append((f"barcode:{elem.symbology}", box))
                if include_svg:
                    svg_parts.append(
                        f'<rect x="{x0}" y="{y0}" width="{rotated.width}" '
                        f'height="{rotated.height}" fill="none" stroke="#666" '
                        f'stroke-dasharray="4 2"/>'
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command=f"barcode:{elem.symbology}",
                            message=(
                                f"Barcode {elem.symbology} box {box} extends outside "
                                f"printable area {printable}."
                            ),
                        )
                    )

        svg_text: str | None = None
        if include_svg:
            svg_header = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_px}" '
                f'height="{height_px}" viewBox="0 0 {width_px} {height_px}">'
                f"<defs>{''.join(svg_defs)}</defs>"
                f'<rect width="100%" height="100%" fill="white"/>'
                f'<g clip-path="url(#virtrig-page-clip)">'
            )
            svg_text = "\n".join([svg_header, *svg_parts, "</g></svg>"])

        dpi = media.effective_dpi
        exact_dpi = media.effective_dpi_exact
        try:
            png_bytes = _encode_png(canvas, exact_dpi)
            pdf_bytes = _encode_pdf(canvas, exact_dpi) if include_pdf else None
        finally:
            canvas.close()
        page = RenderedPage(
            page_index=label.label_index,
            width_px=width_px,
            height_px=height_px,
            dpi=dpi,
            width_mm=media.dots_to_mm(width_px),
            height_mm=media.dots_to_mm(height_px),
            png_bytes=png_bytes,
            pdf_bytes=pdf_bytes,
            svg_text=svg_text,
            clipped=clipped_any,
            extracted_texts=tuple(extracted_texts),
            element_boxes=tuple(element_boxes),
        )
        return page, diags


class PillowEscPosBackend:
    """Offline Apache-2.0-compatible Epson ESC/POS continuous-roll rasterizer."""

    backend_name: str = "pillow-escpos"
    language: str = "escpos"

    def render(
        self,
        raw_bytes: bytes,
        media: MediaConfig,
        *,
        limits: SecurityLimits | None = None,
        include_pdf: bool = False,
        include_svg: bool = False,
    ) -> tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness, int]:
        image_mod, _, _, _ = require_printing_extras()
        from PIL import ImageDraw

        sec = limits or SecurityLimits()
        parsed = parse_escpos(raw_bytes, limits=sec)
        diagnostics = list(parsed.diagnostics)
        if not parsed.receipts:
            return [], diagnostics, RenderCompleteness.FAILED, 1

        width_px = media.width_dots
        remaining_pixels = sec.max_total_pixels_per_job
        t_start = time.monotonic()
        m_left = media.mm_to_dots(media.margin_left_mm)
        m_right = media.mm_to_dots(media.margin_right_mm)
        m_top = media.mm_to_dots(media.margin_top_mm)
        m_bottom = media.mm_to_dots(media.margin_bottom_mm)
        printable_w = max(32, width_px - m_left - m_right)
        base_font_px = max(14, round(media.dots_per_mm * 2.5))  # ~20 px @ 203 DPI

        pages: list[RenderedPage] = []

        for receipt in parsed.receipts:
            # The scratch buffer must fit even when the page limit is very small.
            if not _fits_raster(width_px, 64, sec.max_pixels, diagnostics, "receipt"):
                break
            if remaining_pixels < width_px * 64:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="MAX_TOTAL_PIXELS_EXCEEDED",
                        message="Insufficient pixel budget for another receipt.",
                    )
                )
                break
            max_h_px = min(media.max_height_dots, min(remaining_pixels, sec.max_pixels) // width_px)
            # Allocate a compact initial receipt canvas and grow dynamically up to max_h_px
            # so typical receipts do not allocate multi-megabyte native scratch buffers.
            scratch_h = min(max_h_px, 512)
            scratch = image_mod.new("L", (width_px, scratch_h), 255)
            draw = ImageDraw.Draw(scratch)

            def _ensure_scratch(needed_h: int, *, limit_h: int = max_h_px) -> None:
                nonlocal scratch, draw, scratch_h
                target = min(limit_h, needed_h)
                if target <= scratch_h:
                    return
                new_h = scratch_h
                while new_h < target:
                    new_h = min(limit_h, max(target, new_h * 2))
                bigger = image_mod.new("L", (width_px, new_h), 255)
                bigger.paste(scratch, (0, 0))
                scratch.close()
                scratch = bigger
                scratch_h = new_h
                draw = ImageDraw.Draw(scratch)

            cursor_y = m_top
            clipped_any = False
            extracted: list[str] = []
            boxes: list[tuple[str, tuple[int, int, int, int]]] = []

            height_exceeded = False
            try:
                for item in receipt.items:
                    if time.monotonic() - t_start > sec.max_render_seconds:
                        diagnostics.append(
                            RenderDiagnostic(
                                severity=DiagnosticSeverity.ERROR,
                                code="RENDER_TIMEOUT",
                                message=f"Receipt render exceeded {sec.max_render_seconds}s.",
                            )
                        )
                        return pages, diagnostics, RenderCompleteness.FAILED, 1
                    if cursor_y >= max_h_px - m_bottom:
                        height_exceeded = True
                        break

                    if isinstance(item, EscPosFeedItem):
                        cursor_y += item.dots + item.lines * (base_font_px + 6)

                    elif isinstance(item, EscPosLineItem):
                        line_text = "".join(s.text for s in item.spans)
                        extracted.append(line_text)
                        # Measure each span to compute aligned starting x
                        span_patches: list[tuple[Any, bool]] = []
                        total_w = 0
                        max_h = base_font_px + 4
                        line_pixels = 0
                        for span in item.spans:
                            fsize = int(base_font_px * (0.8 if span.font_b else 1.0))
                            needs_uni = any(ord(c) > 127 for c in span.text)
                            with _checkout_font(
                                fsize,
                                bold=(span.bold or span.double_strike),
                                needs_unicode=needs_uni,
                                monospace=True,
                            ) as font:
                                tb = draw.textbbox((0, 0), span.text or " ", font=font)
                                sw = max(1, math.ceil(tb[2] - tb[0]) + 2)
                                sh = max(fsize + 4, math.ceil(tb[3]) + 4)
                                # Scaled patches for a single line are held simultaneously.
                                line_pixels += sw * span.width_scale * sh * span.height_scale
                                if not _fits_raster(
                                    line_pixels, 1, sec.max_pixels, diagnostics, "text"
                                ):
                                    break
                                sp = image_mod.new("L", (sw, sh), 0 if span.invert else 255)
                                sd = ImageDraw.Draw(sp)
                                fg = 255 if span.invert else 0
                                sd.text((0, 0), span.text, fill=fg, font=font)
                                if span.underline > 0:
                                    uy = sh - 2
                                    sd.line([(0, uy), (sw, uy)], fill=fg, width=span.underline)
                            if span.width_scale > 1 or span.height_scale > 1:
                                resized_sp = sp.resize(
                                    (sw * span.width_scale, sh * span.height_scale),
                                    resample=image_mod.Resampling.NEAREST,
                                )
                                sp.close()
                                sp = resized_sp
                            span_patches.append((sp, span.invert))
                            total_w += sp.width
                            max_h = max(max_h, sp.height)

                        if item.x_offset_dots is not None:
                            start_x = m_left + item.x_offset_dots
                        elif item.align == "center":
                            start_x = m_left + max(0, (printable_w - total_w) // 2)
                        elif item.align == "right":
                            start_x = m_left + max(0, printable_w - total_w)
                        else:
                            start_x = m_left

                        if (start_x - m_left) + total_w > printable_w:
                            clipped_any = True
                            diagnostics.append(
                                RenderDiagnostic(
                                    severity=DiagnosticSeverity.WARNING,
                                    code="CONTENT_CLIPPED",
                                    message=(
                                        f"Receipt line {line_text!r} ({total_w}px) exceeds "
                                        f"printable width ({printable_w}px)."
                                    ),
                                )
                            )

                        _ensure_scratch(cursor_y + max_h + m_bottom)
                        cur_x = start_x
                        for sp, is_inv in span_patches:
                            try:
                                y_off = cursor_y + (max_h - sp.height)
                                if is_inv:
                                    scratch.paste(sp, (cur_x, y_off))
                                else:
                                    _composite_bw(scratch, sp, cur_x, y_off)
                                cur_x += sp.width
                            finally:
                                sp.close()
                        boxes.append(
                            ("text", (start_x, cursor_y, start_x + total_w, cursor_y + max_h))
                        )
                        if item.line_spacing_dots is not None:
                            cursor_y += max(max_h, item.line_spacing_dots)
                        else:
                            cursor_y += max_h + 4

                    elif isinstance(item, EscPosBarcodeItem):
                        extracted.append(item.data)
                        try:
                            bars = render_1d_barcode(
                                item.symbology,
                                item.data,
                                module_width=item.module_width,
                                height_px=item.height_dots,
                                max_pixels=sec.max_pixels,
                            )
                        except RasterLimitError as exc:
                            diagnostics.append(exc.diagnostic("GS k"))
                            continue
                        except Exception as exc:
                            diagnostics.append(
                                RenderDiagnostic(
                                    severity=DiagnosticSeverity.WARNING,
                                    code="BARCODE_RENDER_ERROR",
                                    command=f"GS k ({item.symbology})",
                                    message=(
                                        f"Failed to render ESC/POS barcode {item.data!r}: {exc}"
                                    ),
                                )
                            )
                            continue
                        try:
                            bx = (
                                m_left + max(0, (printable_w - bars.width) // 2)
                                if item.align == "center"
                                else (
                                    m_left + max(0, printable_w - bars.width)
                                    if item.align == "right"
                                    else m_left
                                )
                            )
                            b_start_y = cursor_y
                            bar_y = cursor_y
                            has_hri = item.hri_position in (1, 2, 3)
                            est_h = bars.height + (64 if has_hri else 16)
                            _ensure_scratch(cursor_y + est_h + m_bottom)
                            with (
                                _checkout_font(max(12, base_font_px - 4))
                                if has_hri
                                else contextlib.nullcontext(None)
                            ) as hri_font:
                                if item.hri_position in (1, 3) and hri_font is not None:
                                    tb_top = draw.textbbox((0, 0), item.data, font=hri_font)
                                    tw_top = math.ceil(tb_top[2] - tb_top[0])
                                    th_top = math.ceil(tb_top[3] - tb_top[1])
                                    tx_top = (
                                        m_left + max(0, (printable_w - tw_top) // 2)
                                        if item.align == "center"
                                        else (
                                            m_left + max(0, printable_w - tw_top)
                                            if item.align == "right"
                                            else m_left
                                        )
                                    )
                                    draw.text((tx_top, bar_y), item.data, fill=0, font=hri_font)
                                    bar_y += th_top + 4
                                _composite_bw(scratch, bars, bx, bar_y)
                                b_end_y = bar_y + bars.height
                                if item.hri_position in (2, 3) and hri_font is not None:
                                    tb = draw.textbbox((0, 0), item.data, font=hri_font)
                                    tw = math.ceil(tb[2] - tb[0])
                                    th = math.ceil(tb[3] - tb[1])
                                    _ensure_scratch(b_end_y + th + 8 + m_bottom)
                                    tx_bot = (
                                        m_left + max(0, (printable_w - tw) // 2)
                                        if item.align == "center"
                                        else (
                                            m_left + max(0, printable_w - tw)
                                            if item.align == "right"
                                            else m_left
                                        )
                                    )
                                    draw.text(
                                        (tx_bot, b_end_y + 2), item.data, fill=0, font=hri_font
                                    )
                                    b_end_y += th + 6
                            boxes.append(
                                (
                                    f"barcode:{item.symbology}",
                                    (bx, b_start_y, bx + bars.width, b_end_y),
                                )
                            )
                            if bars.width > printable_w:
                                clipped_any = True
                                diagnostics.append(
                                    RenderDiagnostic(
                                        severity=DiagnosticSeverity.WARNING,
                                        code="CONTENT_CLIPPED",
                                        command=f"GS k ({item.symbology})",
                                        message=(
                                            f"Receipt barcode ({bars.width}px) exceeds "
                                            f"printable width ({printable_w}px)."
                                        ),
                                    )
                                )
                            cursor_y = b_end_y + 8
                        finally:
                            bars.close()

                    elif isinstance(item, EscPosQrItem):
                        extracted.append(item.data)
                        try:
                            qr_img = render_qr_code(
                                item.data,
                                scale=item.module_size,
                                error_correction=item.error_correction,
                                max_pixels=sec.max_pixels,
                            )
                        except RasterLimitError as exc:
                            diagnostics.append(exc.diagnostic("GS ( k"))
                            continue
                        except Exception as exc:
                            diagnostics.append(
                                RenderDiagnostic(
                                    severity=DiagnosticSeverity.WARNING,
                                    code="BARCODE_RENDER_ERROR",
                                    command="GS ( k",
                                    message=f"Failed to render ESC/POS QR code: {exc}",
                                )
                            )
                            continue
                        try:
                            qx = (
                                m_left + max(0, (printable_w - qr_img.width) // 2)
                                if item.align == "center"
                                else (
                                    m_left + max(0, printable_w - qr_img.width)
                                    if item.align == "right"
                                    else m_left
                                )
                            )
                            _ensure_scratch(cursor_y + qr_img.height + m_bottom)
                            _composite_bw(scratch, qr_img, qx, cursor_y)
                            boxes.append(
                                (
                                    "barcode:qr",
                                    (qx, cursor_y, qx + qr_img.width, cursor_y + qr_img.height),
                                )
                            )
                            if qr_img.width > printable_w:
                                clipped_any = True
                                diagnostics.append(
                                    RenderDiagnostic(
                                        severity=DiagnosticSeverity.WARNING,
                                        code="CONTENT_CLIPPED",
                                        command="GS ( k",
                                        message=(
                                            f"Receipt QR code ({qr_img.width}px) exceeds "
                                            f"printable width ({printable_w}px)."
                                        ),
                                    )
                                )
                            cursor_y += qr_img.height + 10
                        finally:
                            qr_img.close()

                    elif isinstance(item, EscPosBitmapItem):
                        if item.column_major:
                            # ESC * column-major: one byte per 8-dot vertical block
                            # per column, MSB at the top of each block.
                            bw = item.width_dots or item.width_bytes * 8
                            bh = item.height_dots
                            if bw <= 0 or bh <= 0 or bw * bh > sec.max_pixels:
                                diagnostics.append(
                                    RenderDiagnostic(
                                        severity=DiagnosticSeverity.WARNING,
                                        code="RASTER_TOO_LARGE",
                                        command="ESC *",
                                        message=(
                                            f"ESC * bitmap {bw}x{bh} skipped due to "
                                            f"max_pixels ({sec.max_pixels})."
                                        ),
                                    )
                                )
                                continue
                            bmp_img = image_mod.new("L", (bw, bh), 255)
                            px = bmp_img.load()
                            bpc = max(1, item.bytes_per_column)
                            for col in range(bw):
                                for block in range(bpc):
                                    idx = col * bpc + block
                                    if idx >= len(item.bitmap_bytes):
                                        break
                                    val = item.bitmap_bytes[idx]
                                    for bit in range(8):
                                        row = block * 8 + bit
                                        if row < bh and (val & (0x80 >> bit)):
                                            px[col, row] = 0
                        else:
                            raw_bw = item.width_bytes * 8
                            raw_bh = item.height_dots
                            scale_x = 2 if item.mode in (1, 3, 49, 51) else 1
                            scale_y = 2 if item.mode in (2, 3, 50, 51) else 1
                            bw = raw_bw * scale_x
                            bh = raw_bh * scale_y
                            if raw_bw <= 0 or raw_bh <= 0 or bw * bh > sec.max_pixels:
                                diagnostics.append(
                                    RenderDiagnostic(
                                        severity=DiagnosticSeverity.WARNING,
                                        code="RASTER_TOO_LARGE",
                                        command="GS v 0",
                                        message=(
                                            f"Bitmap {bw}x{bh} skipped due to "
                                            f"max_pixels ({sec.max_pixels})."
                                        ),
                                    )
                                )
                                continue
                            bmp_img = image_mod.new("L", (raw_bw, raw_bh), 255)
                            px = bmp_img.load()
                            for row in range(raw_bh):
                                row_off = row * item.width_bytes
                                for bi in range(item.width_bytes):
                                    if row_off + bi >= len(item.bitmap_bytes):
                                        break
                                    val = item.bitmap_bytes[row_off + bi]
                                    for bit in range(8):
                                        if val & (0x80 >> bit):
                                            px[bi * 8 + bit, row] = 0
                            if scale_x > 1 or scale_y > 1:
                                resized_bmp = bmp_img.resize(
                                    (bw, bh), resample=image_mod.Resampling.NEAREST
                                )
                                bmp_img.close()
                                bmp_img = resized_bmp
                        try:
                            if item.x_offset_dots is not None:
                                bx = m_left + item.x_offset_dots
                            elif item.align == "center":
                                bx = m_left + max(0, (printable_w - bw) // 2)
                            elif item.align == "right":
                                bx = m_left + max(0, printable_w - bw)
                            else:
                                bx = m_left
                            _ensure_scratch(cursor_y + bh + m_bottom)
                            _composite_bw(scratch, bmp_img, bx, cursor_y)
                            boxes.append(("bitmap", (bx, cursor_y, bx + bw, cursor_y + bh)))
                            if (bx - m_left) + bw > printable_w:
                                clipped_any = True
                                diagnostics.append(
                                    RenderDiagnostic(
                                        severity=DiagnosticSeverity.WARNING,
                                        code="CONTENT_CLIPPED",
                                        command="ESC *" if item.column_major else "GS v 0",
                                        message=(
                                            f"Receipt bitmap ({bw}px) exceeds "
                                            f"printable width ({printable_w}px)."
                                        ),
                                    )
                                )
                            if item.line_spacing_dots is not None:
                                cursor_y += max(bh, item.line_spacing_dots)
                            else:
                                cursor_y += bh + 6
                        finally:
                            bmp_img.close()

                    # A final item can cross the bottom edge without another iteration.
                    # Test the content bounds, excluding the trailing feed and spacing.
                    if boxes and boxes[-1][1][3] > max_h_px - m_bottom:
                        height_exceeded = True
                        break

                if height_exceeded:
                    clipped_any = True
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            message=f"Receipt content exceeded max height ({max_h_px} px).",
                        )
                    )
                final_h = min(max_h_px, max(64, cursor_y + m_bottom))
                _ensure_scratch(final_h)
                remaining_pixels -= width_px * final_h
                final_img = scratch.crop((0, 0, width_px, final_h))
                try:
                    if receipt.cut_performed:
                        # Draw subtle dashed paper-cut line at the bottom edge of the receipt
                        cd = ImageDraw.Draw(final_img)
                        for cx in range(0, width_px, 12):
                            cd.line(
                                [(cx, final_h - 2), (min(width_px, cx + 6), final_h - 2)],
                                fill=160,
                                width=1,
                            )

                    dpi = media.effective_dpi
                    exact_dpi = media.effective_dpi_exact
                    pages.append(
                        RenderedPage(
                            page_index=receipt.receipt_index,
                            width_px=width_px,
                            height_px=final_h,
                            dpi=dpi,
                            width_mm=media.dots_to_mm(width_px),
                            height_mm=media.dots_to_mm(final_h),
                            png_bytes=_encode_png(final_img, exact_dpi),
                            pdf_bytes=_encode_pdf(final_img, exact_dpi) if include_pdf else None,
                            clipped=clipped_any,
                            extracted_texts=tuple(extracted),
                            element_boxes=tuple(boxes),
                            cut_performed=receipt.cut_performed,
                        )
                    )
                finally:
                    final_img.close()
            finally:
                scratch.close()

        completeness = _completeness_from_diagnostics(diagnostics, len(pages))
        return pages, diagnostics, completeness, 1


_TSPL_FONT_SIZE_MAP: dict[str, int] = {
    "1": 16,
    "2": 21,
    "3": 24,
    "4": 32,
    "5": 48,
    "6": 60,
    "7": 72,
    "8": 160,
}

# Rotation letter (Pillow/ZPL convention) keyed by quarter-turns CW:
# 0 = N (normal), 1 = R (90 CW), 2 = I (180), 3 = B (90 CCW / 270 CW).
_ROT_BY_CODE: dict[int, str] = {0: "N", 1: "R", 2: "I", 3: "B"}
# TSPL DIRECTION n (1 = normal) -> additional quarter-turns applied to fields.
_DIRECTION_OFFSET: dict[int, int] = {0: 1, 1: 0, 2: 2, 3: 3}


def _tspl_font_size(font: str) -> int:
    key = (font or "3").strip().upper()
    if key in _TSPL_FONT_SIZE_MAP:
        return _TSPL_FONT_SIZE_MAP[key]
    match = re.match(r"\d+", key)
    if match:
        return _TSPL_FONT_SIZE_MAP.get(match.group(0), 24)
    return 24


class PillowTsplBackend:
    """Offline Apache-2.0-compatible TSPL / TSPL2 label rasterizer backed by Pillow."""

    backend_name: str = "pillow-tspl"
    language: str = "tspl"

    def render(
        self,
        raw_bytes: bytes,
        media: MediaConfig,
        *,
        limits: SecurityLimits | None = None,
        include_pdf: bool = False,
        include_svg: bool = False,
        initial_state: TsplParserState | None = None,
    ) -> tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness, int]:
        pages, diagnostics, completeness, total_copies, _ = self.render_with_state(
            raw_bytes,
            media,
            limits=limits,
            include_pdf=include_pdf,
            include_svg=include_svg,
            initial_state=initial_state,
        )
        return pages, diagnostics, completeness, total_copies

    def render_with_state(
        self,
        raw_bytes: bytes,
        media: MediaConfig,
        *,
        limits: SecurityLimits | None = None,
        include_pdf: bool = False,
        include_svg: bool = False,
        initial_state: TsplParserState | None = None,
    ) -> tuple[
        list[RenderedPage], list[RenderDiagnostic], RenderCompleteness, int, TsplParserState
    ]:
        image_mod, _, _, _ = require_printing_extras()
        from PIL import ImageDraw, ImageOps

        sec = limits or SecurityLimits()
        t_start = time.monotonic()
        parsed = parse_tspl(raw_bytes, limits=sec, initial_state=initial_state)
        diagnostics = list(parsed.diagnostics)

        if not parsed.labels:
            return [], diagnostics, RenderCompleteness.FAILED, 0, parsed.final_state

        pages: list[RenderedPage] = []
        total_copies = 1
        cumulative_pixels = 0

        for label in parsed.labels:
            if len(pages) >= sec.max_pages_per_job:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="MAX_PAGES_EXCEEDED",
                        message=f"TSPL job exceeded max_pages_per_job ({sec.max_pages_per_job}).",
                    )
                )
                break

            if time.monotonic() - t_start > sec.max_render_seconds:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="RENDER_TIMEOUT",
                        message=(
                            f"Rendering exceeded max_render_seconds ({sec.max_render_seconds}s)."
                        ),
                    )
                )
                break

            if label.width_dots is not None and label.height_dots is not None:
                width_px = label.width_dots
                height_px = label.height_dots
            elif label.width_mm is not None and label.height_mm is not None:
                width_px = media.mm_to_dots(label.width_mm)
                height_px = media.mm_to_dots(label.height_mm)
            else:
                width_px = media.width_dots
                height_px = media.height_dots
            width_px = max(1, width_px)
            height_px = max(1, height_px)

            if width_px * height_px > sec.max_pixels:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="RASTER_TOO_LARGE",
                        message=(
                            f"Requested label raster {width_px}x{height_px} exceeds "
                            f"max_pixels ({sec.max_pixels})."
                        ),
                    )
                )
                continue

            if cumulative_pixels + (width_px * height_px) > sec.max_total_pixels_per_job:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="MAX_TOTAL_PIXELS_EXCEEDED",
                        message=(
                            f"Cumulative label pixels ({cumulative_pixels + width_px * height_px}) "
                            f"exceed max_total_pixels_per_job ({sec.max_total_pixels_per_job})."
                        ),
                    )
                )
                break

            copies = label.copies
            if copies > sec.max_copies_per_job:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="COPIES_CLAMPED",
                        message=(
                            f"Requested PRINT copies {copies} clamped to security limit "
                            f"({sec.max_copies_per_job})."
                        ),
                    )
                )
                copies = sec.max_copies_per_job

            page, page_diags = self._render_label(
                label,
                media=media,
                limits=sec,
                image_mod=image_mod,
                image_draw_mod=ImageDraw,
                image_ops_mod=ImageOps,
                include_pdf=include_pdf,
                include_svg=include_svg,
            )
            diagnostics.extend(page_diags)
            if page is not None:
                cumulative_pixels += page.width_px * page.height_px
                pages.append(page)
            total_copies = max(total_copies, copies)

        completeness = _completeness_from_diagnostics(diagnostics, len(pages))
        return pages, diagnostics, completeness, total_copies, parsed.final_state

    def _render_label(
        self,
        label: TsplLabel,
        *,
        media: MediaConfig,
        limits: SecurityLimits,
        image_mod: Any,
        image_draw_mod: Any,
        image_ops_mod: Any,
        include_pdf: bool,
        include_svg: bool,
    ) -> tuple[RenderedPage | None, list[RenderDiagnostic]]:
        diags: list[RenderDiagnostic] = []
        width_px = (
            label.width_dots
            if label.width_dots is not None
            else media.mm_to_dots(label.width_mm)
            if label.width_mm is not None
            else media.width_dots
        )
        height_px = (
            label.height_dots
            if label.height_dots is not None
            else media.mm_to_dots(label.height_mm)
            if label.height_mm is not None
            else media.height_dots
        )
        width_px = max(1, width_px)
        height_px = max(1, height_px)

        canvas = image_mod.new("L", (width_px, height_px), 255)
        ox = media.origin_x_dots + media.mm_to_dots(media.margin_left_mm)
        oy = media.origin_y_dots + media.mm_to_dots(media.margin_top_mm)
        ox += label.reference_x
        oy += label.reference_y
        printable = (
            media.mm_to_dots(media.margin_left_mm),
            media.mm_to_dots(media.margin_top_mm),
            max(1, width_px - media.mm_to_dots(media.margin_right_mm)),
            max(1, height_px - media.mm_to_dots(media.margin_bottom_mm)),
        )

        clipped_any = False
        extracted_texts: list[str] = []
        element_boxes: list[tuple[str, tuple[int, int, int, int]]] = []
        svg_parts: list[str] = []
        rotate_180 = int(label.direction) == 0
        if include_svg:
            svg_parts.append(
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_px}" '
                f'height="{height_px}" viewBox="0 0 {width_px} {height_px}">'
                f'<rect width="100%" height="100%" fill="white"/>'
            )
            if label.mirror:
                svg_parts.append(f'<g transform="translate({width_px}, 0) scale(-1, 1)">')
            if rotate_180:
                svg_parts.append(f'<g transform="translate({width_px}, {height_px}) rotate(180)">')

        def _rot_letter(elem_rotation: int) -> str:
            return _ROT_BY_CODE.get(int(elem_rotation) % 4, "N")

        for idx, elem in enumerate(label.elements):
            if idx >= limits.max_elements_per_page:
                diags.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="MAX_ELEMENTS_EXCEEDED",
                        message=(
                            f"TSPL label exceeded max_elements_per_page "
                            f"({limits.max_elements_per_page})."
                        ),
                    )
                )
                break

            base_x = ox
            base_y = oy

            if isinstance(elem, TsplTextElement):
                extracted_texts.append(elem.text)
                needs_uni = any(ord(c) > 127 for c in elem.text)
                base_font_size = _tspl_font_size(elem.font)
                measure_draw = _get_measure_draw(image_mod, image_draw_mod)
                with _checkout_font(base_font_size, needs_unicode=needs_uni) as font:
                    tb = measure_draw.textbbox((0, 0), elem.text, font=font)
                    base_w = max(1, int(tb[2] - tb[0])) + 4
                    base_h = max(1, int(tb[3] - tb[1])) + 4
                    scaled_w = base_w * elem.x_multiplier
                    scaled_h = base_h * elem.y_multiplier
                    if (
                        base_w * base_h > limits.max_pixels
                        or scaled_w * scaled_h > limits.max_pixels
                    ):
                        diags.append(
                            RenderDiagnostic(
                                severity=DiagnosticSeverity.WARNING,
                                code="RASTER_TOO_LARGE",
                                command="TEXT",
                                message=(
                                    f"Text patch {scaled_w}x{scaled_h} exceeds "
                                    f"max_pixels ({limits.max_pixels})."
                                ),
                            )
                        )
                        continue
                    patch = image_mod.new("L", (base_w, base_h), 255)
                    draw = image_draw_mod.Draw(patch)
                    draw.text((2 - tb[0], 2 - tb[1]), elem.text, fill=0, font=font)
                if elem.x_multiplier != 1 or elem.y_multiplier != 1:
                    resized_t = patch.resize((scaled_w, scaled_h), image_mod.Resampling.NEAREST)
                    patch.close()
                    patch = resized_t
                rotated = _rotate_zpl_patch(patch, _rot_letter(elem.rotation))
                try:
                    x0 = base_x + elem.x
                    y0 = base_y + elem.y
                    _composite_bw(canvas, rotated, x0, y0)
                    rot_w, rot_h = rotated.width, rotated.height
                finally:
                    if rotated is not patch:
                        rotated.close()
                    patch.close()
                box = (x0, y0, x0 + rot_w, y0 + rot_h)
                element_boxes.append(("text", box))
                if include_svg:
                    deg = (elem.rotation % 4) * 90
                    svg_parts.append(
                        f'<text x="{x0}" y="{y0 + max(8, base_font_size * elem.y_multiplier)}" '
                        f'transform="rotate({deg} {x0} {y0})" '
                        f'font-family="sans-serif" font-size="{base_font_size}" fill="black">'
                        f"{_svg_escape(elem.text)}</text>"
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="TEXT",
                            message=f"Text {elem.text!r} box {box} extends outside printable area.",
                        )
                    )

            elif isinstance(elem, TsplBoxElement):
                x1 = base_x + elem.x1
                y1 = base_y + elem.y1
                x2 = base_x + elem.x2
                y2 = base_y + elem.y2
                w = max(1, x2 - x1)
                h = max(1, y2 - y1)
                if w * h > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command="BOX",
                            message=f"Box patch {w}x{h} exceeds max_pixels ({limits.max_pixels}).",
                        )
                    )
                    continue
                t = max(1, min(elem.thickness, w, h))
                patch = image_mod.new("L", (w, h), 255)
                draw = image_draw_mod.Draw(patch)
                draw.rectangle([0, 0, w - 1, h - 1], outline=0, width=t)
                _composite_bw(canvas, patch, x1, y1)
                box = (x1, y1, x1 + w, y1 + h)
                element_boxes.append(("box", box))
                if include_svg:
                    if 2 * t >= min(w, h):
                        svg_parts.append(
                            f'<rect x="{x1}" y="{y1}" width="{w}" height="{h}" fill="black"/>'
                        )
                    else:
                        half = t / 2.0
                        svg_parts.append(
                            f'<rect x="{x1 + half:g}" y="{y1 + half:g}" '
                            f'width="{w - t:g}" height="{h - t:g}" '
                            f'fill="none" stroke="black" stroke-width="{t}"/>'
                        )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="BOX",
                            message=f"Box {box} extends outside printable area {printable}.",
                        )
                    )

            elif isinstance(elem, TsplBarElement):
                x1 = base_x + elem.x
                y1 = base_y + elem.y
                w = max(1, elem.width)
                h = max(1, elem.height)
                if w * h > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command="BAR",
                            message=f"Bar patch {w}x{h} exceeds max_pixels ({limits.max_pixels}).",
                        )
                    )
                    continue
                patch = image_mod.new("L", (w, h), 0)
                _composite_bw(canvas, patch, x1, y1)
                box = (x1, y1, x1 + w, y1 + h)
                element_boxes.append(("bar", box))
                if include_svg:
                    svg_parts.append(
                        f'<rect x="{x1}" y="{y1}" width="{w}" height="{h}" fill="black"/>'
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="BAR",
                            message=f"Bar {box} extends outside printable area {printable}.",
                        )
                    )

            elif isinstance(elem, TsplCircleElement):
                x1 = base_x + elem.x
                y1 = base_y + elem.y
                d = max(1, elem.diameter)
                if d * d > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command="CIRCLE",
                            message=f"Circle {d}x{d} exceeds max_pixels ({limits.max_pixels}).",
                        )
                    )
                    continue
                t = max(1, min(elem.thickness, d))
                patch = image_mod.new("L", (d, d), 255)
                draw = image_draw_mod.Draw(patch)
                if 2 * t >= d:
                    draw.ellipse([0, 0, d - 1, d - 1], fill=0, outline=0)
                else:
                    draw.ellipse([0, 0, d - 1, d - 1], outline=0, width=t)
                _composite_bw(canvas, patch, x1, y1)
                box = (x1, y1, x1 + d, y1 + d)
                element_boxes.append(("circle", box))
                if include_svg:
                    cx_svg = x1 + d / 2.0
                    cy_svg = y1 + d / 2.0
                    if 2 * t >= d:
                        svg_parts.append(
                            f'<circle cx="{cx_svg:g}" cy="{cy_svg:g}" '
                            f'r="{d / 2.0:g}" fill="black"/>'
                        )
                    else:
                        svg_parts.append(
                            f'<circle cx="{cx_svg:g}" cy="{cy_svg:g}" r="{(d - t) / 2.0:g}" '
                            f'fill="none" stroke="black" stroke-width="{t}"/>'
                        )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="CIRCLE",
                            message=f"Circle {box} extends outside printable area {printable}.",
                        )
                    )

            elif isinstance(elem, TsplEllipseElement):
                x1 = base_x + elem.x
                y1 = base_y + elem.y
                w = max(1, elem.width)
                h = max(1, elem.height)
                if w * h > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command="ELLIPSE",
                            message=f"Ellipse {w}x{h} exceeds max_pixels ({limits.max_pixels}).",
                        )
                    )
                    continue
                t = max(1, min(elem.thickness, w, h))
                patch = image_mod.new("L", (w, h), 255)
                draw = image_draw_mod.Draw(patch)
                if 2 * t >= min(w, h):
                    draw.ellipse([0, 0, w - 1, h - 1], fill=0, outline=0)
                else:
                    draw.ellipse([0, 0, w - 1, h - 1], outline=0, width=t)
                _composite_bw(canvas, patch, x1, y1)
                box = (x1, y1, x1 + w, y1 + h)
                element_boxes.append(("ellipse", box))
                if include_svg:
                    cx_svg = x1 + w / 2.0
                    cy_svg = y1 + h / 2.0
                    if 2 * t >= min(w, h):
                        svg_parts.append(
                            f'<ellipse cx="{cx_svg:g}" cy="{cy_svg:g}" '
                            f'rx="{w / 2.0:g}" ry="{h / 2.0:g}" fill="black"/>'
                        )
                    else:
                        svg_parts.append(
                            f'<ellipse cx="{cx_svg:g}" cy="{cy_svg:g}" '
                            f'rx="{(w - t) / 2.0:g}" ry="{(h - t) / 2.0:g}" '
                            f'fill="none" stroke="black" stroke-width="{t}"/>'
                        )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="ELLIPSE",
                            message=f"Ellipse {box} extends outside printable area {printable}.",
                        )
                    )

            elif isinstance(elem, TsplDiagonalElement):
                ax1 = base_x + elem.x1
                ay1 = base_y + elem.y1
                ax2 = base_x + elem.x2
                ay2 = base_y + elem.y2
                t = max(1, elem.thickness)
                pad = t // 2 + 1
                bx0 = min(ax1, ax2) - pad
                by0 = min(ay1, ay2) - pad
                bx1 = max(ax1, ax2) + pad + 1
                by1 = max(ay1, ay2) + pad + 1
                pw = max(1, bx1 - bx0)
                ph = max(1, by1 - by0)
                if pw * ph > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command="DIAGONAL",
                            message=f"Diagonal {pw}x{ph} exceeds max_pixels ({limits.max_pixels}).",
                        )
                    )
                    continue
                patch = image_mod.new("L", (pw, ph), 255)
                draw = image_draw_mod.Draw(patch)
                draw.line([(ax1 - bx0, ay1 - by0), (ax2 - bx0, ay2 - by0)], fill=0, width=t)
                _composite_bw(canvas, patch, bx0, by0)
                box = (bx0, by0, bx1, by1)
                element_boxes.append(("diagonal", box))
                if include_svg:
                    svg_parts.append(
                        f'<line x1="{ax1}" y1="{ay1}" x2="{ax2}" y2="{ay2}" '
                        f'stroke="black" stroke-width="{t}" stroke-linecap="butt"/>'
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="DIAGONAL",
                            message=f"Diagonal {box} extends outside printable area {printable}.",
                        )
                    )

            elif isinstance(elem, TsplDataMatrixElement):
                extracted_texts.append(elem.data)
                try:
                    dm_img = render_datamatrix(
                        elem.data,
                        scale=elem.module_size,
                        quiet_zone_px=max(4, elem.module_size * 2),
                        max_pixels=limits.max_pixels,
                    )
                except RasterLimitError as exc:
                    diags.append(exc.diagnostic("DMATRIX"))
                    continue
                except Exception as exc:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="BARCODE_RENDER_ERROR",
                            command="DMATRIX",
                            message=f"Failed to render Data Matrix ({elem.data!r}): {exc}",
                        )
                    )
                    continue
                rotated = _rotate_zpl_patch(dm_img, _rot_letter(elem.rotation))
                x0 = base_x + elem.x
                y0 = base_y + elem.y
                _composite_bw(canvas, rotated, x0, y0)
                box = (x0, y0, x0 + rotated.width, y0 + rotated.height)
                element_boxes.append(("barcode:datamatrix", box))
                if include_svg:
                    svg_parts.append(
                        f'<rect x="{x0}" y="{y0}" width="{rotated.width}" '
                        f'height="{rotated.height}" fill="none" stroke="#666" '
                        f'stroke-dasharray="4 2"/>'
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="DMATRIX",
                            message=f"Data Matrix {box} extends outside printable area.",
                        )
                    )

            elif isinstance(elem, TsplBarcodeElement):
                extracted_texts.append(elem.data)
                try:
                    bars = render_1d_barcode(
                        elem.symbology,
                        elem.data,
                        module_width=elem.narrow,
                        height_px=elem.height,
                        quiet_zone_px=0,
                        max_pixels=limits.max_pixels,
                    )
                except RasterLimitError as exc:
                    diags.append(exc.diagnostic(f"BARCODE:{elem.symbology}"))
                    continue
                except Exception as exc:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="BARCODE_RENDER_ERROR",
                            command=f"BARCODE:{elem.symbology}",
                            message=f"Failed to encode {elem.symbology} ({elem.data!r}): {exc}",
                        )
                    )
                    continue
                bc_img = bars
                if elem.human_readable:
                    with _checkout_font(max(12, min(22, elem.height // 3))) as hri_font:
                        m_draw = _get_measure_draw(image_mod, image_draw_mod)
                        tb = m_draw.textbbox((0, 0), elem.data, font=hri_font)
                        tw, th = tb[2] - tb[0], tb[3] + 4
                        total_w = max(bars.width, tw + 8)
                        total_h = bars.height + th + 6
                        if total_w * total_h > limits.max_pixels:
                            bars.close()
                            diags.append(
                                RenderDiagnostic(
                                    severity=DiagnosticSeverity.WARNING,
                                    code="RASTER_TOO_LARGE",
                                    command=f"BARCODE:{elem.symbology}",
                                    message=(
                                        f"Barcode {total_w}x{total_h} exceeds "
                                        f"max_pixels ({limits.max_pixels})."
                                    ),
                                )
                            )
                            continue
                        bc_img = image_mod.new("L", (total_w, total_h), 255)
                        d = image_draw_mod.Draw(bc_img)
                        bx = (total_w - bars.width) // 2
                        d.text((bx, bars.height + 2), elem.data, fill=0, font=hri_font)
                        bc_img.paste(bars, (bx, 0))
                    bars.close()
                elif bc_img.width * bc_img.height > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command=f"BARCODE:{elem.symbology}",
                            message=(
                                f"Barcode {bc_img.width}x{bc_img.height} exceeds "
                                f"max_pixels ({limits.max_pixels})."
                            ),
                        )
                    )
                    continue
                rotated = _rotate_zpl_patch(bc_img, _rot_letter(elem.rotation))
                x0 = base_x + elem.x
                y0 = base_y + elem.y
                _composite_bw(canvas, rotated, x0, y0)
                box = (x0, y0, x0 + rotated.width, y0 + rotated.height)
                element_boxes.append((f"barcode:{elem.symbology}", box))
                if include_svg:
                    svg_parts.append(
                        f'<rect x="{x0}" y="{y0}" width="{rotated.width}" '
                        f'height="{rotated.height}" fill="none" stroke="#666" '
                        f'stroke-dasharray="4 2"/>'
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command=f"BARCODE:{elem.symbology}",
                            message=f"Barcode {elem.symbology} extends outside printable area.",
                        )
                    )

            elif isinstance(elem, TsplQrElement):
                extracted_texts.append(elem.data)
                try:
                    qr_img = render_qr_code(
                        elem.data,
                        scale=elem.scale,
                        error_correction=elem.error_correction,
                        max_pixels=limits.max_pixels,
                    )
                except RasterLimitError as exc:
                    diags.append(exc.diagnostic("QRCODE"))
                    continue
                except Exception as exc:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="BARCODE_RENDER_ERROR",
                            command="QRCODE",
                            message=f"Failed to render QR code ({elem.data!r}): {exc}",
                        )
                    )
                    continue
                if qr_img.width * qr_img.height > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command="QRCODE",
                            message=(
                                f"QR code {qr_img.width}x{qr_img.height} exceeds "
                                f"max_pixels ({limits.max_pixels})."
                            ),
                        )
                    )
                    continue
                rotated = _rotate_zpl_patch(qr_img, _rot_letter(elem.rotation))
                x0 = base_x + elem.x
                y0 = base_y + elem.y
                _composite_bw(canvas, rotated, x0, y0)
                box = (x0, y0, x0 + rotated.width, y0 + rotated.height)
                element_boxes.append(("barcode:qr", box))
                if include_svg:
                    svg_parts.append(
                        f'<rect x="{x0}" y="{y0}" width="{rotated.width}" '
                        f'height="{rotated.height}" fill="none" stroke="#666" '
                        f'stroke-dasharray="4 2"/>'
                    )
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="QRCODE",
                            message=f"QR code box {box} extends outside printable area.",
                        )
                    )

            elif isinstance(elem, TsplBitmapElement):
                bw = elem.bytes_per_row * 8
                bh = elem.total_rows
                if bw * bh > limits.max_pixels:
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="RASTER_TOO_LARGE",
                            command="BITMAP",
                            message=f"Bitmap {bw}x{bh} skipped due to pixel limit.",
                        )
                    )
                    continue
                patch = image_mod.new("L", (bw, bh), 255)
                px = patch.load()
                for row in range(bh):
                    row_off = row * elem.bytes_per_row
                    for byte_i in range(elem.bytes_per_row):
                        idx_b = row_off + byte_i
                        if idx_b >= len(elem.bitmap_bytes):
                            break
                        val = elem.bitmap_bytes[idx_b]
                        for bit in range(8):
                            # TSPL2 BITMAP polarity: 0 bit = black dot, 1 bit = white (no dot)
                            if not (val & (0x80 >> bit)):
                                px[byte_i * 8 + bit, row] = 0
                x1 = base_x + elem.x
                y1 = base_y + elem.y
                if elem.mode == 0:
                    _composite_bw(canvas, patch, x1, y1, overwrite=True)
                elif elem.mode == 2:
                    _composite_bw(canvas, patch, x1, y1, reverse=True)
                else:
                    _composite_bw(canvas, patch, x1, y1)
                box = (x1, y1, x1 + bw, y1 + bh)
                element_boxes.append(("bitmap", box))
                if _is_clipped(box, printable):
                    clipped_any = True
                    diags.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="CONTENT_CLIPPED",
                            command="BITMAP",
                            message=f"Bitmap {box} extends outside printable area {printable}.",
                        )
                    )

        if rotate_180:
            canvas = canvas.transpose(image_mod.Transpose.ROTATE_180)
            element_boxes = [
                (kind, (width_px - x1, height_px - y1, width_px - x0, height_px - y0))
                for kind, (x0, y0, x1, y1) in element_boxes
            ]

        if label.mirror:
            canvas = image_ops_mod.mirror(canvas)
            element_boxes = [
                (kind, (width_px - x1, y0, width_px - x0, y1))
                for kind, (x0, y0, x1, y1) in element_boxes
            ]

        svg_text: str | None = None
        if include_svg:
            if rotate_180:
                svg_parts.append("</g>")
            if label.mirror:
                svg_parts.append("</g>")
            svg_parts.append("</svg>")
            svg_text = "\n".join(svg_parts)

        dpi = media.effective_dpi
        exact_dpi = media.effective_dpi_exact
        try:
            png_bytes = _encode_png(canvas, exact_dpi)
            pdf_bytes = _encode_pdf(canvas, exact_dpi) if include_pdf else None
        finally:
            canvas.close()
        page = RenderedPage(
            page_index=label.label_index,
            width_px=width_px,
            height_px=height_px,
            dpi=dpi,
            width_mm=media.dots_to_mm(width_px),
            height_mm=media.dots_to_mm(height_px),
            png_bytes=png_bytes,
            pdf_bytes=pdf_bytes,
            svg_text=svg_text,
            clipped=clipped_any,
            extracted_texts=tuple(extracted_texts),
            element_boxes=tuple(element_boxes),
        )
        return page, diags


def _svg_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
