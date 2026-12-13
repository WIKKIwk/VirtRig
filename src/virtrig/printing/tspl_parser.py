"""Pure-Python TSPL / TSPL2 verified-subset parser with explicit diagnostics.

Parses the TSC TSPL/TSPL2 command subset (``SIZE``, ``GAP``, ``BLINE``,
``DIRECTION``, ``REFERENCE``, ``CLS``, ``TEXT``, ``BARCODE``, ``QRCODE``,
``BOX``, ``BAR``, ``BITMAP``, ``PRINT``) line by line. Unknown commands emit
line-level ``UNSUPPORTED_COMMAND`` diagnostics; storage/filesystem commands
(``DOWNLOAD``, ``RUN``, ``KILL``, ``EOP``) are rejected with
``SECURITY_BLOCKED_COMMAND`` without touching the host filesystem.

TSPL field coordinates are expressed in printer dots at the label's native
resolution. The parser keeps physical units (``SIZE``, ``GAP``, ``BLINE`` in
inches by default, ``mm``, or ``dot``) and raw dot coordinates separately;
:mod:`virtrig.printing.backends.PillowTsplBackend` converts physical units to
the rendering canvas using the media ``dpmm`` while preserving ``dot`` sizes
as exact pixel dimensions.

Simulated sensor limits: ``GAP`` and ``BLINE`` are parsed as media-sensing
metadata on :class:`TsplLabel` (kept strictly separate from drawable elements
so sensing commands never draw ink), and unsupported/mixed unit forms produce
explicit diagnostics. Physical gap/black-mark optical feed detection and media
out-of-sync hardware faults are not simulated by the offline rasterizer.
"""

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
        "BOX",
        "BAR",
        "BITMAP",
        "PRINT",
        "END",
    }
)

# Storage / filesystem commands that must never reach the host filesystem.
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

# TSPL direction (1 = normal) -> Pillow rotation letter reused from ZPL backend.
_TSPL_DIRECTION_TO_ROT: dict[int, str] = {0: "R", 1: "N", 2: "I", 3: "B"}
_DIRECTION_OFFSET: dict[int, int] = {0: 1, 1: 0, 2: 2, 3: 3}

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")
_QUOTED_RE = re.compile(r'"([^"]*)"')


def _parse_int(value: str, default: int) -> int:
    s = (value or "").strip()
    if not s:
        return default
    try:
        return int(float(s))
    except ValueError:
        return default


def _extract_quoted(args: str) -> tuple[str, str]:
    """Return ``(args_without_trailing_quoted_payload, last_quoted_string)``.

    Only the final quoted segment (the variable data payload) is removed so that
    quoted positional fields such as TSPL font names (``"3"``) and barcode
    symbologies (``"128"``) remain in the comma-split argument list.
    """
    parts = _QUOTED_RE.findall(args)
    data = parts[-1] if parts else ""
    if parts:
        last = parts[-1]
        idx = args.rfind(f'"{last}"')
        cleaned = args[:idx] + args[idx + len(last) + 2 :]
    else:
        cleaned = args
    return cleaned, data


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
    symbology: str  # code128, code39, ean13, upca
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


TsplElement = (
    TsplTextElement
    | TsplBoxElement
    | TsplBarElement
    | TsplBarcodeElement
    | TsplQrElement
    | TsplBitmapElement
)


