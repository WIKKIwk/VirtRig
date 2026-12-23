"""Deterministic Epson ESC/POS byte-stream parser with explicit unsupported-command diagnostics."""

from __future__ import annotations

from dataclasses import dataclass, field

from virtrig.printing.models import DiagnosticSeverity, RenderDiagnostic, SecurityLimits

ESC = 0x1B
GS = 0x1D
FS = 0x1C
DLE = 0x10

_CODEPAGE_MAP: dict[int, str] = {
    0: "cp437",
    2: "cp850",
    3: "cp860",
    4: "cp863",
    5: "cp865",
    16: "cp1252",
    17: "cp866",
    18: "cp852",
    19: "cp858",
    60: "cp855",
    61: "cp857",
    62: "cp862",
    63: "cp864",
    64: "cp737",
    65: "cp851",
    66: "cp869",
    72: "cp1250",
    73: "cp1251",
    74: "cp1253",
    75: "cp1254",
    76: "cp1255",
    78: "cp1257",
    255: "utf-8",
}


@dataclass(frozen=True)
class EscPosTextSpan:
    text: str
    bold: bool = False
    underline: int = 0
    invert: bool = False
    width_scale: int = 1
    height_scale: int = 1
    font_b: bool = False
    double_strike: bool = False


@dataclass(frozen=True)
class EscPosLineItem:
    align: str  # left, center, right
    spans: tuple[EscPosTextSpan, ...]
    line_spacing_dots: int | None = None
    x_offset_dots: int | None = None


@dataclass(frozen=True)
class EscPosFeedItem:
    lines: int = 0
    dots: int = 0


@dataclass(frozen=True)
class EscPosBarcodeItem:
    symbology: str  # code128, code39, ean13, upca
    data: str
    align: str = "center"
    height_dots: int = 80
    module_width: int = 2
    hri_position: int = 2  # 0=none, 1=above, 2=below, 3=both


@dataclass(frozen=True)
class EscPosQrItem:
    data: str
    align: str = "center"
    module_size: int = 4
    error_correction: str = "M"


@dataclass(frozen=True)
class EscPosBitmapItem:
    width_bytes: int
    height_dots: int
    bitmap_bytes: bytes
    align: str = "center"
    mode: int = 0
    # ESC * column-major layout (see parse_escpos): data is ordered by column,
    # each column holding ``bytes_per_column`` bytes (1 for 8-dot modes,
    # 3 for 24-dot modes), MSB at the top. GS v 0 items keep the historical
    # row-major layout (``column_major=False``, ``width_dots=0``).
    width_dots: int = 0
    bytes_per_column: int = 1
    column_major: bool = False
    x_offset_dots: int | None = None
    line_spacing_dots: int | None = None


EscPosItem = EscPosLineItem | EscPosFeedItem | EscPosBarcodeItem | EscPosQrItem | EscPosBitmapItem


@dataclass
class EscPosReceipt:
    receipt_index: int
    items: list[EscPosItem] = field(default_factory=list)
    cut_performed: bool = False


@dataclass
class EscPosParsedJob:
    receipts: list[EscPosReceipt] = field(default_factory=list)
    diagnostics: list[RenderDiagnostic] = field(default_factory=list)


def _align_name(val: int) -> str:
    if val in (1, ord("1")):
        return "center"
    if val in (2, ord("2")):
        return "right"
    return "left"


def _strip_code128_prefix(raw: str) -> str:
    """Strip ESC/POS GS k 73 subset selection headers like ``{A``, ``{B``, ``{C``."""
    out = raw
    for prefix in ("{A", "{B", "{C"):
        if out.startswith(prefix):
            out = out[2:]
            break
    return out


