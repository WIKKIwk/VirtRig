"""Physical media configuration, resolution math, and standard presets for Virtual Printing Lab."""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

MM_PER_INCH = 25.4
DEFAULT_MAX_PIXELS = 16_000_000  # ~4000 x 4000 ceiling to prevent allocation bombs

_PWG_CUSTOM_RE = re.compile(
    r"^custom_[a-z0-9._-]+_(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(mm|in)$",
    re.IGNORECASE,
)

_PWG_STANDARD_MAP: dict[str, str] = {
    "iso_a4_210x297mm": "a4",
    "iso_a5_148x210mm": "a5",
    "na_letter_8.5x11in": "letter",
    "na_legal_8.5x14in": "legal",
}

_PRESET_TO_PWG: dict[str, str] = {v: k for k, v in _PWG_STANDARD_MAP.items()}


class MediaType(StrEnum):
    """Physical media feeding and sensing modes."""

    GAP = "gap"
    BLACK_MARK = "black_mark"
    CONTINUOUS = "continuous"
    RECEIPT_ROLL = "receipt_roll"
    SHEET = "sheet"


class Orientation(StrEnum):
    """Logical media orientation."""

    PORTRAIT = "portrait"
    LANDSCAPE = "landscape"


class MediaConfig(BaseModel):
    """Physical media dimensions, resolution, margins, and sensing configuration.

    All physical dimensions are specified in millimeters. Specify either ``dpi``
    (e.g., ``203``, ``300``, ``600``) or native metric ``dpmm`` (e.g., ``8.0``,
    ``12.0``, ``24.0``). When ``dpmm`` is explicitly set, it takes precedence over
    ``dpi / 25.4`` so datasheet metric pitches can be reproduced deterministically.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(default="custom", min_length=1, max_length=64)
    width_mm: float = Field(default=50.0, gt=5.0, le=420.0)
    height_mm: float = Field(default=70.0, gt=5.0, le=2000.0)
    dpi: int = Field(default=203, ge=72, le=1200)
    dpmm: float | None = Field(default=None, gt=2.0, le=60.0)
    media_type: MediaType = Field(default=MediaType.GAP)
    orientation: Orientation = Field(default=Orientation.PORTRAIT)

    margin_left_mm: float = Field(default=0.0, ge=0.0, le=50.0)
    margin_right_mm: float = Field(default=0.0, ge=0.0, le=50.0)
    margin_top_mm: float = Field(default=0.0, ge=0.0, le=50.0)
    margin_bottom_mm: float = Field(default=0.0, ge=0.0, le=50.0)

    origin_x_dots: int = Field(default=0, ge=-500, le=500)
    origin_y_dots: int = Field(default=0, ge=-500, le=500)

    gap_mm: float = Field(default=2.0, ge=0.0, le=25.0)
    black_mark_mm: float = Field(default=0.0, ge=0.0, le=25.0)
    max_height_mm: float = Field(default=600.0, gt=10.0, le=2000.0)

    @model_validator(mode="after")
    def _validate_geometry(self) -> MediaConfig:
        eff_w, eff_h = self.effective_width_mm, self.effective_height_mm
        if self.margin_left_mm + self.margin_right_mm >= eff_w:
            raise ValueError(
                f"Horizontal margins ({self.margin_left_mm + self.margin_right_mm} mm) "
                f"must be smaller than effective media width ({eff_w} mm)"
            )
        if self.margin_top_mm + self.margin_bottom_mm >= eff_h:
            raise ValueError(
                f"Vertical margins ({self.margin_top_mm + self.margin_bottom_mm} mm) "
                f"must be smaller than effective media height ({eff_h} mm)"
            )
        if self.media_type == MediaType.BLACK_MARK and self.black_mark_mm <= 0.0:
            raise ValueError("black_mark media requires black_mark_mm > 0")
        if self.width_dots * self.height_dots > DEFAULT_MAX_PIXELS:
            raise ValueError(
                f"Media raster size {self.width_dots}x{self.height_dots} exceeds "
                f"safety limit ({DEFAULT_MAX_PIXELS} pixels)"
            )
        return self

    @property
    def dots_per_mm(self) -> float:
        """Effective dots per millimeter."""
        if self.dpmm is not None:
            return self.dpmm
        return self.dpi / MM_PER_INCH

    @property
    def effective_dpi(self) -> int:
        """Effective integer DPI for PNG/PDF metadata."""
        if self.dpmm is not None:
            return round(self.dpmm * MM_PER_INCH)
        return self.dpi

    @property
    def effective_dpi_exact(self) -> float:
        """Exact float DPI preserving native metric ``dpmm`` geometry in PDF/PNG metadata."""
        if self.dpmm is not None:
            return self.dpmm * MM_PER_INCH
        return float(self.dpi)

    @property
    def effective_width_mm(self) -> float:
        if self.orientation == Orientation.LANDSCAPE:
            return self.height_mm
        return self.width_mm

    @property
    def effective_height_mm(self) -> float:
        if self.orientation == Orientation.LANDSCAPE:
            return self.width_mm
        return self.height_mm

    def mm_to_dots(self, mm: float) -> int:
        """Convert physical millimeters to integer printer dots using standard rounding."""
        return round(mm * self.dots_per_mm)

    def dots_to_mm(self, dots: int) -> float:
        """Convert integer printer dots to physical millimeters."""
        return dots / self.dots_per_mm

    @property
    def width_dots(self) -> int:
        return max(1, self.mm_to_dots(self.effective_width_mm))

    @property
    def height_dots(self) -> int:
        return max(1, self.mm_to_dots(self.effective_height_mm))

    @property
    def max_height_dots(self) -> int:
        return max(self.height_dots, self.mm_to_dots(self.max_height_mm))

    @property
    def printable_box_dots(self) -> tuple[int, int, int, int]:
        """Return ``(left, top, right, bottom)`` printable bounding box in dots."""
        left = self.mm_to_dots(self.margin_left_mm)
        top = self.mm_to_dots(self.margin_top_mm)
        right = max(left + 1, self.width_dots - self.mm_to_dots(self.margin_right_mm))
        bottom = max(top + 1, self.height_dots - self.mm_to_dots(self.margin_bottom_mm))
        return (left, top, right, bottom)

    @property
    def printable_width_dots(self) -> int:
        left, _, right, _ = self.printable_box_dots
        return right - left

    @property
    def printable_height_dots(self) -> int:
        _, top, _, bottom = self.printable_box_dots
        return bottom - top

    @property
    def is_continuous(self) -> bool:
        return self.media_type in (MediaType.CONTINUOUS, MediaType.RECEIPT_ROLL)

    @classmethod
    def preset(
        cls,
        name: str,
        *,
        dpi: int = 203,
        dpmm: float | None = None,
        orientation: Orientation = Orientation.PORTRAIT,
    ) -> MediaConfig:
        """Create a standard physical media configuration by preset name.

        Supported presets: ``30x20``, ``40x30``, ``50x70``, ``100x150``,
        ``receipt_58mm``, ``receipt_80mm``, ``a4``, ``a5``, ``letter``, ``legal``,
        ``4x6in``, ``2x1in``, ``58x40``, ``70x100``.
        """
        key = name.strip().lower().replace("-", "_").replace(" ", "_")
        presets: dict[str, dict[str, object]] = {
            "30x20": {
                "name": "30x20mm",
                "width_mm": 30.0,
                "height_mm": 20.0,
                "media_type": MediaType.GAP,
                "gap_mm": 2.0,
            },
            "40x30": {
                "name": "40x30mm",
                "width_mm": 40.0,
                "height_mm": 30.0,
                "media_type": MediaType.GAP,
                "gap_mm": 2.0,
            },
            "50x70": {
                "name": "50x70mm",
                "width_mm": 50.0,
                "height_mm": 70.0,
                "media_type": MediaType.GAP,
                "gap_mm": 3.0,
            },
            "100x150": {
                "name": "100x150mm",
                "width_mm": 100.0,
                "height_mm": 150.0,
                "media_type": MediaType.GAP,
                "gap_mm": 3.0,
            },
            "receipt_58mm": {
                "name": "receipt_58mm",
                "width_mm": 58.0,
                "height_mm": 120.0,
                "media_type": MediaType.RECEIPT_ROLL,
                "margin_left_mm": 5.0,
                "margin_right_mm": 5.0,
                "margin_top_mm": 2.0,
                "margin_bottom_mm": 4.0,
                "gap_mm": 0.0,
                "max_height_mm": 600.0,
            },
            "receipt_80mm": {
                "name": "receipt_80mm",
                "width_mm": 80.0,
                "height_mm": 150.0,
                "media_type": MediaType.RECEIPT_ROLL,
                "margin_left_mm": 4.0,
                "margin_right_mm": 4.0,
                "margin_top_mm": 2.0,
                "margin_bottom_mm": 4.0,
                "gap_mm": 0.0,
                "max_height_mm": 800.0,
            },
            "a4": {
                "name": "A4",
                "width_mm": 210.0,
                "height_mm": 297.0,
                "media_type": MediaType.SHEET,
                "margin_left_mm": 5.0,
                "margin_right_mm": 5.0,
                "margin_top_mm": 5.0,
                "margin_bottom_mm": 5.0,
                "gap_mm": 0.0,
            },
            "a5": {
                "name": "A5",
                "width_mm": 148.0,
                "height_mm": 210.0,
                "media_type": MediaType.SHEET,
                "margin_left_mm": 5.0,
                "margin_right_mm": 5.0,
                "margin_top_mm": 5.0,
                "margin_bottom_mm": 5.0,
                "gap_mm": 0.0,
            },
            "letter": {
                "name": "Letter",
                "width_mm": 215.9,
                "height_mm": 279.4,
                "media_type": MediaType.SHEET,
                "margin_left_mm": 5.0,
                "margin_right_mm": 5.0,
                "margin_top_mm": 5.0,
                "margin_bottom_mm": 5.0,
                "gap_mm": 0.0,
            },
            "legal": {
                "name": "Legal",
                "width_mm": 215.9,
                "height_mm": 355.6,
                "media_type": MediaType.SHEET,
                "margin_left_mm": 5.0,
                "margin_right_mm": 5.0,
                "margin_top_mm": 5.0,
                "margin_bottom_mm": 5.0,
                "gap_mm": 0.0,
            },
            "4x6in": {
                "name": "4x6in",
                "width_mm": 101.6,
                "height_mm": 152.4,
                "media_type": MediaType.GAP,
                "margin_left_mm": 0.0,
                "margin_right_mm": 0.0,
                "margin_top_mm": 0.0,
                "margin_bottom_mm": 0.0,
                "gap_mm": 3.0,
            },
            "2x1in": {
                "name": "2x1in",
                "width_mm": 50.8,
                "height_mm": 25.4,
                "media_type": MediaType.GAP,
                "margin_left_mm": 0.0,
                "margin_right_mm": 0.0,
                "margin_top_mm": 0.0,
                "margin_bottom_mm": 0.0,
                "gap_mm": 3.0,
            },
            "58x40": {
                "name": "58x40",
                "width_mm": 58.0,
                "height_mm": 40.0,
                "media_type": MediaType.GAP,
                "gap_mm": 3.0,
            },
            "70x100": {
                "name": "70x100",
                "width_mm": 70.0,
                "height_mm": 100.0,
                "media_type": MediaType.GAP,
                "gap_mm": 3.0,
            },
        }
        if key not in presets:
            supported = ", ".join(sorted(presets))
            raise ValueError(f"Unknown media preset {name!r}. Supported: {supported}")
        spec = dict(presets[key])
        return cls(
            dpi=dpi,
            dpmm=dpmm,
            orientation=orientation,
            **spec,  # type: ignore[arg-type]
        )

    def to_pwg_media_keyword(self) -> str:
        """Return the PWG 5101.1 standardized media size keyword for this configuration."""
        key = self.name.strip().lower().replace("-", "_").replace(" ", "_")
        if key in _PRESET_TO_PWG:
            return _PRESET_TO_PWG[key]
        w_str = f"{self.width_mm:g}"
        h_str = f"{self.height_mm:g}"
        safe = re.sub(r"[^a-z0-9-]+", "-", key).strip("-") or "sheet"
        return f"custom_{safe}_{w_str}x{h_str}mm"

    @classmethod
    def from_pwg_media_keyword(
        cls,
        keyword: str,
        *,
        dpi: int = 150,
        orientation: Orientation = Orientation.PORTRAIT,
    ) -> MediaConfig:
        """Parse a PWG 5101.1 media size keyword into a ``MediaConfig``.

        Supports standard keywords (``iso_a4_210x297mm``, ``iso_a5_148x210mm``,
        ``na_letter_8.5x11in``, ``na_legal_8.5x14in``) and ``custom_*_<W>x<H>(mm|in)``.
        """
        norm = keyword.strip().lower()
        if norm in _PWG_STANDARD_MAP:
            return cls.preset(_PWG_STANDARD_MAP[norm], dpi=dpi, orientation=orientation)
        match = _PWG_CUSTOM_RE.match(norm)
        if match:
            w_val = float(match.group(1))
            h_val = float(match.group(2))
            unit = match.group(3).lower()
            if unit == "in":
                w_val *= MM_PER_INCH
                h_val *= MM_PER_INCH
            return cls(
                name=f"custom_{round(w_val)}x{round(h_val)}mm",
                width_mm=round(w_val, 2),
                height_mm=round(h_val, 2),
                dpi=dpi,
                media_type=MediaType.SHEET,
                orientation=orientation,
                margin_left_mm=5.0 if w_val > 25.0 else 0.0,
                margin_right_mm=5.0 if w_val > 25.0 else 0.0,
                margin_top_mm=5.0 if h_val > 25.0 else 0.0,
                margin_bottom_mm=5.0 if h_val > 25.0 else 0.0,
                gap_mm=0.0,
            )
        raise ValueError(f"Unsupported or unrecognized PWG media keyword: {keyword!r}")