@dataclass
class TsplLabel:
    label_index: int
    width_mm: float | None = None
    height_mm: float | None = None
    width_dots: int | None = None
    height_dots: int | None = None
    gap_mm: float | None = 2.0
    gap_offset_mm: float | None = 0.0
    gap_dots: int | None = None
    gap_offset_dots: int | None = None
    bline_mm: float | None = None
    bline_offset_mm: float | None = None
    bline_dots: int | None = None
    bline_offset_dots: int | None = None
    direction: int = 1  # 1 = normal direction
    mirror: bool = False
    reference_x: int = 0
    reference_y: int = 0
    copies: int = 1
    elements: list[TsplElement] = field(default_factory=list)

    def resolved_gap_mm(self, dpmm: float) -> tuple[float, float]:
        """Return (gap_mm, gap_offset_mm) converted at the active printhead pitch."""
        if self.gap_dots is not None and self.gap_offset_dots is not None:
            return (round(self.gap_dots / dpmm, 4), round(self.gap_offset_dots / dpmm, 4))
        return (
            float(self.gap_mm) if self.gap_mm is not None else 2.0,
            float(self.gap_offset_mm) if self.gap_offset_mm is not None else 0.0,
        )

    def resolved_bline_mm(self, dpmm: float) -> tuple[float, float] | None:
        """Return (bline_height_mm, bline_extra_feed_mm) at the active pitch, or None if unset."""
        if self.bline_dots is not None and self.bline_offset_dots is not None:
            return (round(self.bline_dots / dpmm, 4), round(self.bline_offset_dots / dpmm, 4))
        if self.bline_mm is not None and self.bline_offset_mm is not None:
            return (float(self.bline_mm), float(self.bline_offset_mm))
        return None


@dataclass
class TsplParsedJob:
    labels: list[TsplLabel] = field(default_factory=list)
    diagnostics: list[RenderDiagnostic] = field(default_factory=list)


def _unsupported(offset: int, cmd: str, message: str) -> RenderDiagnostic:
    return RenderDiagnostic(
        severity=DiagnosticSeverity.WARNING,
        code="UNSUPPORTED_COMMAND",
        command=cmd,
        offset=offset,
        message=message,
    )


