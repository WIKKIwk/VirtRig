"""Automated print testing assertions, barcode verification, and golden-image comparison."""

from __future__ import annotations

import time
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from virtrig.printing.barcodes import decode_barcodes_from_png
from virtrig.printing.models import DecodedBarcode, PrintJob, RenderCompleteness
from virtrig.printing.store import PrintJobStore


@dataclass(frozen=True)
class VisualDiffResult:
    """Quantitative pixel comparison between an actual rendered page and a golden image."""

    matches: bool
    mean_abs_error: float
    diff_pixel_ratio: float
    actual_size: tuple[int, int]
    expected_size: tuple[int, int]


def compare_png_images(
    actual_png: bytes,
    expected_png: bytes,
    *,
    max_mae: float = 2.0,
    max_diff_ratio: float = 0.02,
) -> VisualDiffResult:
    """Compare two rendered PNG images deterministically using MAE and differing pixel ratio."""
    try:
        from PIL import Image, ImageChops
    except ImportError as exc:  # pragma: no cover - optional dependency guard
        raise ImportError(
            "Pillow is required for PNG visual comparison. "
            'Install optional extras: pip install "virtrig[printing]" or "virtrig[printing-ipp]".'
        ) from exc

    with (
        Image.open(BytesIO(actual_png), formats=["PNG"]) as a_raw,
        Image.open(BytesIO(expected_png), formats=["PNG"]) as e_raw,
    ):
        actual = a_raw.convert("L")
        expected = e_raw.convert("L")
        try:
            if actual.size != expected.size:
                return VisualDiffResult(
                    matches=False,
                    mean_abs_error=255.0,
                    diff_pixel_ratio=1.0,
                    actual_size=actual.size,
                    expected_size=expected.size,
                )

            diff = ImageChops.difference(actual, expected)
            try:
                hist = diff.histogram()
            finally:
                diff.close()
            total_px = actual.width * actual.height
            weighted_sum = sum(level * count for level, count in enumerate(hist))
            mae = weighted_sum / max(1, total_px)
            non_zero = total_px - hist[0]
            diff_ratio = non_zero / max(1, total_px)
            return VisualDiffResult(
                matches=(mae <= max_mae and diff_ratio <= max_diff_ratio),
                mean_abs_error=round(mae, 4),
                diff_pixel_ratio=round(diff_ratio, 6),
                actual_size=actual.size,
                expected_size=expected.size,
            )
        finally:
            actual.close()
            expected.close()