def next_stream_command(data: bytearray, offset: int) -> tuple[int, int | None]:
    """Find a cut or status request outside supported command parameters.

    With no complete command, return the resume position and None. A known
    payload length can advance that position beyond the current TCP fragment.
    """
    i, n = offset, len(data)
    while i < n:
        lead = data[i]
        if lead not in (ESC, GS, FS, DLE):
            i += 1
            continue
        if i + 2 > n:
            break
        cmd = data[i + 1]
        if lead == DLE:
            if cmd in (4, 5):
                return i, i + 3 if i + 3 <= n else None
            i += 1
        elif lead == ESC:
            if cmd == ord("*"):
                # ESC * <m> <nL> <nH> <data...>: data may contain control
                # bytes (incl. GS V); skip mode-dependent column payload.
                if i + 5 > n:
                    break
                esc_mode = data[i + 2]
                if esc_mode in (0, 1, 32, 33):
                    ncols = data[i + 3] + (data[i + 4] << 8)
                    bpc = 3 if esc_mode in (32, 33) else 1
                    i += 5 + ncols * bpc
                else:
                    i += 5
            else:
                i += (
                    5
                    if cmd == ord("p")
                    else 4
                    if cmd == ord("$")
                    else 3
                    if cmd in b"aE-M!dJt3GR"
                    else 2
                )
        elif lead == FS:
            i += 2
        elif cmd in b"Vv(kL":
            if i + 3 > n:
                break
            mode = data[i + 2]
            if cmd == ord("L"):
                if i + 4 > n:
                    break
                i += 4
                continue
            if cmd == ord("V"):
                end = i + (4 if mode in (65, 66) else 3)
                return i, end if end <= n else None
            if cmd == ord("v") and mode == ord("0"):
                if i + 8 > n:
                    break
                width = data[i + 4] + (data[i + 5] << 8)
                height = data[i + 6] + (data[i + 7] << 8)
                i += 8 + width * height
            elif cmd == ord("(") and mode == ord("k"):
                if i + 5 > n:
                    break
                i += 5 + data[i + 3] + (data[i + 4] << 8)
            elif cmd == ord("k") and mode in (65, 67, 69, 73):
                if i + 4 > n:
                    break
                i += 4 + data[i + 3]
            elif cmd == ord("k") and mode in (0, 2, 4):
                end = data.find(b"\x00", i + 3)
                if end < 0:
                    break
                i = end + 1
            else:
                i += 3 if cmd == ord("k") else 2
        else:
            i += 3 if cmd in b"!BhwHf" else 2
    return i, None


