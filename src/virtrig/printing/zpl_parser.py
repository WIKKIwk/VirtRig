"""Deterministic ZPL II verified-subset parser with explicit unsupported-command diagnostics."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from virtrig.printing.models import DiagnosticSeverity, RenderDiagnostic, SecurityLimits


@dataclass(frozen=True)
class ZplTextElement:
    x: int
    y: int
    text: str
    font_name: str = "0"
    orientation: str = "N"  # N, R, I, B
    font_height: int = 30
    font_width: int = 24
    reverse: bool = False
    is_baseline: bool = False
    block_width: int | None = None
    block_max_lines: int = 1
    block_line_spacing: int = 0
    block_align: str = "L"  # L, C, R, J


@dataclass(frozen=True)
class ZplBoxElement:
    x: int
    y: int
    width: int
    height: int
    thickness: int = 1
    color: str = "B"  # B or W
    rounding: int = 0
    reverse: bool = False


@dataclass(frozen=True)
class ZplCircleElement:
    x: int
    y: int
    diameter: int
    thickness: int = 1
    color: str = "B"
    reverse: bool = False


@dataclass(frozen=True)
class ZplEllipseElement:
    x: int
    y: int
    width: int
    height: int
    thickness: int = 1
    color: str = "B"
    reverse: bool = False


@dataclass(frozen=True)
class ZplLineElement:
    x1: int
    y1: int
    x2: int
    y2: int
    thickness: int = 1
    color: str = "B"
    reverse: bool = False
    # ^GD diagonal direction: "R" (or "/") = bottom-left to top-right,
    # "L" (or "\") = top-left to bottom-right. Endpoints above already
    # reflect this direction; the field records it for SVG/inspection.
    direction: str = "R"


@dataclass(frozen=True)
class ZplBarcodeElement:
    x: int
    y: int
    symbology: str  # code128, code39, ean13, upca, qr, datamatrix
    data: str
    orientation: str = "N"
    height: int = 60
    module_width: int = 2
    print_interpretation: bool = True
    interpretation_above: bool = False
    magnification: int = 4
    error_correction: str = "M"
    reverse: bool = False
    is_baseline: bool = False


@dataclass(frozen=True)
class ZplBitmapElement:
    x: int
    y: int
    bytes_per_row: int
    total_rows: int
    bitmap_bytes: bytes
    reverse: bool = False


ZplElement = (
    ZplTextElement
    | ZplBoxElement
    | ZplCircleElement
    | ZplEllipseElement
    | ZplLineElement
    | ZplBarcodeElement
    | ZplBitmapElement
)


@dataclass
class ZplLabel:
    label_index: int
    print_width_dots: int | None = None
    label_length_dots: int | None = None
    home_x: int = 0
    home_y: int = 0
    copies: int = 1
    elements: list[ZplElement] = field(default_factory=list)


@dataclass
class ZplParsedJob:
    labels: list[ZplLabel] = field(default_factory=list)
    diagnostics: list[RenderDiagnostic] = field(default_factory=list)


_SAFE_CONTROL_COMMANDS: frozenset[str] = frozenset({"~HS", "~HI"})
_SECURITY_BLOCKED_COMMANDS: frozenset[str] = frozenset({"^DF", "^XF", "^XG", "^ID", "^IL", "^IS"})


def _parse_int(value: str, default: int) -> int:
    s = value.strip()
    if not s:
        return default
    try:
        return int(float(s))
    except (ValueError, OverflowError):
        return default


def _decode_fh(text: str, indicator: str) -> str:
    if not indicator or len(indicator) != 1:
        return text
    esc = re.escape(indicator)

    def _repl(match: re.Match[str]) -> str:
        hex_val = match.group(1)
        return bytes([int(hex_val, 16)]).decode("latin-1")

    return re.sub(rf"{esc}([0-9A-Fa-f]{{2}})", _repl, text)


def _strip_qr_prefix(data: str) -> tuple[str, str | None]:
    """Strip standard ZPL ^BQ data prefixes (e.g. ``QA,``, ``MA,``, ``LA,``, ``HA,``)."""
    m = re.match(r"^([HQML])([AM]),(.*)$", data, flags=re.DOTALL)
    if m:
        return m.group(3), m.group(1)
    m2 = re.match(r"^([HQML])M,([ANBK])(.*)$", data, flags=re.DOTALL)
    if m2:
        return m2.group(3), m2.group(1)
    return data, None


def _tokenize_zpl(source: str) -> list[tuple[int, str, str]]:
    """Tokenize ZPL commands into ``(offset, cmd_code, args)`` tuples.

    Preserves arbitrary characters inside ``^FD...^FS`` and ``^FX...^FS`` payloads,
    including commas and newlines, until the next ``^FS`` or ``^XZ``.
    """
    tokens: list[tuple[int, str, str]] = []
    n = len(source)
    i = 0

    while i < n:
        ch = source[i]
        if ch not in ("^", "~"):
            i += 1
            continue

        start = i
        if i + 1 >= n:
            break

        # Special single-letter command ^A<font><orient>,<h>,<w>
        if ch == "^" and source[i + 1].upper() == "A" and (i + 2 < n and source[i + 2] != "@"):
            cmd = "^A"
            j = i + 2
            while j < n and source[j] not in ("^", "~"):
                j += 1
            tokens.append((start, cmd, source[i + 2 : j].strip()))
            i = j
            continue

        if i + 2 >= n:
            break
        cmd = (source[i] + source[i + 1 : i + 3]).upper()
        arg_start = i + 3

        if cmd in ("^FD", "^FX"):
            # Consume until ^FS or ^XZ (or end of string)
            j = arg_start
            while j < n:
                if source[j] == "^" and source[j : j + 3].upper() in ("^FS", "^XZ"):
                    break
                j += 1
            tokens.append((start, cmd, source[arg_start:j]))
            i = j
            continue

        j = arg_start
        while j < n and source[j] not in ("^", "~"):
            j += 1
        tokens.append((start, cmd, source[arg_start:j].strip()))
        i = j

    return tokens


_HEX_DIGITS = frozenset("0123456789ABCDEFabcdef")


def _decompress_zpl_gfa(
    raw_gf: str,
    *,
    total_bytes: int,
    bytes_per_row: int,
    max_bytes: int,
) -> tuple[bytes, list[tuple[str, str]]]:
    """Decode uncompressed ASCII hex or Zebra ZPL II Alternative Data Compression (RLE).

    Implements the official Zebra ZPL II ``^GFA`` / ``~DG`` RLE scheme:
    - ``G``..``Y``: repeat counts ``1``..``19`` for the next hex nibble.
    - ``g``..``z``: repeat counts ``20``..``400`` (steps of 20); consecutive count letters sum.
    - ``,``: fill remainder of current row (or full row at column 0) with ``0`` nibbles.
    - ``!``: fill remainder of current row (or full row at column 0) with ``F`` nibbles.
    - ``:``: repeat the entire previous row verbatim (valid at start of row after row 1).

    Strictly bounded by ``min(total_bytes, max_bytes)`` bytes to prevent decompression bombs.
    """
    stripped = raw_gf.lstrip()
    if stripped.startswith((":Z64:", ":B64:")):
        tag = stripped[:5]
        return (
            b"",
            [
                (
                    "UNSUPPORTED_COMMAND",
                    f"Unsupported ^GFA {tag} encoding "
                    "(supported: uncompressed ASCII hex and Zebra ASCII-Hex RLE).",
                )
            ],
        )

    target_bytes = min(total_bytes, max_bytes)
    max_nibbles = target_bytes * 2
    row_nibbles = bytes_per_row * 2

    nibbles = bytearray()
    pending_repeat = 0
    invalid_seen = False
    dangling_repeat = False
    bad_colon = False
    limit_exceeded = False

    for ch in raw_gf:
        if ch in " \t\r\n":
            continue
        if "G" <= ch <= "Y":
            pending_repeat += ord(ch) - ord("G") + 1
            if len(nibbles) + pending_repeat > max_nibbles:
                limit_exceeded = True
                break
        elif "g" <= ch <= "z":
            pending_repeat += (ord(ch) - ord("g") + 1) * 20
            if len(nibbles) + pending_repeat > max_nibbles:
                limit_exceeded = True
                break
        elif ch in _HEX_DIGITS:
            count = pending_repeat if pending_repeat > 0 else 1
            pending_repeat = 0
            if len(nibbles) + count > max_nibbles:
                limit_exceeded = True
                break
            nibbles.extend(ch.upper().encode("ascii") * count)
        elif ch in (",", "!"):
            if pending_repeat > 0:
                dangling_repeat = True
                pending_repeat = 0
            col = len(nibbles) % row_nibbles
            rem = row_nibbles - col
            if len(nibbles) + rem > max_nibbles:
                limit_exceeded = True
                break
            fill_byte = b"0" if ch == "," else b"F"
            nibbles.extend(fill_byte * rem)
        elif ch == ":":
            if pending_repeat > 0:
                dangling_repeat = True
                pending_repeat = 0
            col = len(nibbles) % row_nibbles
            if col != 0 or len(nibbles) < row_nibbles:
                bad_colon = True
                continue
            if len(nibbles) + row_nibbles > max_nibbles:
                limit_exceeded = True
                break
            nibbles.extend(nibbles[-row_nibbles:])
        else:
            invalid_seen = True
            pending_repeat = 0

    if pending_repeat > 0 and not limit_exceeded:
        dangling_repeat = True

    issues: list[tuple[str, str]] = []
    if limit_exceeded:
        issues.append(
            (
                "GF_DECOMPRESSION_LIMIT",
                f"^GFA decompression exceeded declared/bounded limit ({target_bytes} bytes).",
            )
        )
    if invalid_seen:
        issues.append(
            (
                "MALFORMED_GF",
                "Malformed or unsupported non-hex/non-RLE characters in ^GFA payload.",
            )
        )
    if dangling_repeat:
        issues.append(
            (
                "MALFORMED_GF",
                "Dangling ^GFA RLE repeat count without a following hex digit.",
            )
        )
    if bad_colon:
        issues.append(
            (
                "MALFORMED_GF",
                "Invalid ^GFA ':' row-repeat control on first row or mid-row.",
            )
        )

    if len(nibbles) % 2 == 1:
        nibbles.append(ord("0"))
    bmp = bytes.fromhex(nibbles.decode("ascii"))[:target_bytes]
    return bmp, issues


def parse_zpl(raw_bytes: bytes, *, limits: SecurityLimits | None = None) -> ZplParsedJob:
    """Parse a raw ZPL II byte stream into structured labels and explicit diagnostics."""
    sec = limits or SecurityLimits()
    result = ZplParsedJob()

    if len(raw_bytes) > sec.max_job_bytes:
        result.diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.ERROR,
                code="JOB_TOO_LARGE",
                message=(
                    f"ZPL job size {len(raw_bytes)} bytes exceeds limit "
                    f"({sec.max_job_bytes} bytes)."
                ),
            )
        )
        return result

    # Decode as UTF-8 with safe fallback so non-UTF8 bytes never crash parser
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    tokens = _tokenize_zpl(text)
    if not tokens:
        result.diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.ERROR,
                code="EMPTY_OR_MALFORMED_ZPL",
                message="No ZPL commands found in print stream.",
            )
        )
        return result

    in_label = False
    label_idx = 0
    current_label: ZplLabel | None = None

    # Label-wide defaults
    default_font = "0"
    default_font_h = 30
    default_font_w = 24
    by_module_width = 2
    by_height = 60
    # ^FW default field orientation, retained across fields/labels until changed.
    default_orient = "N"

    # Active field state (reset on ^FS)
    field_x = 0
    field_y = 0
    field_baseline = False
    field_reverse = False
    field_fh: str | None = None
    field_font = default_font
    field_orient = "N"
    field_font_h = default_font_h
    field_font_w = default_font_w
    field_fb: tuple[int, int, int, str] | None = None
    field_barcode: dict[str, object] | None = None
    field_data: str | None = None

    def _reset_field() -> None:
        nonlocal field_x, field_y, field_baseline, field_reverse, field_fh
        nonlocal field_font, field_orient, field_font_h, field_font_w
        nonlocal field_fb, field_barcode, field_data
        field_x = 0
        field_y = 0
        field_baseline = False
        field_reverse = False
        field_fh = None
        field_font = default_font
        field_orient = default_orient
        field_font_h = default_font_h
        field_font_w = default_font_w
        field_fb = None
        field_barcode = None
        field_data = None

    full_label: ZplLabel | None = None

    def _add_element(element: ZplElement) -> None:
        nonlocal full_label
        assert current_label is not None
        if len(current_label.elements) < sec.max_elements_per_page:
            current_label.elements.append(element)
        elif full_label is not current_label:
            full_label = current_label
            result.diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="ELEMENT_LIMIT_EXCEEDED",
                    message=f"Label exceeded max_elements_per_page ({sec.max_elements_per_page}).",
                )
            )

    def _flush_field() -> None:
        if current_label is None or field_data is None:
            _reset_field()
            return
        payload = _decode_fh(field_data, field_fh) if field_fh else field_data
        ax = current_label.home_x + field_x
        ay = current_label.home_y + field_y

        if field_barcode is not None:
            sym = str(field_barcode["symbology"])
            ecc = str(field_barcode.get("error_correction", "M"))
            if sym == "qr":
                payload, parsed_ecc = _strip_qr_prefix(payload)
                if parsed_ecc:
                    ecc = parsed_ecc
            _add_element(
                ZplBarcodeElement(
                    x=ax,
                    y=ay,
                    symbology=sym,
                    data=payload,
                    orientation=str(field_barcode.get("orientation", "N")),
                    height=int(field_barcode.get("height", by_height)),  # type: ignore[call-overload]
                    module_width=int(field_barcode.get("module_width", by_module_width)),  # type: ignore[call-overload]
                    print_interpretation=bool(field_barcode.get("print_interpretation", True)),
                    interpretation_above=bool(field_barcode.get("interpretation_above", False)),
                    magnification=int(field_barcode.get("magnification", 4)),  # type: ignore[call-overload]
                    error_correction=ecc,
                    reverse=field_reverse,
                    is_baseline=field_baseline,
                )
            )
        else:
            bw, blines, bspace, balign = field_fb if field_fb else (None, 1, 0, "L")
            _add_element(
                ZplTextElement(
                    x=ax,
                    y=ay,
                    text=payload,
                    font_name=field_font,
                    orientation=field_orient,
                    font_height=max(6, field_font_h),
                    font_width=max(6, field_font_w),
                    reverse=field_reverse,
                    is_baseline=field_baseline,
                    block_width=bw,
                    block_max_lines=blines,
                    block_line_spacing=bspace,
                    block_align=balign,
                )
            )
        _reset_field()

    for offset, cmd, args in tokens:
        if cmd in _SECURITY_BLOCKED_COMMANDS:
            result.diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="SECURITY_BLOCKED_COMMAND",
                    command=cmd,
                    offset=offset,
                    message=f"Rejected filesystem/stored-object ZPL command {cmd} for isolation.",
                )
            )
            continue

        if cmd == "^XA":
            if len(result.labels) >= sec.max_pages_per_job:
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="PAGE_LIMIT_EXCEEDED",
                        command=cmd,
                        offset=offset,
                        message=f"Exceeded max_pages_per_job ({sec.max_pages_per_job}).",
                    )
                )
                break
            in_label = True
            current_label = ZplLabel(label_index=label_idx)
            label_idx += 1
            _reset_field()
            continue

        if cmd == "^XZ":
            if in_label and current_label is not None:
                _flush_field()
                result.labels.append(current_label)
            in_label = False
            current_label = None
            continue

        if cmd in _SAFE_CONTROL_COMMANDS:
            continue

        if not in_label or current_label is None:
            result.diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="COMMAND_OUTSIDE_LABEL",
                    command=cmd,
                    offset=offset,
                    message=f"Ignored command {cmd} outside ^XA...^XZ label block.",
                )
            )
            continue

        parts = [p.strip() for p in args.split(",")] if args else []

        if cmd == "^FX":
            continue
        if cmd == "^PW":
            pw = _parse_int(parts[0] if parts else "", 0)
            if pw > 0:
                current_label.print_width_dots = pw
        elif cmd == "^LL":
            ll = _parse_int(parts[0] if parts else "", 0)
            if ll > 0:
                current_label.label_length_dots = ll
        elif cmd == "^LH":
            current_label.home_x = _parse_int(parts[0] if len(parts) > 0 else "", 0)
            current_label.home_y = _parse_int(parts[1] if len(parts) > 1 else "", 0)
        elif cmd == "^CI":
            # ^CI28 selects UTF-8; other codepages emit an info note
            cp = _parse_int(parts[0] if parts else "", 28)
            if cp not in (0, 27, 28):
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.INFO,
                        code="CODEPAGE_APPROXIMATED",
                        command=cmd,
                        offset=offset,
                        message=f"ZPL ^CI{cp} approximated using UTF-8 decoding.",
                    )
                )
        elif cmd == "^CF":
            if parts and parts[0]:
                default_font = parts[0][0].upper()
            if len(parts) > 1 and parts[1]:
                default_font_h = max(6, _parse_int(parts[1], default_font_h))
                default_font_w = default_font_h
            if len(parts) > 2 and parts[2]:
                default_font_w = max(6, _parse_int(parts[2], default_font_w))
            field_font = default_font
            field_font_h = default_font_h
            field_font_w = default_font_w
        elif cmd == "^BY":
            if len(parts) > 0 and parts[0]:
                by_module_width = max(1, min(10, _parse_int(parts[0], by_module_width)))
            if len(parts) > 2 and parts[2]:
                by_height = max(10, _parse_int(parts[2], by_height))
        elif cmd == "^PQ":
            qty = max(1, _parse_int(parts[0] if parts else "", 1))
            if qty > sec.max_copies_per_job:
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="COPIES_CLAMPED",
                        command=cmd,
                        offset=offset,
                        message=(
                            f"Requested ^PQ{qty} clamped to security limit "
                            f"({sec.max_copies_per_job})."
                        ),
                    )
                )
                qty = sec.max_copies_per_job
            current_label.copies = qty
        elif cmd in ("^FO", "^FT"):
            field_x = _parse_int(parts[0] if len(parts) > 0 else "", 0)
            field_y = _parse_int(parts[1] if len(parts) > 1 else "", 0)
            field_baseline = cmd == "^FT"
        elif cmd == "^FR":
            field_reverse = True
        elif cmd == "^FH":
            field_fh = (args[0] if args else "_")[:1]
        elif cmd == "^FB":
            bw = max(1, _parse_int(parts[0] if len(parts) > 0 else "", 200))
            blines = max(1, _parse_int(parts[1] if len(parts) > 1 else "", 1))
            bspace = _parse_int(parts[2] if len(parts) > 2 else "", 0)
            balign = parts[3][0].upper() if len(parts) > 3 and parts[3] else "L"
            field_fb = (bw, blines, bspace, balign)
        elif cmd == "^A":
            # Format: ^A<font><orient>,<h>,<w>
            head = parts[0] if parts else ""
            if len(head) >= 1:
                field_font = head[0].upper()
            if len(head) >= 2 and head[1].upper() in ("N", "R", "I", "B"):
                field_orient = head[1].upper()
            if len(parts) > 1 and parts[1]:
                field_font_h = max(6, _parse_int(parts[1], default_font_h))
                field_font_w = field_font_h
            if len(parts) > 2 and parts[2]:
                field_font_w = max(6, _parse_int(parts[2], field_font_h))
        elif cmd == "^GB":
            w = max(1, _parse_int(parts[0] if len(parts) > 0 else "", 1))
            h = max(1, _parse_int(parts[1] if len(parts) > 1 else "", 1))
            t = max(1, _parse_int(parts[2] if len(parts) > 2 else "", 1))
            col = parts[3][0].upper() if len(parts) > 3 and parts[3] else "B"
            rnd = max(0, min(8, _parse_int(parts[4] if len(parts) > 4 else "", 0)))
            _add_element(
                ZplBoxElement(
                    x=current_label.home_x + field_x,
                    y=current_label.home_y + field_y,
                    width=w,
                    height=h,
                    thickness=t,
                    color=col,
                    rounding=rnd,
                    reverse=field_reverse,
                )
            )
        elif cmd == "^GC":
            diam = max(3, _parse_int(parts[0] if len(parts) > 0 else "", 10))
            t = max(1, _parse_int(parts[1] if len(parts) > 1 else "", 1))
            col = parts[2][0].upper() if len(parts) > 2 and parts[2] else "B"
            _add_element(
                ZplCircleElement(
                    x=current_label.home_x + field_x,
                    y=current_label.home_y + field_y,
                    diameter=diam,
                    thickness=t,
                    color=col,
                    reverse=field_reverse,
                )
            )
        elif cmd == "^GD":
            # Zebra ^GD<w>,<h>,<t>,<c>,<o>: diagonal across the w x h box whose
            # top-left corner is the ^FO/^LH field origin. o: R (or "/") =
            # right-leaning "/" (bottom-left to top-right, default), L (or "\")
            # = left-leaning "\" (top-left to bottom-right).
            t = max(1, _parse_int(parts[2] if len(parts) > 2 else "", 1))
            w_raw = _parse_int(parts[0] if len(parts) > 0 else "", 0)
            h_raw = _parse_int(parts[1] if len(parts) > 1 else "", 0)
            w = w_raw if w_raw > 0 else max(t, 3)
            h = h_raw if h_raw > 0 else max(t, 3)
            col = "W" if len(parts) > 3 and parts[3][:1].upper() == "W" else "B"
            orient_raw = parts[4][:1].upper() if len(parts) > 4 and parts[4] else "R"
            direction = "L" if orient_raw in ("L", "\\") else "R"
            ox = current_label.home_x + field_x
            oy = current_label.home_y + field_y
            if direction == "L":
                x1, y1, x2, y2 = ox, oy, ox + w - 1, oy + h - 1
            else:
                x1, y1, x2, y2 = ox, oy + h - 1, ox + w - 1, oy
            _add_element(
                ZplLineElement(
                    x1=x1,
                    y1=y1,
                    x2=x2,
                    y2=y2,
                    thickness=t,
                    color=col,
                    reverse=field_reverse,
                    direction=direction,
                )
            )
        elif cmd == "^GE":
            # Zebra ^GE<w>,<h>,<t>,<c>: ellipse of width w and height h whose
            # top-left corner is the ^FO/^LH field origin.
            t = max(1, min(4095, _parse_int(parts[2] if len(parts) > 2 else "", 1)))
            w_raw = _parse_int(parts[0] if len(parts) > 0 else "", 0)
            h_raw = _parse_int(parts[1] if len(parts) > 1 else "", 0)
            w = max(1, min(4095, w_raw if w_raw > 0 else t))
            h = max(1, min(4095, h_raw if h_raw > 0 else t))
            col = "W" if len(parts) > 3 and parts[3][:1].upper() == "W" else "B"
            _add_element(
                ZplEllipseElement(
                    x=current_label.home_x + field_x,
                    y=current_label.home_y + field_y,
                    width=w,
                    height=h,
                    thickness=t,
                    color=col,
                    reverse=field_reverse,
                )
            )
        elif cmd == "^FW":
            # ^FW<r>[,z] — default field orientation for following fields that
            # do not specify an orientation explicitly (e.g. bare ^A0).
            fw_val = parts[0][:1].upper() if parts and parts[0] else "N"
            default_orient = fw_val if fw_val in ("N", "R", "I", "B") else "N"
            field_orient = default_orient
        elif cmd == "^GF":
            # ^GF<format>,<binary_byte_count>,<graphic_field_count>,<bytes_per_row>,<data>
            gf_parts = args.split(",", 4)
            if len(gf_parts) < 5:
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="MALFORMED_GF",
                        command=cmd,
                        offset=offset,
                        message="Malformed ^GF command (expected 5 comma-separated fields).",
                    )
                )
                continue
            fmt = gf_parts[0].strip().upper() or "A"
            total_bytes = _parse_int(gf_parts[2], 0)
            bpr = _parse_int(gf_parts[3], 0)
            raw_gf = gf_parts[4]
            if bpr <= 0 or total_bytes <= 0 or total_bytes > sec.max_job_bytes:
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="INVALID_GF_DIMENSIONS",
                        command=cmd,
                        offset=offset,
                        message=f"Invalid ^GF dimensions: total_bytes={total_bytes}, bpr={bpr}.",
                    )
                )
                continue
            if fmt == "A":
                max_gf_bytes = min(sec.max_job_bytes, max(1, (sec.max_pixels + 7) // 8))
                bmp, gf_issues = _decompress_zpl_gfa(
                    raw_gf,
                    total_bytes=total_bytes,
                    bytes_per_row=bpr,
                    max_bytes=max_gf_bytes,
                )
                for issue_code, issue_msg in gf_issues:
                    result.diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code=issue_code,
                            command=cmd,
                            offset=offset,
                            message=issue_msg,
                        )
                    )
            elif fmt == "B":
                bmp = raw_gf.encode("latin-1")[:total_bytes]
            else:
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="UNSUPPORTED_COMMAND",
                        command=f"^GF{fmt}",
                        offset=offset,
                        message=f"Unsupported ^GF compression format {fmt!r} (supported: A, B).",
                    )
                )
                continue
            if len(bmp) < total_bytes and not any(
                d.code in ("UNSUPPORTED_COMMAND", "GF_DECOMPRESSION_LIMIT") and d.offset == offset
                for d in result.diagnostics
            ):
                result.diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="MALFORMED_GF",
                        command=cmd,
                        offset=offset,
                        message=(
                            f"Truncated ^GF{fmt} payload: got {len(bmp)} of {total_bytes} bytes."
                        ),
                    )
                )
            rows = max(1, total_bytes // bpr)
            _add_element(
                ZplBitmapElement(
                    x=current_label.home_x + field_x,
                    y=current_label.home_y + field_y,
                    bytes_per_row=bpr,
                    total_rows=rows,
                    bitmap_bytes=bmp,
                    reverse=field_reverse,
                )
            )
        elif cmd == "^BC":
            orient = parts[0][0].upper() if len(parts) > 0 and parts[0] else default_orient
            h = _parse_int(parts[1] if len(parts) > 1 else "", by_height)
            interp = (parts[2][0].upper() if len(parts) > 2 and parts[2] else "Y") != "N"
            above = (parts[3][0].upper() if len(parts) > 3 and parts[3] else "N") == "Y"
            field_barcode = {
                "symbology": "code128",
                "orientation": orient,
                "height": max(15, h),
                "module_width": by_module_width,
                "print_interpretation": interp,
                "interpretation_above": above,
            }
        elif cmd == "^B3":
            orient = parts[0][0].upper() if len(parts) > 0 and parts[0] else default_orient
            h = _parse_int(parts[2] if len(parts) > 2 else "", by_height)
            interp = (parts[3][0].upper() if len(parts) > 3 and parts[3] else "Y") != "N"
            above = (parts[4][0].upper() if len(parts) > 4 and parts[4] else "N") == "Y"
            field_barcode = {
                "symbology": "code39",
                "orientation": orient,
                "height": max(15, h),
                "module_width": by_module_width,
                "print_interpretation": interp,
                "interpretation_above": above,
            }
        elif cmd == "^BE":
            orient = parts[0][0].upper() if len(parts) > 0 and parts[0] else default_orient
            h = _parse_int(parts[1] if len(parts) > 1 else "", by_height)
            interp = (parts[2][0].upper() if len(parts) > 2 and parts[2] else "Y") != "N"
            above = (parts[3][0].upper() if len(parts) > 3 and parts[3] else "N") == "Y"
            field_barcode = {
                "symbology": "ean13",
                "orientation": orient,
                "height": max(20, h),
                "module_width": by_module_width,
                "print_interpretation": interp,
                "interpretation_above": above,
            }
        elif cmd == "^BU":
            orient = parts[0][0].upper() if len(parts) > 0 and parts[0] else default_orient
            h = _parse_int(parts[1] if len(parts) > 1 else "", by_height)
            interp = (parts[2][0].upper() if len(parts) > 2 and parts[2] else "Y") != "N"
            above = (parts[3][0].upper() if len(parts) > 3 and parts[3] else "N") == "Y"
            field_barcode = {
                "symbology": "upca",
                "orientation": orient,
                "height": max(20, h),
                "module_width": by_module_width,
                "print_interpretation": interp,
                "interpretation_above": above,
            }
        elif cmd == "^BQ":
            orient = parts[0][0].upper() if len(parts) > 0 and parts[0] else default_orient
            mag = max(1, min(10, _parse_int(parts[2] if len(parts) > 2 else "", 4)))
            ecc = parts[3][0].upper() if len(parts) > 3 and parts[3] else "M"
            field_barcode = {
                "symbology": "qr",
                "orientation": orient,
                "magnification": mag,
                "error_correction": ecc if ecc in ("L", "M", "Q", "H") else "M",
            }
        elif cmd == "^BX":
            orient = parts[0][0].upper() if len(parts) > 0 and parts[0] else default_orient
            mod_h = max(2, min(16, _parse_int(parts[1] if len(parts) > 1 else "", 4)))
            field_barcode = {
                "symbology": "datamatrix",
                "orientation": orient,
                "magnification": mod_h,
            }
        elif cmd == "^FD":
            field_data = args
        elif cmd == "^FS":
            _flush_field()
        else:
            result.diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="UNSUPPORTED_COMMAND",
                    command=cmd,
                    offset=offset,
                    message=f"Unsupported ZPL command {cmd!r} (explicitly skipped).",
                )
            )

    if in_label and current_label is not None:
        result.diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.WARNING,
                code="UNTERMINATED_LABEL",
                message="ZPL label opened with ^XA was missing closing ^XZ terminator.",
            )
        )
        _flush_field()
        result.labels.append(current_label)

    return result