class PrintAssertions:
    """High-level test assertion facade for verifying virtual printer output in pytest suites."""

    def __init__(self, store: PrintJobStore, *, device_id: str | None = None) -> None:
        self.store = store
        self.device_id = device_id

    def wait_for_jobs(self, expected_count: int, *, timeout: float = 5.0) -> list[PrintJob]:
        """Poll until at least ``expected_count`` jobs have been captured, or raise TimeoutError."""
        deadline = time.monotonic() + timeout
        while True:
            jobs = self.store.list_jobs(device_id=self.device_id)
            if len(jobs) >= expected_count:
                return jobs
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Timed out after {timeout:.1f}s waiting for {expected_count} print job(s); "
                    f"received {len(jobs)}."
                )
            time.sleep(0.05)

    def assert_job_count(self, expected: int) -> list[PrintJob]:
        jobs = self.store.list_jobs(device_id=self.device_id)
        assert len(jobs) == expected, f"Expected {expected} print job(s), got {len(jobs)}"
        return jobs

    @staticmethod
    def assert_complete(job: PrintJob) -> None:
        assert job.completeness == RenderCompleteness.COMPLETE, (
            f"Expected COMPLETE render, got {job.completeness.value}; "
            f"diagnostics={[d.to_dict() for d in job.diagnostics]}"
        )

    @staticmethod
    def assert_no_clipping(job: PrintJob) -> None:
        assert not job.has_clipping, (
            f"Unexpected clipped content in job {job.job_id}: "
            f"{[d.message for d in job.diagnostics if d.code == 'CONTENT_CLIPPED']}"
        )

    @staticmethod
    def assert_dimensions(
        job: PrintJob,
        *,
        expected_width_px: int | None = None,
        expected_height_px: int | None = None,
        expected_dpi: int | None = None,
        page_index: int = 0,
        tolerance_px: int = 1,
    ) -> None:
        assert 0 <= page_index < len(job.pages), f"Page index {page_index} out of range"
        page = job.pages[page_index]
        if expected_width_px is not None:
            assert abs(page.width_px - expected_width_px) <= tolerance_px, (
                f"Width mismatch: actual={page.width_px}px expected={expected_width_px}px"
            )
        if expected_height_px is not None:
            assert abs(page.height_px - expected_height_px) <= tolerance_px, (
                f"Height mismatch: actual={page.height_px}px expected={expected_height_px}px"
            )
        if expected_dpi is not None:
            assert page.dpi == expected_dpi, (
                f"DPI mismatch: actual={page.dpi} expected={expected_dpi}"
            )

    @staticmethod
    def assert_text_present(job: PrintJob, *substrings: str, page_index: int = 0) -> None:
        page = job.pages[page_index]
        joined = "\n".join(page.extracted_texts)
        for needle in substrings:
            assert needle in joined, (
                f"Expected text {needle!r} not found in rendered job texts: {page.extracted_texts}"
            )

    @staticmethod
    def decode_barcodes(job: PrintJob, *, page_index: int = 0) -> list[DecodedBarcode]:
        page = job.pages[page_index]
        return decode_barcodes_from_png(page.png_bytes)

    @staticmethod
    def assert_barcode_decoded(
        job: PrintJob,
        expected_text: str,
        *,
        expected_format: str | None = None,
        page_index: int = 0,
    ) -> DecodedBarcode:
        decoded = PrintAssertions.decode_barcodes(job, page_index=page_index)
        for item in decoded:
            text_ok = item.text == expected_text or (
                expected_format
                and expected_format.lower() == "upca"
                and item.text.lstrip("0") == expected_text.lstrip("0")
            )
            fmt_ok = expected_format is None or (
                item.format_name.lower() == expected_format.lower()
                or (
                    expected_format.lower() == "upca"
                    and item.format_name.lower() in ("upca", "ean13")
                )
            )
            if text_ok and fmt_ok:
                return item
        raise AssertionError(
            f"Expected barcode ({expected_format or 'any'}: {expected_text!r}) not decoded "
            f"from page {page_index}. Decoded: {decoded}"
        )

    @staticmethod
    def assert_golden_image(
        job: PrintJob,
        golden_path: str | Path,
        *,
        page_index: int = 0,
        max_mae: float = 2.5,
        max_diff_ratio: float = 0.03,
        update_golden: bool = False,
    ) -> VisualDiffResult:
        page = job.pages[page_index]
        path = Path(golden_path)
        if update_golden or not path.exists():
            if not update_golden:
                raise FileNotFoundError(
                    f"Golden reference image missing: {path}. Pass update_golden=True to generate."
                )
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(page.png_bytes)
            return VisualDiffResult(
                matches=True,
                mean_abs_error=0.0,
                diff_pixel_ratio=0.0,
                actual_size=(page.width_px, page.height_px),
                expected_size=(page.width_px, page.height_px),
            )

        diff = compare_png_images(
            page.png_bytes,
            path.read_bytes(),
            max_mae=max_mae,
            max_diff_ratio=max_diff_ratio,
        )
        assert diff.matches, (
            f"Visual regression mismatch against {path.name}: "
            f"MAE={diff.mean_abs_error} (limit {max_mae}), "
            f"diff_ratio={diff.diff_pixel_ratio} (limit {max_diff_ratio}), "
            f"size={diff.actual_size} vs {diff.expected_size}"
        )
        return diff
