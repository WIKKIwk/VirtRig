"""Comprehensive tests for VirtRig Virtual Printing Lab (optional ``virtrig[printing]``).

Covers:
    - Physical media presets (30x20, 40x30, 50x70, 100x150, 58mm, 80mm, A4, A5, custom),
      203/300/600 DPI & native dpmm math, portrait/landscape orientation, black-mark media.
    - ZPL II rendering (text, alignment, rotation, boxes/circles, ^GF bitmaps, ^FR invert,
      UTF-8 Unicode, multi-label, ^PQ copies, PNG/PDF/SVG export, clipping detection,
      unsupported-command partial diagnostics, security-blocked commands).
    - Independent ``zxing-cpp`` decoding of all 6 barcode symbologies (Code 128, Code 39,
      EAN-13, UPC-A, QR Code, Data Matrix).
    - Epson ESC/POS rendering (58mm/80mm continuous rolls, styles, inverted banners, GS v 0
      raster bitmaps, 1D barcodes, QR codes, GS V cuts, DLE EOT real-time status queries).
    - Real loopback TCP & POSIX PTY printing, fragmented writes, stateful printer faults
      (media_out, cover_open, paper_jam, paused, ribbon_out, mark_sensor_error, buffer_full),
      interrupted jobs, connection_refused outage & recovery.
    - Read-only loopback-only local PrintJobInspectorServer.
    - Security bounds (max_job_bytes, max_pixels, max_copies_per_job, bounded FIFO store,
      path traversal protection).
    - Synthetic ERP 50x70 mm label & 80 mm POS receipt demos + golden-image regression.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PIL")
pytest.importorskip("zxingcpp")

from examples.printing.erp_label_demo import (
    build_erp_product_label_zpl,
)
from examples.printing.erp_label_demo import (
    run_demo as run_erp_demo,
)
from examples.printing.pos_receipt_demo import (
    build_retail_receipt_escpos,
)
from examples.printing.pos_receipt_demo import (
    run_demo as run_pos_demo,
)

from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, TransportConfig
from virtrig.printing import (
    MediaConfig,
    MediaType,
    Orientation,
    PillowEscPosBackend,
    PillowZplBackend,
    PrintAssertions,
    PrinterStatus,
    PrintJobInspectorServer,
    PrintJobStore,
    RenderCompleteness,
    SecurityLimits,
    compare_png_images,
    decode_barcodes_from_png,
    get_printer_store,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DIR = REPO_ROOT / "docs" / "portal" / "assets" / "printing"
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class TestMediaConfiguration:
    @pytest.mark.parametrize(
        ("preset", "dpi", "expected_w", "expected_h"),
        [
            ("30x20", 203, 240, 160),
            ("40x30", 203, 320, 240),
            ("50x70", 203, 400, 559),
            ("50x70", 300, 591, 827),
            ("50x70", 600, 1181, 1654),
            ("100x150", 203, 799, 1199),
            ("100x150", 300, 1181, 1772),
            ("receipt_58mm", 203, 464, 959),
            ("receipt_80mm", 203, 639, 1199),
            ("a4", 203, 1678, 2374),
            ("a5", 203, 1183, 1678),
        ],
    )
    def test_standard_presets_and_dpi_math(
        self,
        preset: str,
        dpi: int,
        expected_w: int,
        expected_h: int,
    ) -> None:
        m = MediaConfig.preset(preset, dpi=dpi)
        assert m.width_dots == expected_w
        assert m.height_dots == expected_h
        assert m.effective_dpi == dpi

    def test_dpmm_landscape_black_mark_and_custom(self) -> None:
        m = MediaConfig(
            name="custom-black-mark",
            width_mm=60.0,
            height_mm=40.0,
            dpmm=8.0,
            media_type=MediaType.BLACK_MARK,
            black_mark_mm=4.0,
            orientation=Orientation.LANDSCAPE,
            margin_left_mm=2.0,
            margin_right_mm=2.0,
        )
        # Landscape swaps effective width & height
        assert m.width_dots == 320
        assert m.height_dots == 480
        assert m.printable_width_dots == 288

    @pytest.mark.parametrize(
        ("preset", "dpmm", "expected_w", "expected_h"),
        [
            ("4x6in", 8.0, 813, 1219),
            ("4x6in", 12.0, 1219, 1829),
            ("2x1in", 8.0, 406, 203),
            ("2x1in", 12.0, 610, 305),
            ("58x40", 8.0, 464, 320),
            ("58x40", 12.0, 696, 480),
            ("70x100", 8.0, 560, 800),
            ("70x100", 12.0, 840, 1200),
        ],
    )
    def test_new_presets_dpmm(
        self,
        preset: str,
        dpmm: float,
        expected_w: int,
        expected_h: int,
    ) -> None:
        m = MediaConfig.preset(preset, dpmm=dpmm)
        assert m.width_dots == expected_w
        assert m.height_dots == expected_h

    def test_new_presets_are_gap_labels(self) -> None:
        # The four issue-#30 label presets are die-cut gap labels (3 mm gap),
        # matching the sheet/gap column in the portal media table.
        for name in ("4x6in", "2x1in", "58x40", "70x100"):
            media = MediaConfig.preset(name, dpmm=8.0)
            assert media.media_type == MediaType.GAP
            assert media.gap_mm == 3.0

    def test_invalid_media_rejected(self) -> None:
        with pytest.raises(ValueError, match="black_mark_mm"):
            MediaConfig(width_mm=50.0, height_mm=50.0, media_type=MediaType.BLACK_MARK)
        with pytest.raises(ValueError, match="Horizontal margins"):
            MediaConfig(width_mm=20.0, height_mm=20.0, margin_left_mm=12.0, margin_right_mm=10.0)

    @pytest.mark.parametrize(
        ("preset", "dpi", "expected_w", "expected_h"),
        [
            ("4x6in", 203, 812, 1218),
            ("4x6in", 300, 1200, 1800),
            ("4x6in", 600, 2400, 3600),
            ("2x1in", 203, 406, 203),
            ("2x1in", 300, 600, 300),
            ("2x1in", 600, 1200, 600),
            ("58x40", 203, 464, 320),
            ("58x40", 300, 685, 472),
            ("58x40", 600, 1370, 945),
            ("70x100", 203, 559, 799),
            ("70x100", 300, 827, 1181),
            ("70x100", 600, 1654, 2362),
        ],
    )
    def test_new_presets_and_dpi_math(
        self,
        preset: str,
        dpi: int,
        expected_w: int,
        expected_h: int,
    ) -> None:
        m = MediaConfig.preset(preset, dpi=dpi)
        assert m.width_dots == expected_w
        assert m.height_dots == expected_h
        assert m.effective_dpi == dpi


class TestZplRenderingAndBarcodes:
    def test_zpl_all_six_barcode_symbologies_independently_decoded(self) -> None:
        media = MediaConfig.preset("100x150", dpi=203)
        zpl = (
            b"^XA\n"
            b"^CI28\n"
            b"^BY2,2,64\n"
            b"^FO30,20^BCN,64,Y,N,N^FDBATCH-2026-0042^FS\n"
            b"^FO30,130^B3N,N,64,Y,N^FDVIRTRIG01^FS\n"
            b"^FO30,240^BEN,64,Y,N^FD5901234123457^FS\n"
            b"^FO30,350^BUN,64,Y,N^FD012345678905^FS\n"
            b"^FO30,470^BQN,2,5^FDMA,https://wikkiwk.github.io/VirtRig/^FS\n"
            b"^FO320,470^BXN,6,200^FDDM-LOT-2026-42^FS\n"
            b"^XZ\n"
        )
        backend = PillowZplBackend()
        pages, diags, comp, copies = backend.render(zpl, media, include_pdf=True, include_svg=True)
        assert comp == RenderCompleteness.COMPLETE
        assert copies == 1
        assert len(pages) == 1
        page = pages[0]
        assert not page.clipped
        assert page.width_px == 799
        assert page.height_px == 1199
        assert page.pdf_bytes is not None and page.pdf_bytes.startswith(b"%PDF")
        assert page.svg_text is not None and "<svg" in page.svg_text

        decoded = decode_barcodes_from_png(page.png_bytes)
        by_text = {d.text: d.format_name for d in decoded}
        assert by_text.get("BATCH-2026-0042") == "Code128"
        assert by_text.get("VIRTRIG01") == "Code39"
        assert by_text.get("5901234123457") == "EAN13"
        assert any(t.lstrip("0") == "12345678905" for t in by_text)
        assert by_text.get("https://wikkiwk.github.io/VirtRig/") == "QRCode"
        assert by_text.get("DM-LOT-2026-42") == "DataMatrix"
        _ = diags

    def test_zpl_graphics_bitmap_invert_rotation_unicode_and_multi_label(self) -> None:
        media = MediaConfig.preset("50x70", dpi=203)
        # 8x4 checkerboard monochrome bitmap (^GFA,4,4,1,AA55AA55)
        zpl = (
            "^XA\n"
            "^CI28\n"
            "^FO10,10^GB380,44,44^FS\n"
            "^FO20,22^FR^A0N,16,16^FDHeader O'zbekiston 24.5°C^FS\n"
            "^FO20,70^FB360,2,2,C^A0N,18,18^FDCentered Block Text^FS\n"
            "^FO300,130^A0R,20,20^FDROT90^FS\n"
            "^FO20,130^GC40,3,B^FS\n"
            "^FO80,130^GFA,4,4,1,AA55AA55^FS\n"
            "^PQ3\n"
            "^XZ\n"
            "^XA\n"
            "^FO20,20^A0N,24,24^FDLabel Two^FS\n"
            "^XZ\n"
        ).encode()
        pages, diags, comp, copies = PillowZplBackend().render(zpl, media)
        assert comp == RenderCompleteness.COMPLETE
        assert copies == 3
        assert len(pages) == 2
        assert "Header O'zbekiston 24.5°C" in pages[0].extracted_texts
        assert "Label Two" in pages[1].extracted_texts
        assert not diags

    def test_zpl_clipping_unsupported_and_security_diagnostics(self) -> None:
        media = MediaConfig.preset("30x20", dpi=203)
        zpl = (
            b"^XA\n"
            b"^ZZ123\n"  # Unsupported command -> PARTIAL
            b"^DFR:EVIL.ZPL\n"  # Security-blocked stored format
            b"^FO220,140^A0N,36,36^FDCLIPPED_TEXT_BEYOND_RIGHT_EDGE^FS\n"
            b"^XZ\n"
        )
        pages, diags, comp, _ = PillowZplBackend().render(zpl, media)
        assert comp == RenderCompleteness.PARTIAL
        assert len(pages) == 1
        assert pages[0].clipped is True
        codes = {d.code for d in diags}
        assert "UNSUPPORTED_COMMAND" in codes
        assert "SECURITY_BLOCKED_COMMAND" in codes
        assert "CONTENT_CLIPPED" in codes

    def test_zpl_security_limits_enforced(self) -> None:
        media = MediaConfig.preset("50x70", dpi=203)
        limits = SecurityLimits(max_job_bytes=2048, max_pixels=50_000, max_copies_per_job=5)

        # Oversized raster bomb via ^LL99999
        pages, diags, comp, _ = PillowZplBackend().render(
            b"^XA^PW2000^LL20000^FO10,10^A0N,20,20^FDBIG^FS^XZ",
            media,
            limits=limits,
        )
        assert comp == RenderCompleteness.FAILED
        assert pages == []
        assert any(d.code == "RASTER_TOO_LARGE" for d in diags)

        # Copy count amplification clamped cleanly
        small_media = MediaConfig.preset("30x20", dpi=203)
        pages2, diags2, _, copies2 = PillowZplBackend().render(
            b"^XA^FO10,10^A0N,18,18^FDCLAMP^FS^PQ9999^XZ",
            small_media,
            limits=limits,
        )
        assert len(pages2) == 1
        assert copies2 == 5
        assert any(d.code == "COPIES_CLAMPED" for d in diags2)

    @staticmethod
    def _zpl_image(raw: bytes, *, svg: bool = False) -> tuple[Any, Any, list[Any]]:
        from io import BytesIO

        from PIL import Image

        pages, diags, comp, _ = PillowZplBackend().render(
            raw,
            MediaConfig.preset("50x70", dpmm=8),
            include_svg=svg,
        )
        assert comp == RenderCompleteness.COMPLETE
        assert len(pages) == 1
        image = Image.open(BytesIO(pages[0].png_bytes))
        image.load()
        return image.convert("L"), pages[0], list(diags)

    @staticmethod
    def _ink_at(image: Any, x: int, y: int) -> bool:
        return bool(image.getpixel((x, y)) < 128)

    def test_zpl_graphic_ellipse_native_pitch_geometry(self) -> None:
        # Zebra ^GE<w>,<h>,<t>,<c>: 100x50 ellipse whose top-left is ^FO20,30.
        from PIL import ImageOps

        image, page, _diags = self._zpl_image(b"^XA^FO20,30^GE100,50,3,B^FS^XZ")
        assert page.width_px == 400
        assert page.height_px == 560
        assert ImageOps.invert(image).getbbox() == (20, 30, 120, 80)
        assert self._ink_at(image, 70, 30)  # top of outline
        assert self._ink_at(image, 20, 55)  # left of outline
        assert not self._ink_at(image, 70, 55)  # hollow interior

    def test_zpl_graphic_diagonal_opposite_slopes(self) -> None:
        from PIL import ImageOps

        img_r, page_r, _ = self._zpl_image(b"^XA^FO20,30^GD100,50,3,B,R^FS^XZ")
        img_l, page_l, _ = self._zpl_image(b"^XA^FO20,30^GD100,50,3,B,L^FS^XZ")
        assert ImageOps.invert(img_r).getbbox() == (20, 30, 120, 80)
        assert ImageOps.invert(img_l).getbbox() == (20, 30, 120, 80)
        # R ("/", bottom-left->top-right): ink top-right, empty top-left.
        assert self._ink_at(img_r, 110, 35)
        assert not self._ink_at(img_r, 30, 35)
        # L ("\", top-left->bottom-right): the exact opposite.
        assert self._ink_at(img_l, 30, 35)
        assert not self._ink_at(img_l, 110, 35)
        assert page_r.png_bytes != page_l.png_bytes
        # Omitting <o> defaults to R.
        _img_d, page_d, _ = self._zpl_image(b"^XA^FO20,30^GD100,50,3,B^FS^XZ")
        assert page_d.png_bytes == page_r.png_bytes

    def test_zpl_graphics_clipped_visible_portion_survives(self) -> None:
        from PIL import ImageOps

        for field in (b"^GE100,50,3,B", b"^GD100,50,3,B,R"):
            image, page, diags = self._zpl_image(b"^XA^FO340,30" + field + b"^FS^XZ")
            bbox = ImageOps.invert(image).getbbox()
            assert bbox is not None and bbox[0] == 340 and bbox[2] == 400
            assert page.clipped is True
            assert any(d.code == "CONTENT_CLIPPED" for d in diags)

    def test_zpl_white_graphics_erase_black_ink(self) -> None:
        black_box = b"^XA^FO0,0^GB300,300,150,B^FS"
        base, _page, _ = self._zpl_image(black_box + b"^XZ")
        assert self._ink_at(base, 70, 30)
        img_ge, _p, _ = self._zpl_image(black_box + b"^FO20,30^GE100,50,3,W^FS^XZ")
        assert not self._ink_at(img_ge, 70, 30)  # white ellipse erased the outline path
        assert self._ink_at(img_ge, 70, 60)  # surrounding black box untouched
        img_gd, _p2, _ = self._zpl_image(black_box + b"^FO20,30^GD100,50,3,W,L^FS^XZ")
        assert not self._ink_at(img_gd, 30, 35)  # white "\" diagonal erased
        assert self._ink_at(img_gd, 110, 35)  # off-diagonal black remains

    def test_zpl_graphics_svg_shapes_translated_and_clipped(self) -> None:
        _img, page_ge, _ = self._zpl_image(b"^XA^FO20,30^GE100,50,3,B^FS^XZ", svg=True)
        svg = page_ge.svg_text or ""
        assert "<ellipse" in svg and "<oval" not in svg
        assert 'cx="70.0"' in svg and 'cy="55.0"' in svg
        assert 'rx="48.5"' in svg and 'ry="23.5"' in svg
        assert 'stroke="black"' in svg and 'stroke-width="3"' in svg
        assert "clip-path" in svg

        _img2, page_r, _ = self._zpl_image(b"^XA^FO20,30^GD100,50,3,B,R^FS^XZ", svg=True)
        assert '<line x1="20" y1="79" x2="119" y2="30"' in (page_r.svg_text or "")
        _img3, page_l, _ = self._zpl_image(b"^XA^FO20,30^GD100,50,3,B,L^FS^XZ", svg=True)
        assert '<line x1="20" y1="30" x2="119" y2="79"' in (page_l.svg_text or "")

    def test_zpl_field_orientation_default_and_explicit_override(self) -> None:
        from PIL import ImageOps

        media = MediaConfig.preset("50x70", dpmm=8)

        def render(raw: bytes) -> tuple[Any, bytes]:
            pages, _d, comp, _c = PillowZplBackend().render(raw, media)
            assert comp == RenderCompleteness.COMPLETE
            from io import BytesIO

            from PIL import Image

            im = Image.open(BytesIO(pages[0].png_bytes))
            im.load()
            return ImageOps.invert(im.convert("L")).getbbox(), pages[0].png_bytes

        bbox_n, png_n = render(b"^XA^FWN^FO130,140^A0,24,24^FDSAMPLE^FS^XZ")
        bbox_r, png_r = render(b"^XA^FWR^FO130,140^A0,24,24^FDSAMPLE^FS^XZ")
        assert bbox_n != bbox_r
        assert png_n != png_r
        # Rotated text is tall/narrow instead of wide/short.
        assert (bbox_r[2] - bbox_r[0]) < (bbox_n[2] - bbox_n[0])
        assert (bbox_r[3] - bbox_r[1]) > (bbox_n[3] - bbox_n[1])
        # Explicit ^A0N overrides ^FWR and matches ^FWN + bare ^A0 exactly.
        _bbox_o, png_o = render(b"^XA^FWR^FO130,140^A0N,24,24^FDSAMPLE^FS^XZ")
        assert png_o == png_n

    @pytest.mark.parametrize(
        "field",
        [
            b"^FO10,10^GD10,20,1,B,R^FS",
            b"^FO10,10^GD10,20,100,80,1,B^FS",
            b"^FO10,10^GE10,20,1,B^FS",
            b"^FO10,10^GE50,60,60,30,2,B^FS",
        ],
    )
    def test_zpl_graphics_element_limit_first_excess(self, field: bytes) -> None:
        from virtrig.printing.zpl_parser import parse_zpl

        limits = SecurityLimits(max_elements_per_page=10)
        raw = b"^XA" + field * 12 + b"^XZ"
        parsed = parse_zpl(raw, limits=limits)
        assert len(parsed.labels) == 1
        assert len(parsed.labels[0].elements) == 10
        assert any(d.code == "ELEMENT_LIMIT_EXCEEDED" for d in parsed.diagnostics)
        pages, _diags, _comp, _c = PillowZplBackend().render(
            raw, MediaConfig.preset("50x70", dpmm=8), limits=limits
        )
        assert len(pages) == 1
        assert len(pages[0].element_boxes) == 10

    def test_zpl_graphics_max_pixels_no_oversized_intermediate(self) -> None:
        from PIL import Image as PilImage

        recorded: list[Any] = []
        original_new = PilImage.new

        def counting_new(*args: Any, **kwargs: Any) -> Any:
            if len(args) > 1:
                recorded.append(args[1])
            return original_new(*args, **kwargs)

        limits = SecurityLimits(max_pixels=10_000)
        media = MediaConfig.preset("50x70", dpmm=8)
        try:
            PilImage.new = counting_new
            for raw in (
                b"^XA^PW80^LL80^GD0,0,120,120,1,B^FS^XZ",
                b"^XA^PW80^LL80^FO0,0^GD120,120,1,B,R^FS^XZ",
                b"^XA^PW80^LL80^FO0,0^GE120,120,1,B^FS^XZ",
            ):
                recorded.clear()
                _pages, diags, _comp, _c = PillowZplBackend().render(raw, media, limits=limits)
                assert (120, 120) not in recorded
                assert any(d.code == "RASTER_TOO_LARGE" for d in diags)
        finally:
            PilImage.new = original_new


class TestEscPosRenderingAndStatus:
    def test_escpos_58mm_and_80mm_receipt_with_bitmap_barcode_qr(self) -> None:
        # 16x4 monochrome GS v 0 raster logo
        raster_logo = b"\x1dv0\x00\x02\x00\x04\x00" + (b"\xff\x00" * 4)
        payload = raster_logo + build_retail_receipt_escpos(receipt_no="REC-58-001")

        for preset, expected_w in (("receipt_58mm", 464), ("receipt_80mm", 639)):
            media = MediaConfig.preset(preset, dpi=203)
            pages, diags, comp, _ = PillowEscPosBackend().render(payload, media, include_pdf=True)
            assert comp == RenderCompleteness.COMPLETE
            assert len(pages) == 1
            page = pages[0]
            assert page.width_px == expected_w
            assert page.cut_performed is True
            assert page.pdf_bytes is not None and page.pdf_bytes.startswith(b"%PDF")
            decoded = decode_barcodes_from_png(page.png_bytes)
            texts = {d.text for d in decoded}
            assert "REC-58-001" in texts
            assert "https://example.invalid/receipt/POS-2026-00842" in texts
            _ = diags

    def test_escpos_unsupported_sequence_marks_partial(self) -> None:
        media = MediaConfig.preset("receipt_80mm", dpi=203)
        payload = b"\x1b@\x1b\x99Hello Receipt\n\x1dV\x00"
        pages, diags, comp, _ = PillowEscPosBackend().render(payload, media)
        assert comp == RenderCompleteness.PARTIAL
        assert len(pages) == 1
        assert any(d.code == "UNSUPPORTED_COMMAND" for d in diags)

    @staticmethod
    def _escpos_image(raw: bytes) -> tuple[Any, Any, list[Any], str]:
        from io import BytesIO

        from PIL import Image

        pages, diags, comp, _c = PillowEscPosBackend().render(
            raw, MediaConfig.preset("receipt_58mm", dpmm=8)
        )
        assert len(pages) == 1
        image = Image.open(BytesIO(pages[0].png_bytes))
        image.load()
        return image.convert("L"), pages[0], list(diags), comp.value

    def test_escpos_esc_star_mode0_one_column(self) -> None:
        # Epson ESC * m nL nH d...: mode 0, 1 column, data 0x80 (MSB = top dot).
        raster = bytes.fromhex("1B2A00010080")
        image, page, _diags, comp = self._escpos_image(raster)
        assert comp == "complete"
        assert page.width_px == 464
        assert not page.clipped
        # receipt_58mm @ 8 dpmm: left margin 40 dots, top margin 16 dots.
        assert image.getpixel((40, 16)) == 0
        assert image.getpixel((40, 17)) == 255
        assert image.getpixel((41, 16)) == 255

    def test_escpos_esc_star_mode0_column_major_pixels(self) -> None:
        # 4 columns: FF (all 8 dots), 00 (none), 81 (top+bottom), 01 (bottom).
        raster = bytes.fromhex("1B2A000400") + bytes([0xFF, 0x00, 0x81, 0x01])
        image, _page, _diags, _comp = self._escpos_image(raster)

        def ink(x: int, y: int) -> bool:
            return bool(image.getpixel((x, y)) < 128)

        assert ink(40, 20)
        assert not ink(41, 20)
        assert ink(42, 16) and ink(42, 23) and not ink(42, 20)
        assert ink(43, 23) and not ink(43, 16)

    def test_escpos_esc_star_mode32_three_bytes_per_column(self) -> None:
        # Mode 32 (0x20), 1 column: top byte 0x80, middle 0x00, bottom 0x01.
        raster = bytes.fromhex("1B2A200100") + bytes([0x80, 0x00, 0x01])
        image, _page, _diags, comp = self._escpos_image(raster)
        assert comp == "complete"
        assert image.getpixel((40, 16)) == 0  # top block MSB
        assert image.getpixel((40, 39)) == 0  # bottom block LSB (16+23)
        assert image.getpixel((40, 24)) == 255  # middle block, unset

    def test_escpos_esc_star_data_may_contain_control_bytes(self) -> None:
        # Column data bytes 0x1B / 0x2A must be consumed as data, not commands.
        raster = bytes.fromhex("1B2A000300") + bytes([0xFF, 0x1B, 0xFF]) + b"OK\n"
        image, page, _diags, _comp = self._escpos_image(raster)
        assert image.getpixel((40, 16)) == 0
        assert image.getpixel((41, 16)) == 255  # 0x1B MSB clear
        assert image.getpixel((41, 19)) == 0  # 0x1B bit 3 set
        assert image.getpixel((41, 23)) == 0  # 0x1B LSB set
        assert image.getpixel((42, 16)) == 0
        assert "OK" in page.extracted_texts[0]

    def test_escpos_esc_star_truncated_and_deferred_modes(self) -> None:
        # Bare ESC * (no header) must diagnose, never raise IndexError.
        _img, _p, diags, _c = self._escpos_image(bytes.fromhex("1B2A"))
        assert any(d.code == "MALFORMED_RASTER_IMAGE" for d in diags)
        # Mode 32 with only 1 of 3 data bytes: truncated-data diagnostic.
        _img, _p, diags, _c = self._escpos_image(bytes.fromhex("1B2A20010080"))
        assert any(d.code == "MALFORMED_RASTER_IMAGE" for d in diags)
        # Mode 33 (double-density, complete 3-byte column) is explicitly
        # deferred rather than mis-rendered or called malformed.
        _img, _p, diags, _c = self._escpos_image(bytes.fromhex("1B2A210100800001"))
        assert any(d.code == "UNSUPPORTED_COMMAND" for d in diags)

    def test_escpos_esc_star_element_limit_first_excess(self) -> None:
        from virtrig.printing.escpos_parser import parse_escpos

        limits = SecurityLimits(max_elements_per_page=10)
        raster = bytes.fromhex("1B2A000100FF") * 12
        parsed = parse_escpos(raster, limits=limits)
        assert len(parsed.receipts) == 1
        assert len(parsed.receipts[0].items) == 10
        assert any(d.code == "ELEMENT_LIMIT_EXCEEDED" for d in parsed.diagnostics)

    def test_escpos_esc_star_stream_scan_skips_control_bytes_in_data(self) -> None:
        # ESC * data may contain GS V (cut) bytes; the TCP framing scanner
        # must skip the whole column payload at every fragment boundary.
        from virtrig.printing.escpos_parser import next_stream_command

        blob = bytes.fromhex("1B2A000300") + bytes([0x1D, 0x56, 0x00])
        stream = blob + b"\x1dV\x00"
        for split in range(len(stream)):
            buf = bytearray(stream[:split])
            cursor, end = next_stream_command(buf, 0)
            assert end is None
            buf.extend(stream[split:])
            assert next_stream_command(buf, cursor) == (len(blob), len(stream))

    def test_escpos_escap_star_clipping(self) -> None:
        # Mode 0, 500 columns (nL=0xF4, nH=0x01), 500 data bytes: wider than
        # the receipt_58mm printable width at native 8 dpmm pitch.
        raster = bytes.fromhex("1B2A00F401") + bytes([0xFF] * 500)
        pages, diags, _comp, _copies = PillowEscPosBackend().render(
            raster, MediaConfig.preset("receipt_58mm", dpmm=8)
        )
        assert len(pages) == 1
        assert pages[0].clipped is True
        assert any(d.code == "CONTENT_CLIPPED" and d.command == "ESC *" for d in diags)


class TestRealTransportFaultsInspectorAndStore:
    def test_tcp_zpl_fragmented_faults_interrupted_and_recovery(self) -> None:
        cfg = EngineConfig(
            seed=7,
            devices=[
                DeviceConfig(
                    id="tcp-zpl-01",
                    protocol="zpl_printer",
                    transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                    protocol_options={"media_preset": "50x70", "dpi": 203},
                )
            ],
        )
        with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
            host, port = sim.get_address("tcp-zpl-01")
            store = get_printer_store("tcp-zpl-01")
            assert store is not None
            assertions = PrintAssertions(store, device_id="tcp-zpl-01")

            # 1. Fragmented TCP write across multiple chunks
            zpl = b"^XA^FO20,20^A0N,24,24^FDFRAGMENTED^FS^XZ"
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(zpl[:12])
                time.sleep(0.05)
                sock.sendall(zpl[12:])
            jobs = assertions.wait_for_jobs(1)
            assertions.assert_complete(jobs[0])
            assertions.assert_text_present(jobs[0], "FRAGMENTED")

            # 2. Inject PAPER_JAM -> job fails cleanly
            sim.set_state("tcp-zpl-01", {"printer_status": PrinterStatus.PAPER_JAM.value})
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(zpl)
            jobs = assertions.wait_for_jobs(2)
            assert jobs[1].completeness == RenderCompleteness.FAILED
            assert jobs[1].printer_status_at_ingest == PrinterStatus.PAPER_JAM

            # 3. Recover to READY + test interrupted job (disconnect without ^XZ)
            sim.set_state("tcp-zpl-01", {"printer_status": PrinterStatus.READY.value})
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(b"^XA^FO20,20^A0N,24,24^FDINTERRUPTED^FS")
            jobs = assertions.wait_for_jobs(3)
            assert jobs[2].interrupted is True
            assert jobs[2].completeness == RenderCompleteness.PARTIAL

            # 4. Connection refusal outage & recovery
            sim.set_refusing_connections("tcp-zpl-01", True)
            with pytest.raises(OSError):
                socket.create_connection((host, port), timeout=1.0)
            sim.set_refusing_connections("tcp-zpl-01", False)
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(b"^XA^FO20,20^A0N,24,24^FDRECOVERED^FS^XZ")
            jobs = assertions.wait_for_jobs(4)
            assertions.assert_complete(jobs[3])
            assertions.assert_text_present(jobs[3], "RECOVERED")

            # 5. Read-only loopback PrintJobInspectorServer
            with pytest.raises(ValueError, match="loopback"):
                PrintJobInspectorServer(store, host="0.0.0.0")
            with PrintJobInspectorServer(store, host="127.0.0.1", port=0) as inspector:
                with _LOCAL_OPENER.open(f"{inspector.url}/", timeout=5.0) as resp:
                    assert resp.status == 200
                    assert b"VirtRig Virtual Printing Lab" in resp.read()
                with _LOCAL_OPENER.open(f"{inspector.url}/jobs.json", timeout=5.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    assert len(data["jobs"]) == 4
                jid = jobs[0].job_id
                with _LOCAL_OPENER.open(f"{inspector.url}/jobs/{jid}/page/0.png", timeout=5.0) as r:
                    assert r.read().startswith(b"\x89PNG")
                with _LOCAL_OPENER.open(f"{inspector.url}/jobs/{jid}/raw", timeout=5.0) as r:
                    assert b"FRAGMENTED" in r.read()

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTY requires Linux or macOS")
    def test_posix_pty_zpl_printing_and_clean_symlink_teardown(self) -> None:
        import termios

        with tempfile.TemporaryDirectory(prefix="virtrig-pty-print-") as tmp:
            sym = Path(tmp) / "zpl_printer.tty"
            store = PrintJobStore()
            cfg = EngineConfig(
                seed=11,
                devices=[
                    DeviceConfig(
                        id="pty-zpl-01",
                        protocol="zpl_printer",
                        transport=TransportConfig(type="pty", options={"symlink": str(sym)}),
                        protocol_options={"media_preset": "40x30", "dpi": 203, "store": store},
                    )
                ],
            )
            with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
                path, _ = sim.get_address("pty-zpl-01")
                assert path == str(sym) and sym.is_symlink()
                fd = os.open(path, os.O_RDWR | os.O_NOCTTY)
                try:
                    attrs = termios.tcgetattr(fd)
                    attrs[3] &= ~(termios.ECHO | termios.ICANON)
                    termios.tcsetattr(fd, termios.TCSANOW, attrs)
                    os.write(fd, b"^XA^FO15,15^A0N,22,22^FDPTY LABEL OK^FS^XZ")
                finally:
                    os.close(fd)
                assertions = PrintAssertions(store, device_id="pty-zpl-01")
                jobs = assertions.wait_for_jobs(1, timeout=5.0)
                assertions.assert_complete(jobs[0])
                assertions.assert_text_present(jobs[0], "PTY LABEL OK")
            assert not sym.exists() and not sym.is_symlink()

    def test_bounded_store_fifo_eviction_and_safe_export(self) -> None:
        limits = SecurityLimits(max_stored_jobs=2)
        store = PrintJobStore(limits=limits)
        backend = PillowZplBackend()
        media = MediaConfig.preset("30x20", dpi=203)

        from virtrig.printing.models import PrintJob

        for i in range(4):
            pages, diags, comp, _ = backend.render(
                f"^XA^FO10,10^A0N,18,18^FDJOB-{i}^FS^XZ".encode(),
                media,
            )
            store.add(
                PrintJob(
                    job_id=f"job-{i}",
                    device_id="dev-1",
                    language="zpl",
                    backend_name="pillow-zpl",
                    media=media,
                    raw_bytes=b"^XA^XZ",
                    completeness=comp,
                    pages=pages,
                    diagnostics=diags,
                )
            )
        assert store.count() == 2
        assert store.evicted_count == 2
        assert [j.job_id for j in store.list_jobs()] == ["job-2", "job-3"]

        with tempfile.TemporaryDirectory(prefix="virtrig-export-") as tmp:
            written = store.export_job("job-3", tmp, formats=("png",), include_raw=True)
            assert len(written) == 2
            assert all(p.parent == Path(tmp).resolve() for p in written)


class TestIndustrialDemosAndVisualRegression:
    def test_erp_50x70_demo_203_and_300_dpi(self) -> None:
        res_203 = run_erp_demo(dpi=203)
        assert res_203["width_px"] == 400
        assert res_203["height_px"] == 559
        assert res_203["jobs_captured"] == 3

        res_300 = run_erp_demo(dpi=300)
        assert res_300["width_px"] == 591
        assert res_300["height_px"] == 827
        assert res_300["jobs_captured"] == 3

        # Deterministic self-comparison (0.0 MAE)
        diff = compare_png_images(
            res_203["png_bytes"],  # type: ignore[arg-type]
            res_203["png_bytes"],  # type: ignore[arg-type]
        )
        assert diff.matches and diff.mean_abs_error == 0.0

    def test_pos_80mm_receipt_demo(self) -> None:
        res = run_pos_demo()
        assert res["dpi"] == 203
        assert res["width_px"] == 639
        assert res["jobs_captured"] == 2

    def test_golden_reference_images_if_present(self, tmp_path: Path) -> None:
        from io import BytesIO

        from PIL import Image

        erp_golden = GOLDEN_DIR / "erp_label_50x70_203dpi.png"
        erp_golden_300 = GOLDEN_DIR / "erp_label_50x70_300dpi.png"
        pos_golden = GOLDEN_DIR / "pos_receipt_80mm_203dpi.png"
        if not erp_golden.is_file() or not pos_golden.is_file():
            pytest.skip("Golden reference PNGs not generated yet")

        # 1. Verify committed reference PNG dimensions & independent zxing-cpp barcode decoding
        with Image.open(BytesIO(erp_golden.read_bytes())) as im_e203:
            assert im_e203.size == (400, 559)
        if erp_golden_300.is_file():
            with Image.open(BytesIO(erp_golden_300.read_bytes())) as im_e300:
                assert im_e300.size == (591, 827)
        with Image.open(BytesIO(pos_golden.read_bytes())) as im_pos:
            assert im_pos.width == 639

        erp_decoded = decode_barcodes_from_png(erp_golden.read_bytes())
        assert {d.text for d in erp_decoded} >= {
            "BATCH-2026-0419",
            "VIRTRIG|LOT:BATCH-2026-0419|WT:12.50KG|DATE:2026-12-09",
        }
        pos_decoded = decode_barcodes_from_png(pos_golden.read_bytes())
        assert {d.text for d in pos_decoded} >= {
            "POS-2026-00842",
            "https://example.invalid/receipt/POS-2026-00842",
        }

        # 2. Verify cross-OS structural + barcode parity and exact same-host determinism (MAE=0)
        media_erp = MediaConfig.preset("50x70", dpi=203)
        pages_erp_1, _, comp_erp, _ = PillowZplBackend().render(
            build_erp_product_label_zpl(dpi=203), media_erp
        )
        pages_erp_2, _, _, _ = PillowZplBackend().render(
            build_erp_product_label_zpl(dpi=203), media_erp
        )
        assert comp_erp == RenderCompleteness.COMPLETE
        assert (pages_erp_1[0].width_px, pages_erp_1[0].height_px) == (400, 559)
        assert compare_png_images(
            pages_erp_1[0].png_bytes, pages_erp_2[0].png_bytes, max_mae=0.0, max_diff_ratio=0.0
        ).matches
        assert {d.text for d in decode_barcodes_from_png(pages_erp_1[0].png_bytes)} >= {
            "BATCH-2026-0419",
            "VIRTRIG|LOT:BATCH-2026-0419|WT:12.50KG|DATE:2026-12-09",
        }

        media_pos = MediaConfig.preset("receipt_80mm", dpi=203)
        pages_pos_1, _, comp_pos, _ = PillowEscPosBackend().render(
            build_retail_receipt_escpos(), media_pos
        )
        pages_pos_2, _, _, _ = PillowEscPosBackend().render(
            build_retail_receipt_escpos(), media_pos
        )
        assert comp_pos == RenderCompleteness.COMPLETE
        assert pages_pos_1[0].width_px == 639
        assert compare_png_images(
            pages_pos_1[0].png_bytes, pages_pos_2[0].png_bytes, max_mae=0.0, max_diff_ratio=0.0
        ).matches
        assert {d.text for d in decode_barcodes_from_png(pages_pos_1[0].png_bytes)} >= {
            "POS-2026-00842",
            "https://example.invalid/receipt/POS-2026-00842",
        }

        # 3. Verify PrintAssertions.assert_golden_image update + verification workflow
        from virtrig.printing.models import PrintJob

        tmp_golden = tmp_path / "erp_golden.png"
        sample_job = PrintJob(
            job_id="golden-check",
            device_id="erp",
            language="zpl",
            backend_name="pillow-zpl",
            media=media_erp,
            raw_bytes=b"^XA^XZ",
            pages=pages_erp_1,
        )
        PrintAssertions.assert_golden_image(sample_job, tmp_golden, update_golden=True)
        diff_res = PrintAssertions.assert_golden_image(
            sample_job, tmp_golden, max_mae=0.0, max_diff_ratio=0.0
        )
        assert diff_res.matches and diff_res.mean_abs_error == 0.0


def _load_resvg_svg_to_bytes() -> Callable[..., bytes] | None:
    import importlib

    try:
        module = importlib.import_module("resvg_py")
    except ImportError:
        return None
    svg_to_bytes = getattr(module, "svg_to_bytes", None)
    return svg_to_bytes if callable(svg_to_bytes) else None


def _gray_pixel(value: object) -> int:
    assert isinstance(value, (int, float))
    return int(value)


class TestZplSvgFieldBounds:
    """Regression checks ensuring SVG ^GE and ^GD stay within PNG field bounds."""

    def test_zpl_ellipse_svg_insets_stroke_and_handles_collapsed_radii(self) -> None:
        import io
        import xml.etree.ElementTree as ET

        from PIL import Image

        media = MediaConfig.preset("50x70", dpmm=8)
        backend = PillowZplBackend()

        # Standard hollow ellipse: ^FO20,30^GE100,50,10,B^FS -> field box (20, 30, 120, 80)
        pages, _, _, _ = backend.render(b"^XA^FO20,30^GE100,50,10,B^FS^XZ", media, include_svg=True)
        page = pages[0]
        assert page.svg_text is not None

        png_gray = Image.open(io.BytesIO(page.png_bytes)).convert("L")
        png_bbox = png_gray.point(lambda v: 255 if v < 128 else 0).getbbox()
        assert png_bbox == (20, 30, 120, 80)
        assert _gray_pixel(png_gray.getpixel((70, 27))) >= 128
        assert _gray_pixel(png_gray.getpixel((70, 37))) < 128

        root = ET.fromstring(page.svg_text)
        ns = {"svg": "http://www.w3.org/2000/svg"}
        ellipses = root.findall(".//svg:ellipse", ns)
        assert len(ellipses) == 1
        el = ellipses[0]
        assert float(el.attrib["cx"]) == 70.0
        assert float(el.attrib["cy"]) == 55.0
        assert float(el.attrib["rx"]) == 45.0
        assert float(el.attrib["ry"]) == 20.0
        assert el.attrib["stroke-width"] == "10"
        assert el.attrib["fill"] == "none"

        # Collapsed radii (2 * thickness >= min(w, h)) render as a filled ellipse
        pages_solid, _, _, _ = backend.render(
            b"^XA^FO20,30^GE20,20,15,B^FS^XZ", media, include_svg=True
        )
        assert pages_solid[0].svg_text is not None
        solid_root = ET.fromstring(pages_solid[0].svg_text)
        solid_el = solid_root.find(".//svg:ellipse", ns)
        assert solid_el is not None
        assert float(solid_el.attrib["cx"]) == 30.0
        assert float(solid_el.attrib["cy"]) == 40.0
        assert float(solid_el.attrib["rx"]) == 10.0
        assert float(solid_el.attrib["ry"]) == 10.0
        assert solid_el.attrib["fill"] == "black"
        assert solid_el.attrib["stroke"] == "none"

        svg_to_bytes = _load_resvg_svg_to_bytes()
        if svg_to_bytes is None:
            return

        svg_png = svg_to_bytes(svg_string=page.svg_text, width=400, height=560)
        svg_gray = Image.open(io.BytesIO(svg_png)).convert("L")
        svg_bbox = svg_gray.point(lambda v: 255 if v < 128 else 0).getbbox()
        assert svg_bbox == (20, 30, 120, 80)
        assert _gray_pixel(svg_gray.getpixel((70, 27))) >= 128
        assert _gray_pixel(svg_gray.getpixel((70, 37))) < 128

        solid_png = svg_to_bytes(svg_string=pages_solid[0].svg_text, width=400, height=560)
        solid_gray = Image.open(io.BytesIO(solid_png)).convert("L")
        assert solid_gray.point(lambda v: 255 if v < 128 else 0).getbbox() == (20, 30, 40, 50)

    def test_zpl_diagonal_svg_clips_to_field_rectangle(self) -> None:
        import io
        import xml.etree.ElementTree as ET

        from PIL import Image

        media = MediaConfig.preset("50x70", dpmm=8)
        backend = PillowZplBackend()
        ns = {"svg": "http://www.w3.org/2000/svg"}

        for orientation in (b"R", b"L"):
            zpl = b"^XA^FO20,30^GD100,50,10,B," + orientation + b"^FS^XZ"
            pages, _, _, _ = backend.render(zpl, media, include_svg=True)
            page = pages[0]
            assert page.svg_text is not None

            png_gray = Image.open(io.BytesIO(page.png_bytes)).convert("L")
            png_bbox = png_gray.point(lambda v: 255 if v < 128 else 0).getbbox()
            assert png_bbox == (20, 30, 120, 80)

            root = ET.fromstring(page.svg_text)
            line = root.find(".//svg:line", ns)
            assert line is not None
            clip_attr = line.attrib.get("clip-path", "")
            assert clip_attr.startswith("url(#virtrig-gd-clip-") and clip_attr.endswith(")")
            clip_id = clip_attr[len("url(#") : -1]
            clip_rect = root.find(f".//svg:clipPath[@id='{clip_id}']/svg:rect", ns)
            assert clip_rect is not None
            assert (
                clip_rect.attrib["x"],
                clip_rect.attrib["y"],
                clip_rect.attrib["width"],
                clip_rect.attrib["height"],
            ) == ("20", "30", "100", "50")

            svg_to_bytes = _load_resvg_svg_to_bytes()
            if svg_to_bytes is None:
                continue

            svg_png = svg_to_bytes(svg_string=page.svg_text, width=400, height=560)
            svg_gray = Image.open(io.BytesIO(svg_png)).convert("L")
            svg_bbox = svg_gray.point(lambda v: 255 if v < 128 else 0).getbbox()
            assert svg_bbox == (20, 30, 120, 80)