def parse_escpos(raw_bytes: bytes, *, limits: SecurityLimits | None = None) -> EscPosParsedJob:
    """Parse an Epson ESC/POS byte stream into structured receipt items and diagnostics."""
    sec = limits or SecurityLimits()
    result = EscPosParsedJob()

    if len(raw_bytes) > sec.max_job_bytes:
        result.diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.ERROR,
                code="JOB_TOO_LARGE",
                message=(
                    f"ESC/POS job size {len(raw_bytes)} bytes exceeds limit "
                    f"({sec.max_job_bytes} bytes)."
                ),
            )
        )
        return result

    if not raw_bytes:
        return result

    # Active parser style state
    align = "left"
    bold = False
    double_strike = False
    underline = 0
    invert = False
    width_scale = 1
    height_scale = 1
    font_b = False
    line_spacing_dots: int | None = None
    left_margin_dots = 0
    abs_pos_dots: int | None = None
    encoding = "utf-8"

    bc_height = 80
    bc_width = 2
    bc_hri = 2

    qr_size = 4
    qr_ecc = "M"
    qr_buffer = ""

    receipts: list[EscPosReceipt] = []
    current = EscPosReceipt(receipt_index=0)
    line_spans: list[EscPosTextSpan] = []
    text_buf = bytearray()

    def _reset_style() -> None:
        nonlocal align, bold, double_strike, underline, invert
        nonlocal width_scale, height_scale, font_b, line_spacing_dots
        nonlocal left_margin_dots, abs_pos_dots
        align = "left"
        bold = False
        double_strike = False
        underline = 0
        invert = False
        width_scale = 1
        height_scale = 1
        font_b = False
        line_spacing_dots = None
        left_margin_dots = 0
        abs_pos_dots = None

    def _decode_bytes(buf: bytes) -> str:
        if encoding == "utf-8":
            try:
                return buf.decode("utf-8")
            except UnicodeDecodeError:
                return buf.decode("cp437", errors="replace")
        return buf.decode(encoding, errors="replace")

    elements = 0

    def _reserve_element() -> bool:
        nonlocal elements
        elements += 1
        if elements == sec.max_elements_per_page + 1:
            result.diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="ELEMENT_LIMIT_EXCEEDED",
                    message=f"Exceeded max_elements_per_page ({sec.max_elements_per_page}).",
                )
            )
        return elements <= sec.max_elements_per_page

    def _add_item(item: EscPosItem) -> None:
        # A styled line already reserved one element per rendered span.
        if isinstance(item, EscPosLineItem) or _reserve_element():
            current.items.append(item)

    def _flush_span() -> None:
        if text_buf:
            if not _reserve_element():
                text_buf.clear()
                return
            line_spans.append(
                EscPosTextSpan(
                    text=_decode_bytes(bytes(text_buf)),
                    bold=bold,
                    underline=underline,
                    invert=invert,
                    width_scale=width_scale,
                    height_scale=height_scale,
                    font_b=font_b,
                    double_strike=double_strike,
                )
            )
            text_buf.clear()

    def _effective_x_offset() -> int | None:
        if abs_pos_dots is not None:
            return left_margin_dots + abs_pos_dots
        if left_margin_dots > 0:
            return left_margin_dots
        return None

    def _flush_line(*, emit_blank: bool = False) -> None:
        nonlocal abs_pos_dots
        _flush_span()
        if line_spans:
            _add_item(
                EscPosLineItem(
                    align=align,
                    spans=tuple(line_spans),
                    line_spacing_dots=line_spacing_dots,
                    x_offset_dots=_effective_x_offset(),
                )
            )
            line_spans.clear()
            abs_pos_dots = None
        elif emit_blank:
            _add_item(EscPosFeedItem(lines=1))
            abs_pos_dots = None

    n = len(raw_bytes)
    i = 0

    while i < n:
        b = raw_bytes[i]

        if b == 0x0A:  # LF
            _flush_line(emit_blank=True)
            i += 1
            continue

        if b == 0x0D:  # CR
            i += 1
            continue

        if b == ESC and i + 1 < n:
            _flush_span()
            cmd = raw_bytes[i + 1]
            if cmd == ord("@"):  # ESC @ — Initialize
                _flush_line(emit_blank=False)
                _reset_style()
                i += 2
            elif cmd == ord("a") and i + 2 < n:  # ESC a n — Align
                align = _align_name(raw_bytes[i + 2])
                i += 3
            elif cmd == ord("E") and i + 2 < n:  # ESC E n — Bold
                bold = bool(raw_bytes[i + 2] & 1)
                i += 3
            elif cmd == ord("-") and i + 2 < n:  # ESC - n — Underline
                val = raw_bytes[i + 2]
                underline = 0 if val in (0, ord("0")) else (2 if val in (2, ord("2")) else 1)
                i += 3
            elif cmd == ord("M") and i + 2 < n:  # ESC M n — Font A/B
                font_b = raw_bytes[i + 2] in (1, ord("1"))
                i += 3
            elif cmd == ord("!") and i + 2 < n:  # ESC ! n — Print mode
                mode = raw_bytes[i + 2]
                font_b = bool(mode & 0x01)
                bold = bool(mode & 0x08)
                height_scale = 2 if (mode & 0x10) else 1
                width_scale = 2 if (mode & 0x20) else 1
                underline = 1 if (mode & 0x80) else 0
                i += 3
            elif cmd == ord("$") and i + 3 < n:  # ESC $ nL nH — Set absolute print position
                abs_pos_dots = raw_bytes[i + 2] + (raw_bytes[i + 3] << 8)
                i += 4
            elif cmd == 0x2A:  # ESC * — Select Bit-Image Mode (Epson)
                # Five-byte header: ESC * <m> <nL> <nH>, then column data.
                # m=0:  8-dot single-density (1 byte/column, 8 dots tall)
                # m=1:  8-dot double-density (1 byte/column, 8 dots tall, native pitch)
                # m=32: 24-dot single-density (3 bytes/column, 24 dots tall)
                # m=33: 24-dot double-density (3 bytes/column, 24 dots tall, native pitch)
                _flush_line(emit_blank=False)
                if i + 4 >= n:
                    result.diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="MALFORMED_RASTER_IMAGE",
                            command="ESC *",
                            offset=i,
                            message=(
                                "Truncated ESC * header: expected 5-byte header "
                                "(ESC * m nL nH) before bitmap data."
                            ),
                        )
                    )
                    i = n
                    continue
                mode = raw_bytes[i + 2]
                ncols = raw_bytes[i + 3] + (raw_bytes[i + 4] << 8)
                data_start = i + 5
                if mode in (0, 1, 32, 33):
                    bytes_per_column = 1 if mode in (0, 1) else 3
                    height_dots = 8 if mode in (0, 1) else 24
                    data_len = ncols * bytes_per_column
                    if ncols <= 0:
                        result.diagnostics.append(
                            RenderDiagnostic(
                                severity=DiagnosticSeverity.WARNING,
                                code="MALFORMED_RASTER_IMAGE",
                                command="ESC *",
                                offset=i,
                                message=(
                                    f"Invalid ESC * bitmap width {ncols} columns (mode {mode})."
                                ),
                            )
                        )
                        i = data_start
                    elif data_start + data_len > n:
                        result.diagnostics.append(
                            RenderDiagnostic(
                                severity=DiagnosticSeverity.WARNING,
                                code="MALFORMED_RASTER_IMAGE",
                                command="ESC *",
                                offset=i,
                                message=(
                                    f"Truncated ESC * bitmap data for mode {mode}: "
                                    f"expected {data_len} bytes for {ncols} columns, "
                                    f"got {n - data_start}."
                                ),
                            )
                        )
                        i = n
                    else:
                        bmp = raw_bytes[data_start : data_start + data_len]
                        _add_item(
                            EscPosBitmapItem(
                                width_bytes=(ncols + 7) // 8,
                                height_dots=height_dots,
                                bitmap_bytes=bmp,
                                align=align,
                                mode=mode,
                                width_dots=ncols,
                                bytes_per_column=bytes_per_column,
                                column_major=True,
                                x_offset_dots=_effective_x_offset(),
                                line_spacing_dots=line_spacing_dots,
                            )
                        )
                        abs_pos_dots = None
                        i = data_start + data_len
                else:
                    result.diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="UNSUPPORTED_COMMAND",
                            command="ESC *",
                            offset=i,
                            message=(
                                f"Unsupported ESC * bit-image mode {mode}; "
                                "supported modes are 0, 1, 32, and 33 "
                                "(following bytes treated as normal data)."
                            ),
                        )
                    )
                    i = data_start
                continue

            elif cmd == ord("d") and i + 2 < n:  # ESC d n — Feed n lines
                _flush_line(emit_blank=False)
                lines = min(20, raw_bytes[i + 2])
                if lines > 0:
                    _add_item(EscPosFeedItem(lines=lines))
                i += 3
            elif cmd == ord("J") and i + 2 < n:  # ESC J n — Feed n dots
                _flush_line(emit_blank=False)
                _add_item(EscPosFeedItem(dots=raw_bytes[i + 2]))
                i += 3
            elif cmd == ord("t") and i + 2 < n:  # ESC t n — Codepage
                cp_id = raw_bytes[i + 2]
                mapped = _CODEPAGE_MAP.get(cp_id)
                if mapped is not None:
                    encoding = mapped
                else:
                    result.diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="UNSUPPORTED_COMMAND",
                            command=f"ESC t {cp_id}",
                            offset=i,
                            message=(
                                f"Unsupported ESC/POS codepage id {cp_id}; "
                                f"supported ids are {sorted(_CODEPAGE_MAP)} "
                                f"(retaining {encoding!r})."
                            ),
                        )
                    )
                i += 3
            elif cmd == ord("p") and i + 4 < n:  # ESC p m t1 t2 — Cash drawer pulse
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.INFO,
                        code="CASH_DRAWER_PULSE",
                        command="ESC p",
                        offset=i,
                        message="Simulated cash drawer kick pulse received.",
                    )
                )
                i += 5
            elif cmd == ord("2"):  # ESC 2 — Reset default line spacing
                line_spacing_dots = None
                i += 2
            elif cmd == ord("3") and i + 2 < n:  # ESC 3 n — Set line spacing in dots
                line_spacing_dots = raw_bytes[i + 2]
                i += 3
            elif cmd == ord("G") and i + 2 < n:  # ESC G n — Double-strike emphasis
                double_strike = bool(raw_bytes[i + 2] & 1)
                i += 3
            elif cmd in (ord("S"), ord("R")):  # Standard mode / International charset
                i += 2 if cmd == ord("S") else min(3, n - i)
            else:
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="UNSUPPORTED_COMMAND",
                        command=f"ESC 0x{cmd:02X}",
                        offset=i,
                        message=f"Unsupported ESC sequence 0x1B 0x{cmd:02X} skipped.",
                    )
                )
                i += 2
            continue

        if b == GS and i + 1 < n:
            _flush_span()
            cmd = raw_bytes[i + 1]
            if cmd == ord("!") and i + 2 < n:  # GS ! n — Character size
                size_byte = raw_bytes[i + 2]
                width_scale = min(4, ((size_byte >> 4) & 0x07) + 1)
                height_scale = min(4, (size_byte & 0x07) + 1)
                i += 3
            elif cmd == ord("B") and i + 2 < n:  # GS B n — Invert/reverse
                invert = bool(raw_bytes[i + 2] & 1)
                i += 3
            elif cmd == ord("h") and i + 2 < n:  # GS h n — Barcode height
                bc_height = max(16, min(255, raw_bytes[i + 2]))
                i += 3
            elif cmd == ord("w") and i + 2 < n:  # GS w n — Barcode width
                bc_width = max(1, min(6, raw_bytes[i + 2]))
                i += 3
            elif cmd == ord("H") and i + 2 < n:  # GS H n — HRI position
                bc_hri = raw_bytes[i + 2] & 0x03
                i += 3
            elif cmd == ord("f") and i + 2 < n:  # GS f n — HRI font
                i += 3
            elif cmd == ord("V") and i + 2 < n:  # GS V m [n] — Paper cut
                _flush_line(emit_blank=False)
                mode = raw_bytes[i + 2]
                if mode in (65, 66) and i + 3 < n:
                    feed_dots = raw_bytes[i + 3]
                    if feed_dots > 0:
                        _add_item(EscPosFeedItem(dots=min(120, feed_dots)))
                    i += 4
                else:
                    i += 3
                current.cut_performed = True
                receipts.append(current)
                elements = 0
                current = EscPosReceipt(receipt_index=len(receipts))
                if len(receipts) >= sec.max_pages_per_job:
                    if i < n:
                        result.diagnostics.append(
                            RenderDiagnostic(
                                severity=DiagnosticSeverity.ERROR,
                                code="PAGE_LIMIT_EXCEEDED",
                                message=f"Exceeded max_pages_per_job ({sec.max_pages_per_job}).",
                            )
                        )
                    break
            elif cmd == ord("k") and i + 2 < n:  # GS k — 1D barcode
                _flush_line(emit_blank=False)
                m = raw_bytes[i + 2]
                sym_map_1 = {0: "upca", 2: "ean13", 4: "code39"}
                sym_map_2 = {65: "upca", 67: "ean13", 69: "code39", 73: "code128"}
                if m in sym_map_1:
                    end = raw_bytes.find(b"\x00", i + 3)
                    if end == -1:
                        end = n
                    bc_text = raw_bytes[i + 3 : end].decode("ascii", errors="replace")
                    _add_item(
                        EscPosBarcodeItem(
                            symbology=sym_map_1[m],
                            data=bc_text,
                            align=align,
                            height_dots=bc_height,
                            module_width=bc_width,
                            hri_position=bc_hri,
                        )
                    )
                    i = end + 1
                elif m in sym_map_2 and i + 3 < n:
                    length = raw_bytes[i + 3]
                    bc_raw = raw_bytes[i + 4 : i + 4 + length].decode("ascii", errors="replace")
                    sym = sym_map_2[m]
                    if sym == "code128":
                        bc_raw = _strip_code128_prefix(bc_raw)
                    _add_item(
                        EscPosBarcodeItem(
                            symbology=sym,
                            data=bc_raw,
                            align=align,
                            height_dots=bc_height,
                            module_width=bc_width,
                            hri_position=bc_hri,
                        )
                    )
                    i = i + 4 + length
                else:
                    result.diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="UNSUPPORTED_COMMAND",
                            command=f"GS k {m}",
                            offset=i,
                            message=f"Unsupported ESC/POS barcode symbology GS k m={m}.",
                        )
                    )
                    i += 3
            elif cmd == ord("(") and i + 5 < n and raw_bytes[i + 2] == ord("k"):
                # GS ( k pL pH cn fn [params...] — 2D QR Code
                p_l = raw_bytes[i + 3]
                p_h = raw_bytes[i + 4]
                plen = p_l + (p_h << 8)
                body_start = i + 5
                body_end = min(n, body_start + plen)
                body = raw_bytes[body_start:body_end]
                if len(body) >= 2 and body[0] == 49:  # cn == 49 (QR Code)
                    fn = body[1]
                    if fn == 67 and len(body) >= 3:  # Module size
                        qr_size = max(2, min(12, body[2]))
                    elif fn == 69 and len(body) >= 3:  # Error correction
                        qr_ecc = {48: "L", 49: "M", 50: "Q", 51: "H"}.get(body[2], "M")
                    elif fn == 80 and len(body) >= 3:  # Store symbol data
                        qr_buffer = body[3:].decode("utf-8", errors="replace")
                    elif fn == 81:  # Print stored QR code
                        _flush_line(emit_blank=False)
                        if qr_buffer:
                            _add_item(
                                EscPosQrItem(
                                    data=qr_buffer,
                                    align=align,
                                    module_size=qr_size,
                                    error_correction=qr_ecc,
                                )
                            )
                else:
                    result.diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="UNSUPPORTED_COMMAND",
                            command="GS ( k",
                            offset=i,
                            message="Unsupported GS ( k 2D function (only cn=49 QR supported).",
                        )
                    )
                i = body_end
            elif cmd == ord("L") and i + 3 < n:  # GS L nL nH — Set left margin
                left_margin_dots = raw_bytes[i + 2] + (raw_bytes[i + 3] << 8)
                i += 4
            elif cmd == ord("v") and i + 7 < n and raw_bytes[i + 2] == ord("0"):
                # GS v 0 m xL xH yL yH d1..dk — Raster bit image
                _flush_line(emit_blank=False)
                mode = raw_bytes[i + 3]
                x_bytes = raw_bytes[i + 4] + (raw_bytes[i + 5] << 8)
                y_dots = raw_bytes[i + 6] + (raw_bytes[i + 7] << 8)
                data_len = x_bytes * y_dots
                if data_len <= 0 or data_len > sec.max_job_bytes or (i + 8 + data_len) > n:
                    result.diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="MALFORMED_RASTER_IMAGE",
                            command="GS v 0",
                            offset=i,
                            message=f"Invalid GS v 0 bitmap dimensions {x_bytes}B x {y_dots}px.",
                        )
                    )
                    # A truncated body is still binary, even if it contains a cut.
                    i = n if data_len else i + 8
                else:
                    bmp = raw_bytes[i + 8 : i + 8 + data_len]
                    _add_item(
                        EscPosBitmapItem(
                            width_bytes=x_bytes,
                            height_dots=y_dots,
                            bitmap_bytes=bmp,
                            align=align,
                            mode=mode,
                            x_offset_dots=_effective_x_offset(),
                            line_spacing_dots=line_spacing_dots,
                        )
                    )
                    abs_pos_dots = None
                    i += 8 + data_len
            else:
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="UNSUPPORTED_COMMAND",
                        command=f"GS 0x{cmd:02X}",
                        offset=i,
                        message=f"Unsupported GS sequence 0x1D 0x{cmd:02X} skipped.",
                    )
                )
                i += 2
            continue

        if b == FS and i + 1 < n:
            _flush_span()
            cmd = raw_bytes[i + 1]
            # FS . (cancel Chinese mode) is commonly sent by python-escpos; accept cleanly
            if cmd in (ord("."), ord("&")):
                i += 2
            else:
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="UNSUPPORTED_COMMAND",
                        command=f"FS 0x{cmd:02X}",
                        offset=i,
                        message=f"Unsupported FS sequence 0x1C 0x{cmd:02X} skipped.",
                    )
                )
                i += 2
            continue

        if b == DLE and i + 2 < n and raw_bytes[i + 1] in (0x04, 0x05):
            # Real-time DLE EOT n status query / DLE ENQ n recovery handled at adapter layer
            i += 3
            continue

        if b >= 0x20 or b == 0x09:  # Printable byte / UTF-8 continuation / tab
            text_buf.append(b)
            i += 1
            continue

        # Ignore harmless NUL / non-printable control bytes
        i += 1

    _flush_line(emit_blank=False)
    if current.items or not receipts:
        receipts.append(current)
    result.receipts = receipts
    return result
