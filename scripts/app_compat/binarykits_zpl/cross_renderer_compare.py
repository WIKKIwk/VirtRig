#!/usr/bin/env python3
"""Cross-renderer diff harness: PillowZplBackend vs BinaryKitsZplBackend.

Renders three synthetic industrial ZPL II labels (50x70 mm ERP product label,
40x30 mm inventory label, 100x150 mm shipping label) at 8 dpmm and 12 dpmm
through both VirtRig's built-in Pillow backend and the optional external
BinaryKits.Zpl (.NET) backend, then independently verifies:

- exact raster pixel dimensions on both outputs,
- 100% barcode payload parity via independent ``zxing-cpp`` decoding
  (Code 128, Code 39, EAN-13, QR Code, Data Matrix),
- a quantified visual report (MAE / diff ratio via
  :func:`virtrig.printing.compare_png_images`, plus decoded-barcode
  bounding-box center deltas). Font-metric deltas between FreeType
  (Pillow) and SkiaSharp (BinaryKits) are expected and reported honestly;
  they are not asserted against a tight threshold.

Usage (rendering itself is offline; --build-helper provisions via NuGet once)::

    python3 scripts/app_compat/binarykits_zpl/cross_renderer_compare.py --build-helper
    python3 scripts/app_compat/binarykits_zpl/cross_renderer_compare.py \
        --report-json /tmp/cross_report.json --out-dir /tmp/cross_pngs

Exit codes: 0 = all comparisons pass, 1 = a comparison failed,
2 = BinaryKits backend unavailable (actionable skip, Pillow side unaffected).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from virtrig.printing import (
    MediaConfig,
    PillowZplBackend,
    compare_png_images,
    decode_barcodes_from_png,
)
from virtrig.printing.models import DecodedBarcode, RenderCompleteness

try:
    from scripts.app_compat.binarykits_zpl.binarykits_backend import BinaryKitsZplBackend
except ModuleNotFoundError:
    from binarykits_backend import BinaryKitsZplBackend  # type: ignore[import-not-found,no-redef]

HELPER_PROJECT = (
    Path(__file__).resolve().parent / "VirtrigBinaryKitsHelper" / "VirtrigBinaryKitsHelper.csproj"
)


@dataclass(frozen=True)
class SyntheticLabel:
    """One synthetic ZPL II label plus its expected independently decoded payloads."""

    name: str
    preset: str
    zpl: bytes
    expected_payloads: dict[str, str]  # payload -> expected zxing format name


def _mm(value_mm: float, dpmm: float) -> int:
    return max(1, round(value_mm * dpmm))


def _font(dpmm: float, height_mm: float) -> str:
    dots = _mm(height_mm, dpmm)
    return f"^A0N,{dots},{dots}"


def build_synthetic_labels(dpmm: float) -> list[SyntheticLabel]:
    """Build the three synthetic industrial labels scaled for ``dpmm`` dots/mm."""

    def m(value_mm: float) -> int:
        return _mm(value_mm, dpmm)

    qr_mag = 3 if dpmm <= 8 else 4
    dm_mag = 4 if dpmm <= 8 else 5

    erp_qr = "VIRTRIG|LOT:BATCH-0419|WT:12.50KG"
    erp = (
        "^XA\n^CI28\n"
        f"^FO{m(2)},{m(2)}^GB{m(46)},{m(66)},{m(0.4)},B,0^FS\n"
        f"^FO{m(4)},{m(4)}{_font(dpmm, 2.6)}^FDERP PRODUCT LABEL^FS\n"
        f"^FO{m(4)},{m(8.5)}{_font(dpmm, 2.0)}^FDSYNTHETIC RESIN 12.5KG^FS\n"
        f"^BY2,2,{m(11)}\n"
        f"^FO{m(4)},{m(13)}^BCN,{m(11)},Y,N,N^FDBATCH-0419^FS\n"
        f"^FO{m(4)},{m(26)}^BQN,2,{qr_mag}^FDMA,{erp_qr}^FS\n"
        f"^FO{m(22)},{m(27)}{_font(dpmm, 2.0)}^FDLOT 0419^FS\n"
        f"^FO{m(22)},{m(31)}{_font(dpmm, 2.0)}^FDQTY 250 PCS^FS\n"
        f"^BY2,2,{m(10)}\n"
        f"^FO{m(4)},{m(48)}^BEN,{m(10)},Y,N^FD5901234123457^FS\n"
        f"^FO{m(4)},{m(62)}{_font(dpmm, 2.0)}^FDMADE IN SYNTH-QA^FS\n"
        "^XZ\n"
    ).encode()

    inventory_dm = "DM-LOT-2026-42"
    inventory = (
        "^XA\n^CI28\n"
        f"^FO{m(3)},{m(2)}{_font(dpmm, 2.4)}^FDINVENTORY^FS\n"
        f"^BY2,2,{m(6)}\n"
        f"^FO{m(3)},{m(6)}^B3N,N,{m(6)},Y,N^FDA14^FS\n"
        f"^BY2,2,{m(6)}\n"
        f"^FO{m(3)},{m(18)}^BEN,{m(6)},Y,N^FD5901234123457^FS\n"
        f"^FO{m(24)},{m(6)}^BXN,{dm_mag},{m(11)}^FD{inventory_dm}^FS\n"
        f"^FO{m(3)},{m(26.5)}{_font(dpmm, 1.8)}^FDWH-07 AISLE 14^FS\n"
        "^XZ\n"
    ).encode()

    shipping_qr = "https://example.invalid/ship/TRK-8842-X"
    shipping_dm = "TRK-8842-X|WMS-07"
    shipping = (
        "^XA\n^CI28\n"
        f"^FO{m(5)},{m(5)}{_font(dpmm, 4.0)}^FDSHIPPING LABEL^FS\n"
        f"^FO{m(5)},{m(12)}{_font(dpmm, 2.4)}^FDWAREHOUSE 07 - DOCK C^FS\n"
        f"^FO{m(5)},{m(16)}{_font(dpmm, 2.4)}^FDRECEIVER: SYNTHETIC QA LAB^FS\n"
        f"^BY2,2,{m(13)}\n"
        f"^FO{m(5)},{m(22)}^BCN,{m(13)},Y,N,N^FDSHIP-2026-8842^FS\n"
        f"^FO{m(5)},{m(38)}^BQN,2,{qr_mag + 1}^FDMA,{shipping_qr}^FS\n"
        f"^FO{m(30)},{m(38)}^BXN,{dm_mag + 1},{m(16)}^FD{shipping_dm}^FS\n"
        f"^FO{m(50)},{m(40)}{_font(dpmm, 2.4)}^FDTRACKING^FS\n"
        f"^FO{m(50)},{m(44)}{_font(dpmm, 2.4)}^FDTRK-8842-X^FS\n"
        f"^BY2,2,{m(11)}\n"
        f"^FO{m(5)},{m(62)}^BEN,{m(11)},Y,N^FD5901234123457^FS\n"
        f"^BY2,2,{m(11)}\n"
        f"^FO{m(5)},{m(78)}^B3N,N,{m(11)},Y,N^FDDOCK-C-07^FS\n"
        f"^FO{m(5)},{m(96)}{_font(dpmm, 2.4)}^FDHANDLE WITH CARE - SYNTHETIC^FS\n"
        "^XZ\n"
    ).encode()

    return [
        SyntheticLabel(
            name="erp_product_50x70",
            preset="50x70",
            zpl=erp,
            expected_payloads={
                "BATCH-0419": "Code128",
                erp_qr: "QRCode",
                "5901234123457": "EAN13",
            },
        ),
        SyntheticLabel(
            name="inventory_40x30",
            preset="40x30",
            zpl=inventory,
            expected_payloads={
                "A14": "Code39",
                "5901234123457": "EAN13",
                inventory_dm: "DataMatrix",
            },
        ),
        SyntheticLabel(
            name="shipping_100x150",
            preset="100x150",
            zpl=shipping,
            expected_payloads={
                "SHIP-2026-8842": "Code128",
                shipping_qr: "QRCode",
                shipping_dm: "DataMatrix",
                "5901234123457": "EAN13",
                "DOCK-C-07": "Code39",
            },
        ),
    ]


@dataclass
class LabelComparison:
    """Quantified comparison outcome for one label at one resolution."""

    name: str
    dpmm: float
    preset: str
    pillow_size: tuple[int, int] | None = None
    binarykits_size: tuple[int, int] | None = None
    dimensions_match: bool = False
    pillow_payloads: list[dict[str, Any]] = field(default_factory=list)
    binarykits_payloads: list[dict[str, Any]] = field(default_factory=list)
    payload_parity: bool = False
    expected_all_present: bool = False
    mean_abs_error: float | None = None
    diff_pixel_ratio: float | None = None
    bbox_center_deltas_px: dict[str, dict[str, float]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "dpmm": self.dpmm,
            "preset": self.preset,
            "pillow_size_px": list(self.pillow_size) if self.pillow_size else None,
            "binarykits_size_px": (list(self.binarykits_size) if self.binarykits_size else None),
            "dimensions_match": self.dimensions_match,
            "pillow_payloads": self.pillow_payloads,
            "binarykits_payloads": self.binarykits_payloads,
            "payload_parity": self.payload_parity,
            "expected_all_present": self.expected_all_present,
            "mean_abs_error": self.mean_abs_error,
            "diff_pixel_ratio": self.diff_pixel_ratio,
            "bbox_center_deltas_px": self.bbox_center_deltas_px,
            "errors": self.errors,
        }


def _payload_dicts(decoded: list[DecodedBarcode]) -> list[dict[str, Any]]:
    return [
        {
            "format": item.format_name,
            "text": item.text,
            "position": list(item.position) if item.position is not None else None,
        }
        for item in decoded
    ]


def _payload_set(payloads: list[dict[str, Any]]) -> set[tuple[str, str]]:
    return {(str(p["format"]), str(p["text"])) for p in payloads}


def _bbox_center_deltas(
    pillow: list[DecodedBarcode], binarykits: list[DecodedBarcode]
) -> dict[str, dict[str, float]]:
    def center(item: DecodedBarcode) -> tuple[float, float] | None:
        if item.position is None:
            return None
        left, top, right, bottom = item.position
        return ((left + right) / 2.0, (top + bottom) / 2.0)

    bk_by_text = {item.text: item for item in binarykits}
    deltas: dict[str, dict[str, float]] = {}
    for item in pillow:
        match = bk_by_text.get(item.text)
        p_center, b_center = center(item), center(match) if match else None
        if p_center is not None and b_center is not None:
            deltas[item.text] = {
                "dx_px": round(b_center[0] - p_center[0], 2),
                "dy_px": round(b_center[1] - p_center[1], 2),
            }
    return deltas


def compare_label(
    label: SyntheticLabel,
    dpmm: float,
    *,
    pillow_backend: PillowZplBackend | None = None,
    binarykits_backend: BinaryKitsZplBackend | None = None,
    out_dir: Path | None = None,
) -> LabelComparison:
    """Render one label through both backends and quantify the differences."""
    result = LabelComparison(name=label.name, dpmm=dpmm, preset=label.preset)
    media = MediaConfig.preset(label.preset, dpmm=dpmm)
    pillow_backend = pillow_backend or PillowZplBackend()
    binarykits_backend = binarykits_backend or BinaryKitsZplBackend()

    pillow_pages, pillow_diags, pillow_comp, _ = pillow_backend.render(label.zpl, media)
    if not pillow_pages:
        result.errors.append(
            "PillowZplBackend produced no pages: " + "; ".join(d.message for d in pillow_diags)
        )
        return result
    pillow_page = pillow_pages[0]
    result.pillow_size = (pillow_page.width_px, pillow_page.height_px)
    pillow_decoded = decode_barcodes_from_png(pillow_page.png_bytes)
    result.pillow_payloads = _payload_dicts(pillow_decoded)
    if pillow_comp != RenderCompleteness.COMPLETE:
        result.errors.append(f"Pillow completeness is {pillow_comp.value}, expected complete")

    bk_pages, bk_diags, bk_comp, _ = binarykits_backend.render(label.zpl, media)
    if not bk_pages:
        result.errors.append(
            "BinaryKitsZplBackend produced no pages: " + "; ".join(d.message for d in bk_diags)
        )
        return result
    bk_page = bk_pages[0]
    result.binarykits_size = (bk_page.width_px, bk_page.height_px)
    if bk_comp not in (RenderCompleteness.COMPLETE, RenderCompleteness.PARTIAL):
        result.errors.append(f"BinaryKits completeness is {bk_comp.value}")

    result.dimensions_match = result.pillow_size == result.binarykits_size

    bk_decoded = decode_barcodes_from_png(bk_page.png_bytes)
    result.binarykits_payloads = _payload_dicts(bk_decoded)
    result.payload_parity = _payload_set(result.pillow_payloads) == _payload_set(
        result.binarykits_payloads
    )
    expected = {(fmt, text) for text, fmt in label.expected_payloads.items()}
    result.expected_all_present = expected <= _payload_set(result.pillow_payloads) and (
        expected <= _payload_set(result.binarykits_payloads)
    )
    result.bbox_center_deltas_px = _bbox_center_deltas(pillow_decoded, bk_decoded)

    if result.dimensions_match:
        diff = compare_png_images(bk_page.png_bytes, pillow_page.png_bytes)
        result.mean_abs_error = diff.mean_abs_error
        result.diff_pixel_ratio = diff.diff_pixel_ratio

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        tag = f"{label.name}_{int(dpmm)}dpmm"
        (out_dir / f"{tag}.pillow.png").write_bytes(pillow_page.png_bytes)
        (out_dir / f"{tag}.binarykits.png").write_bytes(bk_page.png_bytes)
    return result


def compare_all(
    dpmm_values: list[float],
    *,
    binarykits_backend: BinaryKitsZplBackend | None = None,
    out_dir: Path | None = None,
) -> list[LabelComparison]:
    """Run the full 3-label comparison at every requested resolution."""
    backend = binarykits_backend or BinaryKitsZplBackend()
    results: list[LabelComparison] = []
    for dpmm in dpmm_values:
        for label in build_synthetic_labels(dpmm):
            results.append(compare_label(label, dpmm, binarykits_backend=backend, out_dir=out_dir))
    return results


def build_helper(dotnet: str = "dotnet") -> int:
    """Provision (NuGet restore + Release build) the pinned .NET helper.

    This provisioning step may use the network once; rendering never does.
    """
    proc = subprocess.run(
        [dotnet, "build", "-c", "Release", str(HELPER_PROJECT)],
        shell=False,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    sys.stdout.write(proc.stdout[-4000:])
    sys.stderr.write(proc.stderr[-4000:])
    return proc.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare PillowZplBackend vs BinaryKitsZplBackend (offline)."
    )
    parser.add_argument(
        "--dpmm",
        default="8,12",
        help="Comma-separated dots-per-mm resolutions (default: 8,12).",
    )
    parser.add_argument("--helper", default=None, help="Path to built helper .dll/.csproj.")
    parser.add_argument("--out-dir", type=Path, default=None, help="Export PNGs here.")
    parser.add_argument("--report-json", type=Path, default=None, help="Write JSON report.")
    parser.add_argument(
        "--build-helper",
        action="store_true",
        help="dotnet build the pinned helper first (NuGet restore may use network).",
    )
    args = parser.parse_args(argv)

    if args.build_helper:
        rc = build_helper()
        if rc != 0:
            print("ERROR: helper build failed; see dotnet output above.", file=sys.stderr)
            return 2

    backend = BinaryKitsZplBackend(helper_path=args.helper)
    reason = backend.unavailable_reason()
    if reason is not None:
        print(f"SKIPPED: BinaryKits backend unavailable. {reason}", file=sys.stderr)
        print(
            "Provision with: python3 "
            "scripts/app_compat/binarykits_zpl/cross_renderer_compare.py --build-helper",
            file=sys.stderr,
        )
        return 2

    try:
        dpmm_values = [float(part) for part in str(args.dpmm).split(",") if part.strip()]
    except ValueError:
        parser.error("--dpmm must be a comma-separated list of numbers")
    if not dpmm_values:
        parser.error("--dpmm must name at least one resolution")

    results = compare_all(dpmm_values, binarykits_backend=backend, out_dir=args.out_dir)
    all_ok = True
    for res in results:
        ok = (
            res.dimensions_match
            and res.payload_parity
            and res.expected_all_present
            and not res.errors
        )
        all_ok = all_ok and ok
        status = "OK " if ok else "FAIL"
        print(
            f"[{status}] {res.name} @ {res.dpmm:g} dpmm "
            f"pillow={res.pillow_size} binarykits={res.binarykits_size} "
            f"mae={res.mean_abs_error} diff_ratio={res.diff_pixel_ratio} "
            f"payloads pillow={len(res.pillow_payloads)} "
            f"binarykits={len(res.binarykits_payloads)} parity={res.payload_parity} "
            f"expected={res.expected_all_present}"
        )
        for error in res.errors:
            print(f"       error: {error}")
    print(
        "Note: non-zero MAE / bounding-box deltas are expected from FreeType "
        "(Pillow) vs SkiaSharp (BinaryKits) font metrics; dimensions and "
        "barcode payload parity are the asserted invariants."
    )

    if args.report_json is not None:
        report = {
            "labels": [r.to_dict() for r in results],
            "all_passed": all_ok,
        }
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