_DIM_OPERAND_RE = re.compile(r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*([a-zA-Z]*)\s*$")


def _parse_dimension_pair(args: str, *, allow_zero: bool) -> tuple[str, float, float] | str:
    """Parse a TSPL two-operand dimension argument (`m [unit], n [unit]`).

    Per TSC TSPL/TSPL2 manual:
    - Bare numbers default to English units (inches -> multiplied by 25.4 to mm).
    - ``mm`` specifies millimetres.
    - ``dot`` specifies raw printer dots (pitch-independent pixel counts for SIZE,
      pitch-dependent distances for GAP/BLINE).

    Returns ``(unit_kind, first, second)`` where ``unit_kind`` is ``"mm"`` or
    ``"dot"``, or an error message string when malformed or unsupported.
    """
    parts = [p.strip() for p in args.split(",")]
    if len(parts) != 2:
        return "expected exactly two comma-separated operands"

    parsed_vals: list[tuple[float, str]] = []
    for raw in parts:
        m = _DIM_OPERAND_RE.match(raw)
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
    m = re.match(r"^([A-Za-z]+)", line)
    if not m:
        return "", line
    return m.group(1).upper(), line[m.end() :].strip()


def parse_tspl(raw_bytes: bytes, *, limits: SecurityLimits | None = None) -> TsplParsedJob:
    """Parse a raw TSPL/TSPL2 byte stream into labels and explicit diagnostics."""
    sec = limits or SecurityLimits()
    result = TsplParsedJob()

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

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    lines = text.split("\n")
    current_label: TsplLabel | None = None
    label_idx = 0

    def _ensure_label() -> TsplLabel:
        nonlocal current_label, label_idx
        if current_label is None:
            current_label = TsplLabel(label_index=label_idx)
            label_idx += 1
        return current_label

    def _finalize(copies: int) -> None:
        nonlocal current_label
        if current_label is None:
            return
        has_size_mm = current_label.width_mm is not None and current_label.height_mm is not None
        has_size_dots = (
            current_label.width_dots is not None and current_label.height_dots is not None
        )
        if not has_size_mm and not has_size_dots and not current_label.elements:
            current_label = None
            return
        current_label.copies = max(1, copies)
        result.labels.append(current_label)
        current_label = None

    for line_no, raw_line in enumerate(lines, start=1):
        line = raw_line.strip("\r").strip()
        if not line:
            continue

        cmd, args = _command_of(line)
        if not cmd:
            result.diagnostics.append(
                _unsupported(line_no, "", "Empty or unrecognisable TSPL line.")
            )
            continue

        if cmd in _SECURITY_BLOCKED_COMMANDS:
            result.diagnostics.append(_security_blocked(line_no, cmd))
            continue

        if cmd not in _SUPPORTED_COMMANDS:
            result.diagnostics.append(
                _unsupported(
                    line_no, cmd, f"Unsupported TSPL command {cmd!r} (explicitly skipped)."
                )
            )
            continue

        if cmd == "SIZE":
            parsed_dim = _parse_dimension_pair(args, allow_zero=False)
            if isinstance(parsed_dim, str):
                result.diagnostics.append(
                    _unsupported(line_no, "SIZE", f"Unsupported or malformed SIZE: {parsed_dim}.")
                )
            else:
                unit_kind, width, height = parsed_dim
                label = _ensure_label()
                if unit_kind == "dot":
                    label.width_dots = round(width)
                    label.height_dots = round(height)
                    label.width_mm = None
                    label.height_mm = None
                else:
                    label.width_mm = width
                    label.height_mm = height
                    label.width_dots = None
                    label.height_dots = None
            continue

        if cmd == "GAP":
            parsed_dim = _parse_dimension_pair(args, allow_zero=True)
            if isinstance(parsed_dim, str):
                result.diagnostics.append(
                    _unsupported(line_no, "GAP", f"Unsupported or malformed GAP: {parsed_dim}.")
                )
            else:
                unit_kind, gap_dist, gap_off = parsed_dim
                label = _ensure_label()
                if unit_kind == "dot":
                    label.gap_dots = round(gap_dist)
                    label.gap_offset_dots = round(gap_off)
                    label.gap_mm = None
                    label.gap_offset_mm = None
                else:
                    label.gap_mm = gap_dist
                    label.gap_offset_mm = gap_off
                    label.gap_dots = None
                    label.gap_offset_dots = None
            continue

        if cmd == "BLINE":
            # Black-mark sensing height & extra feed; sensing metadata only (never draws ink).
            parsed_dim = _parse_dimension_pair(args, allow_zero=True)
            if isinstance(parsed_dim, str):
                result.diagnostics.append(
                    _unsupported(line_no, "BLINE", f"Unsupported or malformed BLINE: {parsed_dim}.")
                )
            else:
                unit_kind, mark_height, extra_feed = parsed_dim
                label = _ensure_label()
                if unit_kind == "dot":
                    label.bline_dots = round(mark_height)
                    label.bline_offset_dots = round(extra_feed)
                    label.bline_mm = None
                    label.bline_offset_mm = None
                else:
                    label.bline_mm = mark_height
                    label.bline_offset_mm = extra_feed
                    label.bline_dots = None
                    label.bline_offset_dots = None
            continue

        if cmd == "DIRECTION":
            nums = _NUMBER_RE.findall(args)
            direction = int(nums[0]) if nums else 1
            mirror = int(nums[1]) if len(nums) > 1 else 0
            label = _ensure_label()
            label.direction = direction % 4
            label.mirror = bool(mirror)
            continue

        if cmd == "REFERENCE":
            nums = _NUMBER_RE.findall(args)
            if len(nums) >= 2:
                label = _ensure_label()
                label.reference_x = int(float(nums[0]))
                label.reference_y = int(float(nums[1]))
            else:
                result.diagnostics.append(
                    _unsupported(line_no, "REFERENCE", "Malformed REFERENCE (expected x,y).")
                )
            continue

        if cmd == "CLS":
            label = _ensure_label()
            label.elements.clear()
            continue

        if cmd == "TEXT":
            cleaned, data = _extract_quoted(args)
            parts = [p.strip() for p in cleaned.split(",")]
            try:
                x = int(parts[0])
                y = int(parts[1])
                font = (parts[2] if len(parts) > 2 else "3").strip().strip('"')
                rotation = int(parts[3]) if len(parts) > 3 else 0
                x_mult = max(1, int(parts[4])) if len(parts) > 4 else 1
                y_mult = max(1, int(parts[5])) if len(parts) > 5 else 1
            except (IndexError, ValueError):
                result.diagnostics.append(
                    _unsupported(line_no, "TEXT", "Malformed TEXT parameters.")
                )
                continue
            label = _ensure_label()
            label.elements.append(TsplTextElement(x, y, font, rotation % 4, x_mult, y_mult, data))
            continue

        if cmd == "BARCODE":
            cleaned, data = _extract_quoted(args)
            parts = [p.strip() for p in cleaned.split(",")]
            try:
                x = int(parts[0])
                y = int(parts[1])
                sym_raw = (parts[2] if len(parts) > 2 else "").strip().strip('"').upper()
                height = int(parts[3]) if len(parts) > 3 else 60
                human_readable = (parts[4].upper() if len(parts) > 4 else "Y") != "N"
                rotation = int(parts[5]) if len(parts) > 5 else 0
                narrow = max(1, int(parts[6])) if len(parts) > 6 else 2
                wide = max(1, int(parts[7])) if len(parts) > 7 else 2
            except (IndexError, ValueError):
                result.diagnostics.append(
                    _unsupported(line_no, "BARCODE", "Malformed BARCODE parameters.")
                )
                continue
            symbology = _BARCODE_SYMOLOGIES.get(sym_raw)
            if symbology is None:
                result.diagnostics.append(
                    _unsupported(line_no, "BARCODE", f"Unsupported BARCODE symbology {sym_raw!r}.")
                )
                continue
            label = _ensure_label()
            label.elements.append(
                TsplBarcodeElement(
                    x, y, symbology, height, human_readable, rotation % 4, narrow, wide, data
                )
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
                rotation = int(parts[5]) if len(parts) > 5 else 0
            except (IndexError, ValueError):
                result.diagnostics.append(
                    _unsupported(line_no, "QRCODE", "Malformed QRCODE parameters.")
                )
                continue
            if error_correction not in ("L", "M", "Q", "H"):
                error_correction = "M"
            label = _ensure_label()
            label.elements.append(
                TsplQrElement(x, y, error_correction, scale, mask, rotation % 4, data)
            )
            continue

        if cmd == "BOX":
            nums = _NUMBER_RE.findall(args)
            if len(nums) >= 5:
                label = _ensure_label()
                label.elements.append(
                    TsplBoxElement(
                        int(float(nums[0])),
                        int(float(nums[1])),
                        int(float(nums[2])),
                        int(float(nums[3])),
                        max(1, int(float(nums[4]))),
                    )
                )
            else:
                result.diagnostics.append(
                    _unsupported(line_no, "BOX", "Malformed BOX (expected x1,y1,x2,y2,thickness).")
                )
            continue

        if cmd == "BAR":
            nums = _NUMBER_RE.findall(args)
            if len(nums) >= 4:
                label = _ensure_label()
                label.elements.append(
                    TsplBarElement(
                        int(float(nums[0])),
                        int(float(nums[1])),
                        max(1, int(float(nums[2]))),
                        max(1, int(float(nums[3]))),
                    )
                )
            else:
                result.diagnostics.append(
                    _unsupported(line_no, "BAR", "Malformed BAR (expected x,y,width,height).")
                )
            continue

        if cmd == "BITMAP":
            cleaned, _ = _extract_quoted(args)
            parts = [p.strip() for p in cleaned.split(",")]
            try:
                x = int(parts[0])
                y = int(parts[1])
                bytes_per_row = max(1, int(parts[2]))
                total_rows = max(1, int(parts[3]))
                hex_data = ",".join(parts[4:])
                bitmap_bytes = bytes.fromhex(re.sub(r"[^0-9A-Fa-f]", "", hex_data))
            except (IndexError, ValueError):
                result.diagnostics.append(
                    _unsupported(line_no, "BITMAP", "Malformed BITMAP parameters.")
                )
                continue
            label = _ensure_label()
            label.elements.append(TsplBitmapElement(x, y, bytes_per_row, total_rows, bitmap_bytes))
            continue

        if cmd == "PRINT":
            nums = _NUMBER_RE.findall(args)
            copies = int(float(nums[0])) if nums else 1
            _finalize(copies)
            continue

        if cmd == "END":
            _finalize(1)
            continue

    if current_label is not None:
        result.diagnostics.append(
            RenderDiagnostic(
                severity=DiagnosticSeverity.WARNING,
                code="UNTERMINATED_LABEL",
                message="TSPL label content was not terminated by PRINT or END.",
            )
        )
        _finalize(1)

    return result
