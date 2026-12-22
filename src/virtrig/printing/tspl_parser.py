"""Pure-Python TSPL / TSPL2 verified-subset parser with explicit diagnostics."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from virtrig.printing.models import DiagnosticSeverity, RenderDiagnostic, SecurityLimits

_SUPPORTED_COMMANDS: frozenset[str] = frozenset(
    {
        "SIZE",
        "GAP",
        "BLINE",
        "DIRECTION",
        "REFERENCE",
        "CLS",
        "TEXT",
        "BARCODE",
        "QRCODE",
        "DMATRIX",
        "BOX",
        "BAR",
        "CIRCLE",
        "ELLIPSE",
        "DIAGONAL",
        "BITMAP",
        "PRINT",
        "END",
    }
)

_SECURITY_BLOCKED_COMMANDS: frozenset[str] = frozenset({"DOWNLOAD", "RUN", "KILL", "EOP"})

_BARCODE_SYMOLOGIES: dict[str, str] = {
    "128": "code128",
    "CODE128": "code128",
    "39": "code39",
    "CODE39": "code39",
    "EAN13": "ean13",
    "EAN-13": "ean13",
    "UPC": "upca",
    "UPC-A": "upca",
    "UPCA": "upca",
}

_TSPL_DEG_TO_QUARTERS: dict[int, int] = {0: 0, 90: 1, 180: 2, 270: 3}
_QR_ALNUM_CHARS: frozenset[str] = frozenset("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:")

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")
_STRICT_INT_RE = re.compile(r"^[+-]?\d+$")
_QUOTED_RE = re.compile(r'"([^"]*)"')
_DIM_TOKEN_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*([A-Za-z]*)\s*$")
_CMD_TOKEN_RE = re.compile(r"^\s*([A-Za-z]+)(?:$|[\s,])")
_BITMAP_PREFIX_RE = re.compile(rb"^[ \t]*BITMAP(?=[ \t])", re.IGNORECASE)
_TERMINATOR_RE = re.compile(rb"^[ \t]*(PRINT|END)(?:$|[ \t\r\n,])", re.IGNORECASE)


def _parse_strict_int(value: str) -> int | None:
    s = value.strip()
    if not _STRICT_INT_RE.match(s):
        return None
    return int(s)


def _parse_tspl_rotation(value: str) -> int | None:
    deg = _parse_strict_int(value)
    if deg is None:
        return None
    return _TSPL_DEG_TO_QUARTERS.get(deg)


def _decode_tspl_qr_manual_data(data: str) -> tuple[str, bool]:
    """Decode single-segment TSPL2 QRCODE manual-mode (``M``) data prefixes.

    Returns ``(payload, recognized)``. When ``recognized`` is ``False``, the raw
    string is returned unchanged so callers can emit a literal-encoding warning.
    """
    if not data:
        return data, False
    prefix = data[0]
    rest = data[1:]
    if prefix == "N" and rest and rest.isascii() and rest.isdigit():
        return rest, True
    if prefix == "A" and rest and all(ch in _QR_ALNUM_CHARS for ch in rest):
        return rest, True
    if prefix == "B" and len(rest) >= 4 and rest[:4].isascii() and rest[:4].isdigit():
        declared = int(rest[:4])
        payload = rest[4:]
        if len(payload.encode("utf-8")) == declared:
            return payload, True
        return data, False
    if prefix == "K" and rest and "," not in rest:
        return rest, True
    return data, False


def _extract_quoted(args: str) -> tuple[str, str]:
    parts = _QUOTED_RE.findall(args)
    data = parts[-1] if parts else ""
    if parts:
        last = parts[-1]
        idx = args.rfind(f'"{last}"')
        cleaned = args[:idx] + args[idx + len(last) + 2 :]
    else:
        cleaned = args
    return cleaned, data


def is_tspl_terminator(cmd_bytes: bytes) -> bool:
    """Return True only for exact ``PRINT`` or ``END`` command tokens."""
    return _TERMINATOR_RE.match(cmd_bytes) is not None


def _parse_bitmap_header(header_bytes: bytes) -> tuple[int, int, int, int, int] | str:
    try:
        header_text = header_bytes.decode("ascii")
    except UnicodeDecodeError:
        return "non-ASCII BITMAP header"
    m = re.match(r"^\s*BITMAP\s+(.*)$", header_text, re.IGNORECASE)
    if not m:
        return "malformed BITMAP header"
    parts = [p.strip() for p in m.group(1).split(",")]
    if len(parts) != 5:
        return "expected x,y,width_bytes,height_dots,mode before bitmap data"
    vals: list[int] = []
    for p in parts:
        v = _parse_strict_int(p)
        if v is None:
            return f"invalid integer BITMAP parameter {p!r}"
        vals.append(v)
    x, y, width_bytes, height_dots, mode = vals
    if width_bytes <= 0 or height_dots <= 0:
        return "BITMAP width_bytes and height_dots must be positive"
    if mode not in (0, 1, 2):
        return f"unsupported BITMAP mode {mode} (expected 0, 1, or 2)"
    return (x, y, width_bytes, height_dots, mode)


def extract_next_tspl_command(
    buf: bytes | bytearray,
    offset: int = 0,
    *,
    eof: bool = False,
    max_bitmap_bytes: int = 2 * 1024 * 1024,
) -> tuple[int, bytes | None, bool]:
    """Scan the next complete TSPL command starting at ``offset``."""
    n = len(buf)
    while offset < n and buf[offset] in (0x0A, 0x0D):
        offset += 1
    if offset >= n:
        return offset, None, True

    p = offset
    while p < n and buf[p] in (0x20, 0x09):
        p += 1
    rem = bytes(buf[p : min(n, p + 7)])
    rem_upper = rem.upper()
    if (
        not eof
        and len(rem_upper) < 7
        and (b"BITMAP ".startswith(rem_upper) or b"BITMAP\t".startswith(rem_upper))
        and b"\n" not in rem_upper
        and b"\r" not in rem_upper
    ):
        return offset, None, False

    if _BITMAP_PREFIX_RE.match(bytes(buf[offset : min(n, p + 8)])):
        commas = 0
        pos = p + 6
        fifth_comma = -1
        hit_nl = -1
        while pos < n:
            b = buf[pos]
            if b == 0x2C:
                commas += 1
                if commas == 5:
                    fifth_comma = pos
                    break
            elif b == 0x0A:
                hit_nl = pos
                break
            pos += 1

        if fifth_comma == -1:
            if hit_nl != -1:
                cmd_bytes = bytes(buf[offset:hit_nl]).rstrip(b"\r")
                return hit_nl + 1, cmd_bytes, True
            if eof:
                cmd_bytes = bytes(buf[offset:n]).rstrip(b"\r")
                return n, cmd_bytes, True
            return offset, None, False

        header_parsed = _parse_bitmap_header(bytes(buf[offset:fifth_comma]))
        if isinstance(header_parsed, str):
            nl = buf.find(b"\n", fifth_comma + 1)
            if nl == -1:
                if eof:
                    return n, bytes(buf[offset:n]).rstrip(b"\r"), True
                return offset, None, False
            return nl + 1, bytes(buf[offset:nl]).rstrip(b"\r"), True

        _, _, width_bytes, height_dots, _ = header_parsed
        expected_len = width_bytes * height_dots
        if expected_len > max_bitmap_bytes:
            nl = buf.find(b"\n", fifth_comma + 1)
            end_pos = (nl + 1) if nl != -1 else n
            return end_pos, bytes(buf[offset:end_pos]), True

        data_start = fifth_comma + 1
        data_end = data_start + expected_len
        if n < data_end:
            if eof:
                return n, bytes(buf[offset:n]), True
            return offset, None, False

        cmd_bytes = bytes(buf[offset:data_end])
        next_off = data_end
        if next_off < n and buf[next_off] == 0x0D:
            next_off += 1
        if next_off < n and buf[next_off] == 0x0A:
            next_off += 1
        return next_off, cmd_bytes, True

    nl = buf.find(b"\n", offset)
    if nl == -1:
        if eof:
            cmd_bytes = bytes(buf[offset:n]).rstrip(b"\r")
            return n, cmd_bytes, True
        return offset, None, False
    cmd_bytes = bytes(buf[offset:nl]).rstrip(b"\r")
    return nl + 1, cmd_bytes, True


@dataclass(frozen=True)
class TsplTextElement:
    x: int
    y: int
    font: str = "3"
    rotation: int = 0
    x_multiplier: int = 1
    y_multiplier: int = 1
    text: str = ""


@dataclass(frozen=True)
class TsplBoxElement:
    x1: int
    y1: int
    x2: int
    y2: int
    thickness: int = 1


@dataclass(frozen=True)
class TsplBarElement:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class TsplBarcodeElement:
    x: int
    y: int
    symbology: str
    height: int
    human_readable: bool = True
    rotation: int = 0
    narrow: int = 2
    wide: int = 2
    data: str = ""


@dataclass(frozen=True)
class TsplQrElement:
    x: int
    y: int
    error_correction: str = "M"
    scale: int = 4
    mask: str = "A"
    rotation: int = 0
    data: str = ""


@dataclass(frozen=True)
class TsplBitmapElement:
    x: int
    y: int
    bytes_per_row: int
    total_rows: int
    bitmap_bytes: bytes
    mode: int = 0


@dataclass(frozen=True)
class TsplCircleElement:
    x: int
    y: int
    diameter: int
    thickness: int = 1


@dataclass(frozen=True)
class TsplEllipseElement:
    x: int
    y: int
    width: int
    height: int
    thickness: int = 1


@dataclass(frozen=True)
class TsplDiagonalElement:
    x1: int
    y1: int
    x2: int
    y2: int
    thickness: int = 1


@dataclass(frozen=True)
class TsplDataMatrixElement:
    x: int
    y: int
    width: int
    height: int
    module_size: int = 4
    rotation: int = 0
    rectangular: bool = False
    data: str = ""


TsplElement = (
    TsplTextElement
    | TsplBoxElement
    | TsplBarElement
    | TsplCircleElement
    | TsplEllipseElement
    | TsplDiagonalElement
    | TsplBarcodeElement
    | TsplQrElement
    | TsplDataMatrixElement
    | TsplBitmapElement
)


@dataclass
class TsplParserState:
    """Persistent TSPL media/orientation state carried across jobs on a printer."""

    width_mm: float | None = None
    height_mm: float | None = None
    width_dots: int | None = None
    height_dots: int | None = None
    gap_mm: float | None = None
    gap_offset_mm: float | None = None
    gap_dots: int | None = None
    gap_offset_dots: int | None = None
    bline_mm: float | None = None
    bline_offset_mm: float | None = None
    bline_dots: int | None = None
    bline_offset_dots: int | None = None
    direction: int = 1
    mirror: bool = False
    reference_x: int = 0
    reference_y: int = 0

    def clone(self) -> TsplParserState:
        return TsplParserState(
            width_mm=self.width_mm,
            height_mm=self.height_mm,
            width_dots=self.width_dots,
            height_dots=self.height_dots,
            gap_mm=self.gap_mm,
            gap_offset_mm=self.gap_offset_mm,
            gap_dots=self.gap_dots,
            gap_offset_dots=self.gap_offset_dots,
            bline_mm=self.bline_mm,
            bline_offset_mm=self.bline_offset_mm,
            bline_dots=self.bline_dots,
            bline_offset_dots=self.bline_offset_dots,
            direction=self.direction,
            mirror=self.mirror,
            reference_x=self.reference_x,
            reference_y=self.reference_y,
        )


@dataclass
class TsplLabel:
    label_index: int
    width_mm: float | None = None
    height_mm: float | None = None
    width_dots: int | None = None
    height_dots: int | None = None
    gap_mm: float | None = None
    gap_offset_mm: float | None = 0.0
    gap_dots: int | None = None
    gap_offset_dots: int | None = None
    bline_mm: float | None = None
    bline_offset_mm: float | None = None
    bline_dots: int | None = None
    bline_offset_dots: int | None = None
    direction: int = 1
    mirror: bool = False
    reference_x: int = 0
    reference_y: int = 0
    copies: int = 1
    elements: list[TsplElement] = field(default_factory=list)

    def resolved_gap_mm(self, dpmm: float) -> tuple[float, float] | None:
        if self.gap_dots is not None and self.gap_offset_dots is not None:
            return (round(self.gap_dots / dpmm, 4), round(self.gap_offset_dots / dpmm, 4))
        if self.gap_mm is not None:
            return (self.gap_mm, self.gap_offset_mm if self.gap_offset_mm is not None else 0.0)
        return None

    def resolved_bline_mm(self, dpmm: float) -> tuple[float, float] | None:
        if self.bline_dots is not None and self.bline_offset_dots is not None:
            return (round(self.bline_dots / dpmm, 4), round(self.bline_offset_dots / dpmm, 4))
        if self.bline_mm is not None:
            return (
                self.bline_mm,
                self.bline_offset_mm if self.bline_offset_mm is not None else 0.0,
            )
        return None


@dataclass
class TsplParsedJob:
    labels: list[TsplLabel] = field(default_factory=list)
    diagnostics: list[RenderDiagnostic] = field(default_factory=list)
    final_state: TsplParserState = field(default_factory=TsplParserState)


def _unsupported(offset: int, cmd: str, message: str) -> RenderDiagnostic:
    return RenderDiagnostic(
        severity=DiagnosticSeverity.WARNING,
        code="UNSUPPORTED_COMMAND",
        command=cmd,
        offset=offset,
        message=message,
    )


def _parse_dimension_pair(args: str, *, allow_zero: bool) -> tuple[str, float, float] | str:
    parts = [p.strip() for p in args.split(",")]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return "expected two comma-separated dimension operands"

    parsed_vals: list[tuple[float, str]] = []
    for raw in parts:
        m = _DIM_TOKEN_RE.match(raw)
        if not m:
            return f"invalid dimension operand {raw!r}"
        val = float(m.group(1))
        unit = m.group(2).lower()
        if unit not in ("", "mm", "dot", "dots", "in", "inch", "inches"):
            return f"unsupported dimension unit {m.group(2)!r}"
        if allow_zero:
            if val < 0:
                return f"negative dimension {val} is not allowed"
        else:
            if val <= 0:
                return f"non-positive dimension {val} is not allowed"
        norm_unit = "dot" if unit in ("dot", "dots") else ("mm" if unit == "mm" else "inch")
        parsed_vals.append((val, norm_unit))

    (v1, u1), (v2, u2) = parsed_vals
    if u1 != u2:
        return f"mixed dimension units ({u1} vs {u2}) are not supported"
    if u1 == "dot":
        return ("dot", v1, v2)
    if u1 == "mm":
        return ("mm", round(v1, 4), round(v2, 4))
    return ("mm", round(v1 * 25.4, 4), round(v2 * 25.4, 4))


def _security_blocked(offset: int, cmd: str) -> RenderDiagnostic:
    return RenderDiagnostic(
        severity=DiagnosticSeverity.WARNING,
        code="SECURITY_BLOCKED_COMMAND",
        command=cmd,
        offset=offset,
        message=f"Rejected filesystem/storage TSPL command {cmd} for isolation.",
    )


def _command_of(line: str) -> tuple[str, str]:
    m = _CMD_TOKEN_RE.match(line)
    if not m:
        return "", line
    return m.group(1).upper(), line[m.end(1) :].strip()


def _parse_print_copies(args: str) -> int | str:
    s = args.strip()
    if not s:
        return 1
    parts = [p.strip() for p in s.split(",")]
    if len(parts) > 2:
        return "expected PRINT m[,n]"
    m_val = _parse_strict_int(parts[0])
    if m_val is None or m_val <= 0:
        return f"PRINT set count must be a positive integer, got {parts[0]!r}"
    if len(parts) == 2:
        n_val = _parse_strict_int(parts[1])
        if n_val is None or n_val <= 0:
            return f"PRINT copy count must be a positive integer, got {parts[1]!r}"
    else:
        n_val = 1
    return m_val * n_val


def parse_tspl(
    raw_bytes: bytes,
    *,
    limits: SecurityLimits | None = None,
    initial_state: TsplParserState | None = None,
) -> TsplParsedJob:
    """Parse a raw TSPL/TSPL2 byte stream into labels and explicit diagnostics."""
    sec = limits or SecurityLimits()
    pstate = initial_state.clone() if initial_state is not None else TsplParserState()
    result = TsplParsedJob(final_state=pstate)

    if len(raw_bytes) > sec.max_job_bytes:
        result.diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.ERROR,
                code="JOB_TOO_LARGE",
                message=(
                    f"TSPL job size {len(raw_bytes)} bytes exceeds limit "
                    f"({sec.max_job_bytes} bytes)."
                ),
            )
        )
        return result

    current_label: TsplLabel | None = None
    label_idx = 0
    elements_overflow_reported = False
    pages_overflow_reported = False

    def _new_label() -> TsplLabel:
        nonlocal label_idx, elements_overflow_reported
        lbl = TsplLabel(
            label_index=label_idx,
            width_mm=pstate.width_mm,
            height_mm=pstate.height_mm,
            width_dots=pstate.width_dots,
            height_dots=pstate.height_dots,
            gap_mm=pstate.gap_mm,
            gap_offset_mm=pstate.gap_offset_mm if pstate.gap_offset_mm is not None else 0.0,
            gap_dots=pstate.gap_dots,
            gap_offset_dots=pstate.gap_offset_dots,
            bline_mm=pstate.bline_mm,
            bline_offset_mm=pstate.bline_offset_mm,
            bline_dots=pstate.bline_dots,
            bline_offset_dots=pstate.bline_offset_dots,
            direction=pstate.direction,
            mirror=pstate.mirror,
            reference_x=pstate.reference_x,
            reference_y=pstate.reference_y,
        )
        label_idx += 1
        elements_overflow_reported = False
        return lbl

    def _ensure_label() -> TsplLabel:
        nonlocal current_label
        if current_label is None:
            current_label = _new_label()
        return current_label

    def _add_element(elem: TsplElement, line_no: int, cmd: str) -> None:
        nonlocal elements_overflow_reported
        lbl = _ensure_label()
        if len(lbl.elements) >= sec.max_elements_per_page:
            if not elements_overflow_reported:
                elements_overflow_reported = True
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="MAX_ELEMENTS_EXCEEDED",
                        command=cmd,
                        offset=line_no,
                        message=(
                            f"TSPL label exceeded max_elements_per_page "
                            f"({sec.max_elements_per_page})."
                        ),
                    )
                )
            return
        lbl.elements.append(elem)

    def _finalize(copies: int, line_no: int) -> None:
        nonlocal current_label, pages_overflow_reported
        if current_label is None:
            return
        has_size_mm = current_label.width_mm is not None and current_label.height_mm is not None
        has_size_dots = (
            current_label.width_dots is not None and current_label.height_dots is not None
        )
        if not has_size_mm and not has_size_dots and not current_label.elements:
            current_label = None
            return
        if len(result.labels) >= sec.max_pages_per_job:
            if not pages_overflow_reported:
                pages_overflow_reported = True
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="MAX_PAGES_EXCEEDED",
                        command="PRINT",
                        offset=line_no,
                        message=(f"TSPL job exceeded max_pages_per_job ({sec.max_pages_per_job})."),
                    )
                )
            current_label = None
            return
        if copies > sec.max_copies_per_job:
            result.diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="COPIES_CLAMPED",
                    command="PRINT",
                    offset=line_no,
                    message=(
                        f"Requested PRINT copies {copies} clamped to security limit "
                        f"({sec.max_copies_per_job})."
                    ),
                )
            )
            copies = sec.max_copies_per_job
        current_label.copies = copies
        result.labels.append(current_label)
        current_label = None

    offset = 0
    cmd_no = 0
    while offset < len(raw_bytes):
        next_offset, cmd_bytes, _ = extract_next_tspl_command(
            raw_bytes,
            offset,
            eof=True,
            max_bitmap_bytes=sec.max_job_bytes,
        )
        offset = next_offset
        if cmd_bytes is None:
            break
        if not cmd_bytes.strip():
            continue
        cmd_no += 1

        if _BITMAP_PREFIX_RE.match(cmd_bytes):
            commas = 0
            fifth_comma = -1
            for idx, b in enumerate(cmd_bytes):
                if b == 0x2C:
                    commas += 1
                    if commas == 5:
                        fifth_comma = idx
                        break
            if fifth_comma == -1:
                result.diagnostics.append(
                    _unsupported(
                        cmd_no,
                        "BITMAP",
                        "Malformed BITMAP header (expected x,y,width_bytes,height_dots,mode,data).",
                    )
                )
                continue
            parsed_hdr = _parse_bitmap_header(cmd_bytes[:fifth_comma])
            if isinstance(parsed_hdr, str):
                result.diagnostics.append(
                    _unsupported(cmd_no, "BITMAP", f"Malformed BITMAP: {parsed_hdr}.")
                )
                continue
            bx, by, bytes_per_row, total_rows, mode = parsed_hdr
            expected_len = bytes_per_row * total_rows
            payload = cmd_bytes[fifth_comma + 1 :]
            if len(payload) < expected_len:
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="MALFORMED_BITMAP",
                        command="BITMAP",
                        offset=cmd_no,
                        message=(
                            f"Short BITMAP data: expected {expected_len} bytes "
                            f"({bytes_per_row}x{total_rows}), got {len(payload)} bytes."
                        ),
                    )
                )
                continue
            bitmap_bytes = payload[:expected_len]
            _add_element(
                TsplBitmapElement(bx, by, bytes_per_row, total_rows, bitmap_bytes, mode=mode),
                cmd_no,
                "BITMAP",
            )
            continue

        try:
            line = cmd_bytes.decode("utf-8").strip()
        except UnicodeDecodeError:
            line = cmd_bytes.decode("latin-1").strip()
        if not line:
            continue

        cmd, args = _command_of(line)
        if not cmd:
            result.diagnostics.append(
                _unsupported(cmd_no, "", "Empty or unrecognisable TSPL line.")
            )
            continue

        if cmd in _SECURITY_BLOCKED_COMMANDS:
            result.diagnostics.append(_security_blocked(cmd_no, cmd))
            continue

        if cmd not in _SUPPORTED_COMMANDS:
            result.diagnostics.append(
                _unsupported(cmd_no, cmd, f"Unsupported TSPL command {cmd!r} (explicitly skipped).")
            )
            continue

        if cmd == "SIZE":
            parsed_dim = _parse_dimension_pair(args, allow_zero=False)
            if isinstance(parsed_dim, str):
                result.diagnostics.append(
                    _unsupported(cmd_no, "SIZE", f"Unsupported or malformed SIZE: {parsed_dim}.")
                )
            else:
                unit_kind, width, height = parsed_dim
                label = _ensure_label()
                if unit_kind == "dot":
                    pstate.width_dots = round(width)
                    pstate.height_dots = round(height)
                    pstate.width_mm = None
                    pstate.height_mm = None
                    label.width_dots = pstate.width_dots
                    label.height_dots = pstate.height_dots
                    label.width_mm = None
                    label.height_mm = None
                else:
                    pstate.width_mm = width
                    pstate.height_mm = height
                    pstate.width_dots = None
                    pstate.height_dots = None
                    label.width_mm = width
                    label.height_mm = height
                    label.width_dots = None
                    label.height_dots = None
            continue

        if cmd == "GAP":
            parsed_dim = _parse_dimension_pair(args, allow_zero=True)
            if isinstance(parsed_dim, str):
                result.diagnostics.append(
                    _unsupported(cmd_no, "GAP", f"Unsupported or malformed GAP: {parsed_dim}.")
                )
            else:
                unit_kind, gap_dist, gap_off = parsed_dim
                label = _ensure_label()
                if unit_kind == "dot":
                    pstate.gap_dots = round(gap_dist)
                    pstate.gap_offset_dots = round(gap_off)
                    pstate.gap_mm = None
                    pstate.gap_offset_mm = None
                    label.gap_dots = pstate.gap_dots
                    label.gap_offset_dots = pstate.gap_offset_dots
                    label.gap_mm = None
                    label.gap_offset_mm = None
                else:
                    pstate.gap_mm = gap_dist
                    pstate.gap_offset_mm = gap_off
                    pstate.gap_dots = None
                    pstate.gap_offset_dots = None
                    label.gap_mm = gap_dist
                    label.gap_offset_mm = gap_off
                    label.gap_dots = None
                    label.gap_offset_dots = None
            continue

        if cmd == "BLINE":
            parsed_dim = _parse_dimension_pair(args, allow_zero=True)
            if isinstance(parsed_dim, str):
                result.diagnostics.append(
                    _unsupported(cmd_no, "BLINE", f"Unsupported or malformed BLINE: {parsed_dim}.")
                )
            else:
                unit_kind, mark_height, extra_feed = parsed_dim
                label = _ensure_label()
                if unit_kind == "dot":
                    pstate.bline_dots = round(mark_height)
                    pstate.bline_offset_dots = round(extra_feed)
                    pstate.bline_mm = None
                    pstate.bline_offset_mm = None
                    label.bline_dots = pstate.bline_dots
                    label.bline_offset_dots = pstate.bline_offset_dots
                    label.bline_mm = None
                    label.bline_offset_mm = None
                else:
                    pstate.bline_mm = mark_height
                    pstate.bline_offset_mm = extra_feed
                    pstate.bline_dots = None
                    pstate.bline_offset_dots = None
                    label.bline_mm = mark_height
                    label.bline_offset_mm = extra_feed
                    label.bline_dots = None
                    label.bline_offset_dots = None
            continue

        if cmd == "DIRECTION":
            dir_parts = [p.strip() for p in args.split(",")] if args.strip() else []
            if not dir_parts or len(dir_parts) > 2:
                result.diagnostics.append(
                    _unsupported(
                        cmd_no,
                        "DIRECTION",
                        f"Malformed DIRECTION {args!r} (expected n[,m] with n,m in {{0, 1}}).",
                    )
                )
                continue
            dir_val = _parse_strict_int(dir_parts[0])
            mir_val = _parse_strict_int(dir_parts[1]) if len(dir_parts) == 2 else 0
            if dir_val not in (0, 1) or mir_val not in (0, 1):
                result.diagnostics.append(
                    _unsupported(
                        cmd_no,
                        "DIRECTION",
                        f"Invalid DIRECTION operands {args!r} (only 0 or 1 are valid).",
                    )
                )
                continue
            pstate.direction = dir_val
            pstate.mirror = bool(mir_val)
            label = _ensure_label()
            label.direction = dir_val
            label.mirror = bool(mir_val)
            continue

        if cmd == "REFERENCE":
            ref_parts = [p.strip() for p in args.split(",")] if args.strip() else []
            if len(ref_parts) == 2:
                rx = _parse_strict_int(ref_parts[0])
                ry = _parse_strict_int(ref_parts[1])
                if rx is not None and ry is not None:
                    pstate.reference_x = rx
                    pstate.reference_y = ry
                    label = _ensure_label()
                    label.reference_x = rx
                    label.reference_y = ry
                    continue
            result.diagnostics.append(
                _unsupported(cmd_no, "REFERENCE", "Malformed REFERENCE (expected x,y integers).")
            )
            continue

        if cmd == "CLS":
            label = _ensure_label()
            label.elements.clear()
            elements_overflow_reported = False
            continue

        if cmd == "TEXT":
            cleaned, data = _extract_quoted(args)
            parts = [p.strip() for p in cleaned.split(",")]
            try:
                x = int(parts[0])
                y = int(parts[1])
                font = (parts[2] if len(parts) > 2 else "3").strip().strip('"')
                rot_raw = parts[3] if len(parts) > 3 else "0"
                x_mult = max(1, int(parts[4])) if len(parts) > 4 and parts[4] else 1
                y_mult = max(1, int(parts[5])) if len(parts) > 5 and parts[5] else 1
            except (IndexError, ValueError):
                result.diagnostics.append(
                    _unsupported(cmd_no, "TEXT", "Malformed TEXT parameters.")
                )
                continue
            rot_q = _parse_tspl_rotation(rot_raw)
            if rot_q is None:
                result.diagnostics.append(
                    _unsupported(
                        cmd_no,
                        "TEXT",
                        f"Unsupported TEXT rotation {rot_raw!r} (expected 0, 90, 180, or 270).",
                    )
                )
                continue
            _add_element(TsplTextElement(x, y, font, rot_q, x_mult, y_mult, data), cmd_no, "TEXT")
            continue

        if cmd == "BARCODE":
            cleaned, data = _extract_quoted(args)
            parts = [p.strip() for p in cleaned.split(",")]
            try:
                x = int(parts[0])
                y = int(parts[1])
                sym_raw = (parts[2] if len(parts) > 2 else "").strip().strip('"').upper()
                height = int(parts[3]) if len(parts) > 3 else 60
                hr_raw = parts[4].strip().upper() if len(parts) > 4 else "0"
                rot_raw = parts[5] if len(parts) > 5 else "0"
                narrow = max(1, int(parts[6])) if len(parts) > 6 and parts[6] else 2
                wide = max(1, int(parts[7])) if len(parts) > 7 and parts[7] else 2
            except (IndexError, ValueError):
                result.diagnostics.append(
                    _unsupported(cmd_no, "BARCODE", "Malformed BARCODE parameters.")
                )
                continue
            if hr_raw in ("0", "N", "FALSE"):
                human_readable = False
            elif hr_raw in ("1", "2", "3", "Y", "TRUE"):
                human_readable = True
            else:
                result.diagnostics.append(
                    _unsupported(
                        cmd_no,
                        "BARCODE",
                        f"Unsupported BARCODE human-readable flag {hr_raw!r}.",
                    )
                )
                continue
            rot_q = _parse_tspl_rotation(rot_raw)
            if rot_q is None:
                result.diagnostics.append(
                    _unsupported(
                        cmd_no,
                        "BARCODE",
                        f"Unsupported BARCODE rotation {rot_raw!r} (expected 0, 90, 180, or 270).",
                    )
                )
                continue
            symbology = _BARCODE_SYMOLOGIES.get(sym_raw)
            if symbology is None:
                result.diagnostics.append(
                    _unsupported(cmd_no, "BARCODE", f"Unsupported BARCODE symbology {sym_raw!r}.")
                )
                continue
            _add_element(
                TsplBarcodeElement(
                    x, y, symbology, height, human_readable, rot_q, narrow, wide, data
                ),
                cmd_no,
                "BARCODE",
            )
            continue

        if cmd == "QRCODE":
            cleaned, data = _extract_quoted(args)
            parts = [p.strip() for p in cleaned.split(",")]
            try:
                x = int(parts[0])
                y = int(parts[1])
                error_correction = parts[2].upper() if len(parts) > 2 else "M"
                scale = max(1, int(parts[3])) if len(parts) > 3 else 4
                mask = parts[4] if len(parts) > 4 else "A"
                rot_raw = parts[5] if len(parts) > 5 else "0"
            except (IndexError, ValueError):
                result.diagnostics.append(
                    _unsupported(cmd_no, "QRCODE", "Malformed QRCODE parameters.")
                )
                continue
            rot_q = _parse_tspl_rotation(rot_raw)
            if rot_q is None:
                result.diagnostics.append(
                    _unsupported(
                        cmd_no,
                        "QRCODE",
                        f"Unsupported QRCODE rotation {rot_raw!r} (expected 0, 90, 180, or 270).",
                    )
                )
                continue
            if error_correction not in ("L", "M", "Q", "H"):
                error_correction = "M"
            qr_data = data
            if mask.upper() == "M":
                qr_data, recognized = _decode_tspl_qr_manual_data(data)
                if not recognized:
                    result.diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="QRCODE_MANUAL_MODE_LITERAL",
                            command="QRCODE",
                            offset=cmd_no,
                            message=(
                                "Unrecognized or multi-segment QRCODE manual mode prefix; "
                                "encoding data literally."
                            ),
                        )
                    )
            _add_element(
                TsplQrElement(x, y, error_correction, scale, mask, rot_q, qr_data),
                cmd_no,
                "QRCODE",
            )
            continue

        if cmd == "BOX":
            nums = _NUMBER_RE.findall(args)
            if len(nums) >= 5:
                _add_element(
                    TsplBoxElement(
                        int(float(nums[0])),
                        int(float(nums[1])),
                        int(float(nums[2])),
                        int(float(nums[3])),
                        max(1, int(float(nums[4]))),
                    ),
                    cmd_no,
                    "BOX",
                )
            else:
                result.diagnostics.append(
                    _unsupported(cmd_no, "BOX", "Malformed BOX (expected x1,y1,x2,y2,thickness).")
                )
            continue

        if cmd == "BAR":
            nums = _NUMBER_RE.findall(args)
            if len(nums) >= 4:
                _add_element(
                    TsplBarElement(
                        int(float(nums[0])),
                        int(float(nums[1])),
                        max(1, int(float(nums[2]))),
                        max(1, int(float(nums[3]))),
                    ),
                    cmd_no,
                    "BAR",
                )
            else:
                result.diagnostics.append(
                    _unsupported(cmd_no, "BAR", "Malformed BAR (expected x,y,width,height).")
                )
            continue

        if cmd == "CIRCLE":
            parts = [p.strip() for p in args.split(",")]
            if len(parts) == 4:
                vals = [_parse_strict_int(p) for p in parts]
                if all(v is not None for v in vals):
                    cx, cy, diam, thick = (
                        vals[0],
                        vals[1],
                        vals[2],
                        vals[3],
                    )
                    assert (
                        cx is not None and cy is not None and diam is not None and thick is not None
                    )
                    if diam > 0 and thick > 0:
                        _add_element(TsplCircleElement(cx, cy, diam, thick), cmd_no, "CIRCLE")
                        continue
            result.diagnostics.append(
                _unsupported(
                    cmd_no,
                    "CIRCLE",
                    "Malformed CIRCLE (expected x,y,diameter,thickness with positive size).",
                )
            )
            continue

        if cmd == "ELLIPSE":
            parts = [p.strip() for p in args.split(",")]
            if len(parts) == 5:
                vals = [_parse_strict_int(p) for p in parts]
                if all(v is not None for v in vals):
                    ex, ey, ew, eh, thick = vals[0], vals[1], vals[2], vals[3], vals[4]
                    assert (
                        ex is not None
                        and ey is not None
                        and ew is not None
                        and eh is not None
                        and thick is not None
                    )
                    if ew > 0 and eh > 0 and thick > 0:
                        _add_element(TsplEllipseElement(ex, ey, ew, eh, thick), cmd_no, "ELLIPSE")
                        continue
            result.diagnostics.append(
                _unsupported(
                    cmd_no,
                    "ELLIPSE",
                    "Malformed ELLIPSE (expected x,y,width,height,thickness with positive size).",
                )
            )
            continue

        if cmd == "DIAGONAL":
            parts = [p.strip() for p in args.split(",")]
            if len(parts) == 5:
                vals = [_parse_strict_int(p) for p in parts]
                if all(v is not None for v in vals):
                    dx1, dy1, dx2, dy2, thick = vals[0], vals[1], vals[2], vals[3], vals[4]
                    assert (
                        dx1 is not None
                        and dy1 is not None
                        and dx2 is not None
                        and dy2 is not None
                        and thick is not None
                    )
                    if thick > 0:
                        _add_element(
                            TsplDiagonalElement(dx1, dy1, dx2, dy2, thick),
                            cmd_no,
                            "DIAGONAL",
                        )
                        continue
            result.diagnostics.append(
                _unsupported(
                    cmd_no,
                    "DIAGONAL",
                    "Malformed DIAGONAL (expected x1,y1,x2,y2,thickness with thickness > 0).",
                )
            )
            continue

        if cmd == "DMATRIX":
            cleaned, data = _extract_quoted(args)
            if '"' not in args:
                result.diagnostics.append(
                    _unsupported(
                        cmd_no,
                        "DMATRIX",
                        'Malformed DMATRIX (expected quoted "content").',
                    )
                )
                continue
            parts = [p.strip() for p in cleaned.split(",") if p.strip()]
            if len(parts) < 4:
                result.diagnostics.append(
                    _unsupported(
                        cmd_no,
                        "DMATRIX",
                        "Malformed DMATRIX (expected x,y,width,height,[options,]content).",
                    )
                )
                continue
            head_vals = [_parse_strict_int(p) for p in parts[:4]]
            if any(v is None for v in head_vals):
                result.diagnostics.append(
                    _unsupported(cmd_no, "DMATRIX", "Malformed DMATRIX integer geometry.")
                )
                continue
            dmx, dmy, dmw, dmh = head_vals[0], head_vals[1], head_vals[2], head_vals[3]
            assert dmx is not None and dmy is not None and dmw is not None and dmh is not None
            if dmw <= 0 or dmh <= 0:
                result.diagnostics.append(
                    _unsupported(cmd_no, "DMATRIX", "DMATRIX width and height must be positive.")
                )
                continue

            module_size: int | None = None
            rot_q = 0
            rectangular = False
            escape_enabled = False
            bad_opt: str | None = None
            for opt in parts[4:]:
                low = opt.lower()
                if low.startswith("x") and len(low) > 1:
                    mv = _parse_strict_int(low[1:])
                    if mv is None or mv <= 0 or mv > 32:
                        bad_opt = f"invalid DMATRIX module size {opt!r}"
                        break
                    module_size = mv
                elif low.startswith("r") and len(low) > 1:
                    rq = _parse_tspl_rotation(low[1:])
                    if rq is None:
                        bad_opt = (
                            f"unsupported DMATRIX rotation {opt!r} (expected r0/r90/r180/r270)"
                        )
                        break
                    rot_q = rq
                elif low.startswith("c") and len(low) > 1:
                    cv = _parse_strict_int(low[1:])
                    if cv not in (0, 1):
                        bad_opt = f"invalid DMATRIX escape option {opt!r} (expected c0 or c1)"
                        break
                    escape_enabled = cv == 1
                elif low.startswith("a") and len(low) > 1:
                    av = _parse_strict_int(low[1:])
                    if av not in (0, 1):
                        bad_opt = f"invalid DMATRIX aspect option {opt!r} (expected a0 or a1)"
                        break
                    rectangular = av == 1
                else:
                    # Optional trailing symbol row/col integers (10..144) per TSPL2 manual
                    rc_val = _parse_strict_int(opt)
                    if rc_val is None or rc_val < 8 or rc_val > 144:
                        bad_opt = f"unsupported DMATRIX parameter {opt!r}"
                        break

            if bad_opt is not None:
                result.diagnostics.append(_unsupported(cmd_no, "DMATRIX", bad_opt))
                continue

            dm_data = data
            if escape_enabled:
                dm_data = re.sub(
                    r"~d(\d{3})",
                    lambda m: chr(int(m.group(1))) if int(m.group(1)) <= 255 else m.group(0),
                    dm_data,
                )
            resolved_scale = (
                module_size if module_size is not None else max(2, min(8, min(dmw, dmh) // 24))
            )
            _add_element(
                TsplDataMatrixElement(
                    dmx,
                    dmy,
                    dmw,
                    dmh,
                    module_size=resolved_scale,
                    rotation=rot_q,
                    rectangular=rectangular,
                    data=dm_data,
                ),
                cmd_no,
                "DMATRIX",
            )
            continue

        if cmd == "PRINT":
            parsed_copies = _parse_print_copies(args)
            if isinstance(parsed_copies, str):
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="INVALID_PRINT_QUANTITY",
                        command="PRINT",
                        offset=cmd_no,
                        message=f"Invalid PRINT arguments {args!r}: {parsed_copies}.",
                    )
                )
                current_label = None
                continue
            _finalize(parsed_copies, cmd_no)
            continue

        if cmd == "END":
            _finalize(1, cmd_no)
            continue

    if current_label is not None:
        result.diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.WARNING,
                code="UNTERMINATED_LABEL",
                message="TSPL label content was not terminated by PRINT or END.",
            )
        )
        _finalize(1, cmd_no)

    return result
