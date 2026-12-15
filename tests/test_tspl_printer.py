"""Tests for the TSPL / TSPL2 virtual label printer subsystem (Issue #28).

Covers:
    - ``tspl_parser`` subset parsing (``SIZE``, ``GAP``, ``BLINE``, ``DIRECTION``,
      ``REFERENCE``, ``CLS``, ``TEXT``, ``BARCODE``, ``QRCODE``, ``BOX``, ``BAR``,
      ``BITMAP``, ``PRINT``) with line-level ``UNSUPPORTED_COMMAND`` diagnostics and
      ``SECURITY_BLOCKED_COMMAND`` rejection for storage/filesystem commands.
    - ``PillowTsplBackend`` rendering at exact ``dpmm`` (8.0 / 12.0), PNG + optional PDF,
      ``SecurityLimits`` enforcement, and ``CONTENT_CLIPPED`` detection.
    - ``TsplPrinterAdapter`` (``protocol_name = "tspl_printer"``) over real loopback TCP
      with ``SyncSimulationHarness``, ``PrintJobStore``, ``PrintAssertions``, independent
      ``zxing-cpp`` decoding, and stateful printer faults (``MEDIA_OUT``, ``COVER_OPEN``,
      ``PAPER_JAM``).
"""

from __future__ import annotations

import json
import socket
import urllib.request
from io import BytesIO
from typing import Any

import pytest

pytest.importorskip("PIL")
pytest.importorskip("zxingcpp")

from PIL import Image

from virtrig import (
    DeviceConfig,
    EngineConfig,
    SyncSimulationHarness,
    TransportConfig,
)
from virtrig.printing import (
    MediaConfig,
    PillowTsplBackend,
    PrintAssertions,
    PrinterStatus,
    PrintJobInspectorServer,
    PrintJobStore,
    RenderCompleteness,
    SecurityLimits,
    decode_barcodes_from_png,
    get_printer_store,
    parse_tspl,
)
from virtrig.printing.tspl_parser import (
    TsplBarcodeElement,
    TsplBoxElement,
    TsplQrElement,
    TsplTextElement,
)

_SYNTHETIC_50X70 = (
    b"SIZE 50 mm, 70 mm\n"
    b"GAP 3 mm, 0 mm\n"
    b"DIRECTION 1\n"
    b"CLS\n"
    b"BOX 12,12,388,548,3\n"
    b'TEXT 24,24,"3",0,1,1,"SYNTHETIC TSPL2 LABEL"\n'
    b'BARCODE 28,90,"128",64,1,0,2,2,"TSPL-2026-01"\n'
    b'QRCODE 28,200,M,4,A,0,"VIRTRIG|TSPL2|OK"\n'
    b"PRINT 1,1\n"
)

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _scan_ink_bbox(png_bytes: bytes, threshold: int = 128) -> tuple[int, int, int, int] | None:
    """Return ``(min_x, min_y, max_x + 1, max_y + 1)`` of pixels below threshold."""
    with Image.open(BytesIO(png_bytes)) as im:
        gray = im.convert("L")
        w, h = gray.size
        buf = gray.tobytes()
        min_x, min_y, max_x, max_y = w, h, -1, -1
        for y in range(h):
            row_off = y * w
            for x in range(w):
                if buf[row_off + x] < threshold:
                    if x < min_x:
                        min_x = x
                    if y < min_y:
                        min_y = y
                    if x > max_x:
                        max_x = x
                    if y > max_y:
                        max_y = y
        if max_x < 0:
            return None
        return (min_x, min_y, max_x + 1, max_y + 1)


class TestTsplParser:
    def test_parse_synthetic_50x70_label(self) -> None:
        job = parse_tspl(_SYNTHETIC_50X70)
        assert not job.diagnostics
        assert len(job.labels) == 1
        label = job.labels[0]
        assert label.width_mm == 50.0
        assert label.height_mm == 70.0
        assert label.direction == 1
        assert label.copies == 1
        assert label.gap_mm == 3.0
        assert label.reference_x == 0 and label.reference_y == 0

        texts = [e for e in label.elements if isinstance(e, TsplTextElement)]
        assert len(texts) == 1
        assert texts[0].text == "SYNTHETIC TSPL2 LABEL"
        assert texts[0].x == 24 and texts[0].y == 24 and texts[0].font == "3"

        boxes = [e for e in label.elements if isinstance(e, TsplBoxElement)]
        assert len(boxes) == 1
        assert (boxes[0].x1, boxes[0].y1, boxes[0].x2, boxes[0].y2, boxes[0].thickness) == (
            12,
            12,
            388,
            548,
            3,
        )

        barcodes = [e for e in label.elements if isinstance(e, TsplBarcodeElement)]
        assert len(barcodes) == 1
        assert barcodes[0].symbology == "code128"
        assert barcodes[0].data == "TSPL-2026-01"
        assert barcodes[0].height == 64
        assert barcodes[0].human_readable is True
        assert barcodes[0].rotation == 0

        qrs = [e for e in label.elements if isinstance(e, TsplQrElement)]
        assert len(qrs) == 1
        assert qrs[0].data == "VIRTRIG|TSPL2|OK"
        assert qrs[0].error_correction == "M"
        assert qrs[0].scale == 4
        assert qrs[0].rotation == 0

    def test_parse_inches_size_and_direction_mirror(self) -> None:
        job = parse_tspl(b"SIZE 2 inch, 3 inch\nDIRECTION 0,1\nCLS\nPRINT 2,1\n")
        label = job.labels[0]
        assert label.width_mm == 50.8
        assert label.height_mm == 76.2
        assert label.direction == 0
        assert label.mirror is True
        assert label.copies == 2

    def test_unsupported_and_security_blocked_diagnostics(self) -> None:
        job = parse_tspl(
            b"SIZE 50 mm, 70 mm\n"
            b"DOWNLOAD R:EVIL.TPL\n"
            b"RUN\n"
            b"KILL\n"
            b"EOP\n"
            b"FOOBAR 1,2,3\n"
            b"CLS\n"
            b"PRINT 1,1\n"
        )
        codes = {d.code for d in job.diagnostics}
        assert "SECURITY_BLOCKED_COMMAND" in codes
        assert "UNSUPPORTED_COMMAND" in codes
        blocked = [d for d in job.diagnostics if d.code == "SECURITY_BLOCKED_COMMAND"]
        assert {d.command for d in blocked} == {"DOWNLOAD", "RUN", "KILL", "EOP"}

    def test_malformed_commands_are_diagnosed(self) -> None:
        job = parse_tspl(
            b'SIZE 50 mm, 70 mm\nBOX 12,12\nBARCODE 10,10,"999",20,1,0,2,2,"X"\nPRINT 1,1\n'
        )
        codes = {d.code for d in job.diagnostics}
        assert "UNSUPPORTED_COMMAND" in codes
        # The label is still finalised (copies default 1) despite malformed lines.
        assert len(job.labels) == 1

    def test_unterminated_label_without_print(self) -> None:
        job = parse_tspl(b'SIZE 50 mm, 70 mm\nCLS\nTEXT 10,10,"3",0,1,1,"HI"\n')
        assert any(d.code == "UNTERMINATED_LABEL" for d in job.diagnostics)
        assert len(job.labels) == 1

    def test_job_too_large(self) -> None:
        limits = SecurityLimits(max_job_bytes=1024)
        job = parse_tspl(b"X" * 2000, limits=limits)
        assert any(
            d.code == "JOB_TOO_LARGE" and d.severity.value == "error" for d in job.diagnostics
        )
        assert job.labels == []


class TestTsplRendering:
    def test_synthetic_50x70_label_400x560_no_clipping_and_decodes(self) -> None:
        media = MediaConfig.preset("50x70", dpmm=8.0)  # exact 400 x 560 dots
        pages, diags, comp, copies = PillowTsplBackend().render(_SYNTHETIC_50X70, media)
        assert comp == RenderCompleteness.COMPLETE
        assert copies == 1
        assert len(pages) == 1
        page = pages[0]
        assert (page.width_px, page.height_px) == (400, 560)
        assert page.width_mm == 50.0
        assert page.height_mm == 70.0
        assert page.dpi == 203  # 8 dpmm * 25.4 -> 203.2 -> rounded 203
        assert not page.clipped
        assert not diags

        decoded = {d.text: d.format_name for d in decode_barcodes_from_png(page.png_bytes)}
        assert decoded.get("TSPL-2026-01") == "Code128"
        assert decoded.get("VIRTRIG|TSPL2|OK") == "QRCode"

        # Optional PDF output.
        pages_pdf, _, comp_pdf, _ = PillowTsplBackend().render(
            _SYNTHETIC_50X70, media, include_pdf=True
        )
        assert comp_pdf == RenderCompleteness.COMPLETE
        assert pages_pdf[0].pdf_bytes is not None
        assert pages_pdf[0].pdf_bytes.startswith(b"%PDF")

    def test_40x30_label_320x240_decodes(self) -> None:
        media = MediaConfig.preset("40x30", dpmm=8.0)  # exact 320 x 240 dots
        raw = (
            b"SIZE 40 mm, 30 mm\n"
            b"GAP 2 mm, 0 mm\n"
            b"DIRECTION 1\n"
            b"CLS\n"
            b'TEXT 10,10,"3",0,1,1,"40x30 LABEL"\n'
            b'BARCODE 10,40,"128",40,1,0,2,2,"SHP-40X30"\n'
            b"PRINT 1,1\n"
        )
        pages, diags, comp, _ = PillowTsplBackend().render(raw, media)
        assert comp == RenderCompleteness.COMPLETE
        assert len(pages) == 1
        assert (pages[0].width_px, pages[0].height_px) == (320, 240)
        assert not pages[0].clipped
        assert not diags
        decoded = {d.text for d in decode_barcodes_from_png(pages[0].png_bytes)}
        assert "SHP-40X30" in decoded

    def test_direction_rotation_changes_rendered_output(self) -> None:
        media = MediaConfig.preset("50x70", dpmm=8.0)
        normal = (
            b"SIZE 50 mm, 70 mm\n"
            b"DIRECTION 1\n"
            b"CLS\n"
            b'TEXT 150,300,"3",0,1,1,"NORMAL DIRECTION"\n'
            b"PRINT 1,1\n"
        )
        rotated = (
            b"SIZE 50 mm, 70 mm\n"
            b"DIRECTION 0\n"
            b"CLS\n"
            b'TEXT 150,300,"3",0,1,1,"ROTATED DIRECTION"\n'
            b"PRINT 1,1\n"
        )
        p_norm, _, comp_n, _ = PillowTsplBackend().render(normal, media)
        p_rot, _, comp_r, _ = PillowTsplBackend().render(rotated, media)
        assert comp_n == RenderCompleteness.COMPLETE
        assert comp_r == RenderCompleteness.COMPLETE
        bb_n = _scan_ink_bbox(p_norm[0].png_bytes)
        bb_r = _scan_ink_bbox(p_rot[0].png_bytes)
        assert bb_n is not None and bb_r is not None
        assert bb_n != bb_r  # DIRECTION 0 rotates the label origin by 180 degrees

    def test_direction_mirror_aligns_png_svg_and_element_boxes(self) -> None:
        media = MediaConfig(
            width_mm=10.0,
            height_mm=6.0,
            dpmm=8.0,
            margin_left_mm=0.0,
            margin_right_mm=0.0,
            margin_top_mm=0.0,
            margin_bottom_mm=0.0,
            origin_x_dots=0,
            origin_y_dots=0,
        )
        raw_norm = b"SIZE 80 dot,48 dot\nDIRECTION 1,0\nCLS\nBOX 5,7,16,16,1\nPRINT 1,1\n"
        raw_mirr = b"SIZE 80 dot,48 dot\nDIRECTION 1,1\nCLS\nBOX 5,7,16,16,1\nPRINT 1,1\n"

        p_norm, _, comp_n, _ = PillowTsplBackend().render(raw_norm, media, include_svg=True)
        p_mirr, _, comp_m, _ = PillowTsplBackend().render(raw_mirr, media, include_svg=True)
        assert comp_n == RenderCompleteness.COMPLETE
        assert comp_m == RenderCompleteness.COMPLETE

        norm_page = p_norm[0]
        mirr_page = p_mirr[0]
        assert norm_page.element_boxes[0] == ("box", (5, 7, 16, 16))
        assert _scan_ink_bbox(norm_page.png_bytes) == norm_page.element_boxes[0][1]
        assert norm_page.svg_text is not None
        assert 'transform="translate(80, 0) scale(-1, 1)"' not in norm_page.svg_text

        assert mirr_page.element_boxes[0] == ("box", (64, 7, 75, 16))
        assert _scan_ink_bbox(mirr_page.png_bytes) == mirr_page.element_boxes[0][1]
        assert mirr_page.svg_text is not None
        assert 'transform="translate(80, 0) scale(-1, 1)"' in mirr_page.svg_text

    def test_clipping_detection(self) -> None:
        media = MediaConfig.preset("30x20", dpmm=8.0)  # 240 x 160 dots
        raw = (
            b"SIZE 30 mm, 20 mm\n"
            b"CLS\n"
            b'TEXT 200,20,"3",0,1,1,"CLIPPED_TEXT"\n'
            b"BOX 0,0,300,160,2\n"
            b"PRINT 1,1\n"
        )
        pages, diags, comp, _ = PillowTsplBackend().render(raw, media)
        assert pages[0].clipped is True
        assert comp == RenderCompleteness.COMPLETE
        assert any(d.code == "CONTENT_CLIPPED" for d in diags)

    def test_security_limits_enforced(self) -> None:
        media = MediaConfig.preset("50x70", dpmm=8.0)

        # Oversized job bytes.
        big_job = b"SIZE 50 mm, 70 mm\n" + (b"X" * 2000) + b"\nCLS\nPRINT 1,1\n"
        pages, diags, comp, _ = PillowTsplBackend().render(
            big_job, media, limits=SecurityLimits(max_job_bytes=1024)
        )
        assert comp == RenderCompleteness.FAILED
        assert pages == []
        assert any(d.code == "JOB_TOO_LARGE" for d in diags)

        # Oversized raster (200 mm x 200 mm at 8 dpmm = 1600 x 1600 dots).
        bomb = b"SIZE 200 mm, 200 mm\nCLS\nBOX 0,0,100,100,2\nPRINT 1,1\n"
        pages2, diags2, comp2, _ = PillowTsplBackend().render(
            bomb, media, limits=SecurityLimits(max_pixels=10000)
        )
        assert comp2 == RenderCompleteness.FAILED
        assert pages2 == []
        assert any(d.code == "RASTER_TOO_LARGE" for d in diags2)

        # Copy-count clamping.
        copies_label = _SYNTHETIC_50X70.replace(b"PRINT 1,1", b"PRINT 9999,1")
        _pages3, diags3, _, copies3 = PillowTsplBackend().render(
            copies_label, media, limits=SecurityLimits(max_copies_per_job=3)
        )
        assert copies3 == 3
        assert any(d.code == "COPIES_CLAMPED" for d in diags3)


class TestTsplAdapterOverTcp:
    def _engine(self, device_id: str = "tcp-tspl-01", **options: Any) -> EngineConfig:
        return EngineConfig(
            seed=42,
            devices=[
                DeviceConfig(
                    id=device_id,
                    protocol="tspl_printer",
                    transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                    protocol_options={"media_preset": "50x70", "dpmm": 8.0, **options},
                )
            ],
        )

    def test_tcp_synthetic_label_captured_and_decoded(self) -> None:
        cfg = self._engine()
        with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
            host, port = sim.get_address("tcp-tspl-01")
            store = get_printer_store("tcp-tspl-01")
            assert store is not None
            assertions = PrintAssertions(store, device_id="tcp-tspl-01")

            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(_SYNTHETIC_50X70)

            job = assertions.wait_for_jobs(1)[0]
            assertions.assert_complete(job)
            assertions.assert_no_clipping(job)
            assertions.assert_dimensions(
                job, expected_width_px=400, expected_height_px=560, tolerance_px=0
            )
            assertions.assert_barcode_decoded(job, "TSPL-2026-01", expected_format="Code128")
            assertions.assert_barcode_decoded(job, "VIRTRIG|TSPL2|OK", expected_format="QRCode")

            # Read-only loopback inspector server.
            with PrintJobInspectorServer(store, host="127.0.0.1", port=0) as inspector:
                with _LOCAL_OPENER.open(f"{inspector.url}/jobs.json", timeout=5.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    assert len(data["jobs"]) == 1
                with _LOCAL_OPENER.open(
                    f"{inspector.url}/jobs/{job.job_id}/page/0.png", timeout=5.0
                ) as resp:
                    assert resp.read().startswith(b"\x89PNG")

    def test_tcp_tspl_stateful_faults_media_out_cover_open_paper_jam(self) -> None:
        cfg = self._engine()
        with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
            host, port = sim.get_address("tcp-tspl-01")
            store = get_printer_store("tcp-tspl-01")
            assert store is not None
            assertions = PrintAssertions(store, device_id="tcp-tspl-01")

            # Baseline good job.
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(_SYNTHETIC_50X70)
            assertions.wait_for_jobs(1)

            # Inject faults one at a time; each job must fail cleanly without rendering.
            for fault in (
                PrinterStatus.MEDIA_OUT.value,
                PrinterStatus.COVER_OPEN.value,
                PrinterStatus.PAPER_JAM.value,
            ):
                sim.set_state("tcp-tspl-01", {"printer_status": fault})
                with socket.create_connection((host, port), timeout=5.0) as sock:
                    sock.sendall(_SYNTHETIC_50X70)
                jobs = assertions.wait_for_jobs(
                    2 + ["media_out", "cover_open", "paper_jam"].index(fault)
                )
                assert jobs[-1].completeness == RenderCompleteness.FAILED
                assert jobs[-1].printer_status_at_ingest.value == fault

            # Recover to READY.
            sim.set_state("tcp-tspl-01", {"printer_status": PrinterStatus.READY.value})
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(_SYNTHETIC_50X70)
            job = assertions.wait_for_jobs(5)[-1]
            assertions.assert_complete(job)

    def test_tcp_tspl_interrupted_job_on_disconnect(self) -> None:
        cfg = self._engine()
        with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
            host, port = sim.get_address("tcp-tspl-01")
            store = get_printer_store("tcp-tspl-01")
            assert store is not None
            assertions = PrintAssertions(store, device_id="tcp-tspl-01")

            # Label without PRINT terminator, then disconnect -> interrupted PARTIAL job.
            unterminated = _SYNTHETIC_50X70.replace(b"PRINT 1,1\n", b"")
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(unterminated)
            job = assertions.wait_for_jobs(1)[0]
            assert job.interrupted is True
            assert job.completeness == RenderCompleteness.PARTIAL

    def test_bounded_store_fifo_eviction(self) -> None:
        limits = SecurityLimits(max_stored_jobs=2)
        store = PrintJobStore(limits=limits)
        backend = PillowTsplBackend()
        media = MediaConfig.preset("30x20", dpmm=8.0)

        for i in range(4):
            pages, diags, comp, _ = backend.render(
                f'SIZE 30 mm, 20 mm\nCLS\nTEXT 5,5,"3",0,1,1,"JOB-{i}"\nPRINT 1,1\n'.encode(),
                media,
            )
            from virtrig.printing.models import PrintJob

            store.add(
                PrintJob(
                    job_id=f"job-{i}",
                    device_id="dev-1",
                    language="tspl",
                    backend_name="pillow-tspl",
                    media=media,
                    raw_bytes=b"SIZE 30 mm, 20 mm\nCLS\nPRINT 1,1\n",
                    completeness=comp,
                    pages=pages,
                    diagnostics=diags,
                )
            )
        assert store.count() == 2
        assert store.evicted_count == 2
        assert [j.job_id for j in store.list_jobs()] == ["job-2", "job-3"]


@pytest.mark.parametrize("dpmm", [8.0, 12.0])
def test_tspl_size_dot_units_stay_exact_pixels_at_both_pitches(dpmm: float) -> None:
    """SIZE in dot units must keep exact pixel dimensions without scaling by dpmm."""
    from io import BytesIO

    from PIL import Image, ImageOps

    from virtrig.printing import MediaConfig
    from virtrig.printing.backends import PillowTsplBackend

    raw = b"SIZE 80 dot,48 dot\nCLS\nPRINT 1,1\n"
    parsed = parse_tspl(raw)
    assert not parsed.diagnostics
    assert len(parsed.labels) == 1
    lbl = parsed.labels[0]
    assert lbl.width_dots == 80
    assert lbl.height_dots == 48
    assert lbl.width_mm is None
    assert lbl.height_mm is None

    pages, diags, _, _ = PillowTsplBackend().render(raw, MediaConfig.preset("50x70", dpmm=dpmm))
    assert not diags
    assert len(pages) == 1
    assert (pages[0].width_px, pages[0].height_px) == (80, 48)
    img = Image.open(BytesIO(pages[0].png_bytes)).convert("L")
    assert img.size == (80, 48)
    assert ImageOps.invert(img).getbbox() is None


@pytest.mark.parametrize("dpmm", [8.0, 12.0])
def test_tspl_gap_english_and_dot_operands_at_both_pitches(dpmm: float) -> None:
    """GAP bare operands are inches; GAP dot operands stay in dots and resolve by pitch."""
    from virtrig.printing import MediaConfig
    from virtrig.printing.backends import PillowTsplBackend

    raw_in = b"SIZE 50 mm,30 mm\nCLS\nGAP 0.12,0.05\nPRINT 1,1\n"
    parsed_in = parse_tspl(raw_in)
    assert not parsed_in.diagnostics
    lbl_in = parsed_in.labels[0]
    assert lbl_in.gap_mm == pytest.approx(3.048, abs=1e-4)
    assert lbl_in.gap_offset_mm == pytest.approx(1.27, abs=1e-4)
    assert lbl_in.gap_dots is None and lbl_in.gap_offset_dots is None
    assert lbl_in.resolved_gap_mm(dpmm) == pytest.approx((3.048, 1.27), abs=1e-4)

    raw_dot = b"SIZE 50 mm,30 mm\nCLS\nGAP 24 dot,8 dot\nPRINT 1,1\n"
    parsed_dot = parse_tspl(raw_dot)
    assert not parsed_dot.diagnostics
    lbl_dot = parsed_dot.labels[0]
    assert lbl_dot.gap_dots == 24
    assert lbl_dot.gap_offset_dots == 8
    assert lbl_dot.gap_mm is None and lbl_dot.gap_offset_mm is None
    assert lbl_dot.resolved_gap_mm(dpmm) == pytest.approx(
        (round(24 / dpmm, 4), round(8 / dpmm, 4)), abs=1e-4
    )

    pages, diags, _, _ = PillowTsplBackend().render(raw_dot, MediaConfig.preset("50x70", dpmm=dpmm))
    assert not diags
    assert len(pages) == 1
    assert (pages[0].width_px, pages[0].height_px) == (round(50 * dpmm), round(30 * dpmm))


@pytest.mark.parametrize("dpmm", [8.0, 12.0])
def test_tspl_bline_records_sensing_metadata_without_drawing_ink(dpmm: float) -> None:
    """BLINE records black-mark height and extra feed without creating drawable elements or ink."""
    from io import BytesIO

    from PIL import Image, ImageOps

    from virtrig.printing import MediaConfig
    from virtrig.printing.backends import PillowTsplBackend

    raw_mm = b"SIZE 50 mm,30 mm\nCLS\nBLINE 3 mm,2 mm\nPRINT 1,1\n"
    parsed_mm = parse_tspl(raw_mm)
    assert not parsed_mm.diagnostics
    lbl = parsed_mm.labels[0]
    assert lbl.bline_mm == pytest.approx(3.0)
    assert lbl.bline_offset_mm == pytest.approx(2.0)
    assert lbl.bline_dots is None and lbl.bline_offset_dots is None
    assert lbl.gap_offset_mm == pytest.approx(0.0)
    assert lbl.elements == []
    assert lbl.resolved_bline_mm(dpmm) == pytest.approx((3.0, 2.0))

    pages, diags, _, _ = PillowTsplBackend().render(raw_mm, MediaConfig.preset("50x70", dpmm=dpmm))
    assert not diags
    assert len(pages) == 1
    img = Image.open(BytesIO(pages[0].png_bytes)).convert("L")
    assert ImageOps.invert(img).getbbox() is None

    raw_dot = b"SIZE 50 mm,30 mm\nCLS\nBLINE 24 dot,16 dot\nPRINT 1,1\n"
    lbl_dot = parse_tspl(raw_dot).labels[0]
    assert lbl_dot.bline_dots == 24 and lbl_dot.bline_offset_dots == 16
    assert lbl_dot.bline_mm is None and lbl_dot.bline_offset_mm is None
    assert lbl_dot.elements == []
    assert lbl_dot.resolved_bline_mm(dpmm) == pytest.approx(
        (round(24 / dpmm, 4), round(16 / dpmm, 4)), abs=1e-4
    )

    raw_in = b"SIZE 50 mm,30 mm\nCLS\nBLINE 0.12,0.08\nPRINT 1,1\n"
    lbl_in = parse_tspl(raw_in).labels[0]
    assert lbl_in.bline_mm == pytest.approx(3.048, abs=1e-4)
    assert lbl_in.bline_offset_mm == pytest.approx(2.032, abs=1e-4)
    assert lbl_in.elements == []


@pytest.mark.parametrize(
    "bad_cmd",
    [
        b"SIZE 80 dot,30 mm\nCLS\nPRINT 1,1\n",
        b"SIZE 5 cm,3 cm\nCLS\nPRINT 1,1\n",
        b"SIZE 0 dot,48 dot\nCLS\nPRINT 1,1\n",
        b"GAP 24 dot,2 mm\nCLS\nPRINT 1,1\n",
        b"GAP 0.12\nCLS\nPRINT 1,1\n",
        b"BLINE 3 mm\nCLS\nPRINT 1,1\n",
        b"BLINE 3 cm,2 cm\nCLS\nPRINT 1,1\n",
    ],
)
def test_tspl_media_commands_diagnose_unsupported_or_malformed_forms(bad_cmd: bytes) -> None:
    parsed = parse_tspl(bad_cmd)
    assert any(d.code == "UNSUPPORTED_COMMAND" for d in parsed.diagnostics), parsed.diagnostics


class TestTsplMaintainerRequirements:
    """Regression suite covering persistent media, orientation, framing, quantities, and bounds."""

    def test_direction_0_rotates_origin_180_and_invalid_direction_diagnosed(self) -> None:
        from io import BytesIO

        from PIL import Image, ImageOps

        from virtrig.printing import MediaConfig
        from virtrig.printing.backends import PillowTsplBackend

        media = MediaConfig.preset("50x70", dpmm=8.0)
        backend = PillowTsplBackend()

        raw_d1 = b"DIRECTION 1\nREFERENCE 10,20\nCLS\nBAR 5,7,11,9\nPRINT 1,1\n"
        raw_d0 = b"DIRECTION 0\nREFERENCE 10,20\nCLS\nBAR 5,7,11,9\nPRINT 1,1\n"

        p1, d1, _, _ = backend.render(raw_d1, media, include_svg=True)
        p0, d0, _, _ = backend.render(raw_d0, media, include_svg=True)
        assert not d1 and not d0

        bb1 = ImageOps.invert(Image.open(BytesIO(p1[0].png_bytes)).convert("L")).getbbox()
        bb0 = ImageOps.invert(Image.open(BytesIO(p0[0].png_bytes)).convert("L")).getbbox()
        assert bb1 == (15, 27, 26, 36)
        assert p1[0].element_boxes == (("bar", (15, 27, 26, 36)),)
        assert bb0 == (400 - 26, 560 - 36, 400 - 15, 560 - 27)
        assert p0[0].element_boxes == (("bar", (374, 524, 385, 533)),)

        for bad in (b"DIRECTION 3\nCLS\nPRINT 1,1\n", b"DIRECTION 1.5\nCLS\nPRINT 1,1\n"):
            parsed = parse_tspl(bad)
            assert any(d.command == "DIRECTION" for d in parsed.diagnostics)

    def test_text_rotation_and_independent_xy_multipliers(self) -> None:
        from io import BytesIO

        from PIL import Image, ImageOps

        from virtrig.printing import MediaConfig
        from virtrig.printing.backends import PillowTsplBackend

        media = MediaConfig.preset("50x70", dpmm=8.0)
        backend = PillowTsplBackend()

        p_rot, d_rot, _, _ = backend.render(
            b'CLS\nTEXT 160,240,"3",90,1,1,"WIDE"\nPRINT 1,1\n', media
        )
        assert not d_rot
        bb_rot = ImageOps.invert(Image.open(BytesIO(p_rot[0].png_bytes)).convert("L")).getbbox()
        assert bb_rot is not None
        assert (bb_rot[3] - bb_rot[1]) > (bb_rot[2] - bb_rot[0])

        p_12, d_12, _, _ = backend.render(b'CLS\nTEXT 20,20,"3",0,1,2,"WIDE"\nPRINT 1,1\n', media)
        p_21, d_21, _, _ = backend.render(b'CLS\nTEXT 20,20,"3",0,2,1,"WIDE"\nPRINT 1,1\n', media)
        assert not d_12 and not d_21
        bb_12 = ImageOps.invert(Image.open(BytesIO(p_12[0].png_bytes)).convert("L")).getbbox()
        bb_21 = ImageOps.invert(Image.open(BytesIO(p_21[0].png_bytes)).convert("L")).getbbox()
        assert bb_12 is not None and bb_21 is not None
        assert bb_12 != bb_21
        assert (bb_21[2] - bb_21[0]) > (bb_12[2] - bb_12[0])
        assert (bb_12[3] - bb_12[1]) > (bb_21[3] - bb_21[1])

    def test_barcode_and_qr_degree_rotations_and_hri_zero(self) -> None:
        from io import BytesIO

        import zxingcpp
        from PIL import Image, ImageOps

        from virtrig.printing import MediaConfig
        from virtrig.printing.backends import PillowTsplBackend

        media = MediaConfig.preset("50x70", dpmm=8.0)
        backend = PillowTsplBackend()

        for deg in (0, 90, 180, 270):
            bc_raw = f'CLS\nBARCODE 160,240,"128",40,0,{deg},2,2,"ABC"\nPRINT 1,1\n'.encode()
            p_bc, d_bc, _, _ = backend.render(bc_raw, media)
            assert not d_bc
            bc_img = Image.open(BytesIO(p_bc[0].png_bytes)).convert("L")
            res_bc = zxingcpp.read_barcodes(bc_img)
            assert len(res_bc) == 1
            assert res_bc[0].text == "ABC"
            assert (res_bc[0].rotation % 360) == deg

            qr_raw = f'CLS\nQRCODE 160,240,M,3,A,{deg},"A"\nPRINT 1,1\n'.encode()
            p_qr, d_qr, _, _ = backend.render(qr_raw, media)
            assert not d_qr
            qr_img = Image.open(BytesIO(p_qr[0].png_bytes)).convert("L")
            res_qr = zxingcpp.read_barcodes(qr_img)
            assert len(res_qr) == 1
            assert res_qr[0].text == "A"
            assert (res_qr[0].rotation % 360) == deg

        p_h0, _, _, _ = backend.render(
            b'CLS\nBARCODE 40,40,"128",40,0,0,2,2,"ABC"\nPRINT 1,1\n', media
        )
        p_h1, _, _, _ = backend.render(
            b'CLS\nBARCODE 40,40,"128",40,1,0,2,2,"ABC"\nPRINT 1,1\n', media
        )
        bb0 = ImageOps.invert(Image.open(BytesIO(p_h0[0].png_bytes)).convert("L")).getbbox()
        bb1 = ImageOps.invert(Image.open(BytesIO(p_h1[0].png_bytes)).convert("L")).getbbox()
        assert bb0 is not None and bb1 is not None
        assert (bb0[3] - bb0[1]) == 40
        assert (bb1[3] - bb1[1]) > 40

    def test_binary_bitmap_one_byte_chunks_embedded_newlines_and_short_data(self) -> None:
        import asyncio
        from io import BytesIO

        from PIL import Image, ImageOps

        from virtrig.printing.adapters import TsplPrinterAdapter
        from virtrig.state import DeviceStateStore
        from virtrig.transport.base import ConnectionContext

        for payload in (b"\x80\x01", b"\n\x01", b"\r\n"):
            stream = b"CLS\nBITMAP 4,6,1,2,0," + payload + b"\r\nPRINT 1,1\r\n"
            adapter = TsplPrinterAdapter({"media_preset": "50x70", "dpmm": 8.0})
            store = DeviceStateStore("tspl-bmp")
            ctx = ConnectionContext(
                device_id="tspl-test", peer_address="127.0.0.1:9100", connection_id="c1"
            )

            async def _feed(
                raw: bytes, ad: TsplPrinterAdapter, st: DeviceStateStore, c: ConnectionContext
            ) -> None:
                for i in range(len(raw)):
                    await ad.handle_frame(raw[i : i + 1], st, c)

            asyncio.run(_feed(stream, adapter, store, ctx))
            jobs = adapter.store.list_jobs()
            assert len(jobs) == 1
            assert not jobs[0].diagnostics
            assert len(jobs[0].pages) == 1
            bb = ImageOps.invert(
                Image.open(BytesIO(jobs[0].pages[0].png_bytes)).convert("L")
            ).getbbox()
            assert bb is not None

        short_parsed = parse_tspl(b"BITMAP 4,6,1,2,0,\x80")
        assert any(d.code == "MALFORMED_BITMAP" for d in short_parsed.diagnostics)

        adapter2 = TsplPrinterAdapter({"media_preset": "50x70", "dpmm": 8.0})
        store2 = DeviceStateStore("tspl-term")
        ctx2 = ConnectionContext(
            device_id="tspl-test", peer_address="127.0.0.1:9101", connection_id="c2"
        )
        asyncio.run(adapter2.handle_frame(b"BAR 1,1,3,3\nPRINTER\nENDLESS\n", store2, ctx2))
        assert adapter2.store.list_jobs() == []

    def test_print_quantities_validation_and_label_decrement(self) -> None:
        import asyncio

        from virtrig.printing import MediaConfig, SecurityLimits
        from virtrig.printing.adapters import TsplPrinterAdapter
        from virtrig.printing.backends import PillowTsplBackend
        from virtrig.state import DeviceStateStore
        from virtrig.transport.base import ConnectionContext

        adapter = TsplPrinterAdapter(
            {"media_preset": "50x70", "dpmm": 8.0, "media_remaining_labels": 10}
        )
        store = DeviceStateStore("tspl-qty")
        ctx = ConnectionContext(
            device_id="tspl-test", peer_address="127.0.0.1:9100", connection_id="c1"
        )
        asyncio.run(adapter.handle_frame(b"CLS\nBAR 5,5,10,10\nPRINT 2,3\n", store, ctx))
        jobs = adapter.store.list_jobs()
        assert len(jobs) == 1
        assert jobs[0].copies == 6
        assert adapter.printer_state.media_remaining_labels == 4

        limits = SecurityLimits(max_copies_per_job=6)
        backend = PillowTsplBackend()
        media = MediaConfig.preset("50x70", dpmm=8.0)

        p7, d7, _, c7 = backend.render(b"CLS\nBAR 5,5,10,10\nPRINT 7,1\n", media, limits=limits)
        assert len(p7) == 1 and c7 == 6
        assert any(d.code == "COPIES_CLAMPED" for d in d7)

        for bad_print in (b"PRINT 0\n", b"PRINT 1,0\n", b"PRINT a,b\n"):
            p_bad, d_bad, _, _ = backend.render(
                b"CLS\nBAR 5,5,10,10\n" + bad_print, media, limits=limits
            )
            assert p_bad == []
            assert any(d.code == "INVALID_PRINT_QUANTITY" for d in d_bad)

    def test_tcp_persistent_size_and_media_alignment(self) -> None:
        import asyncio

        from virtrig.printing.adapters import TsplPrinterAdapter
        from virtrig.state import DeviceStateStore
        from virtrig.transport.base import ConnectionContext

        adapter = TsplPrinterAdapter({"media_preset": "50x70", "dpmm": 8.0})
        store = DeviceStateStore("tspl-persist")
        ctx = ConnectionContext(
            device_id="tspl-test", peer_address="127.0.0.1:9100", connection_id="c1"
        )

        async def _run() -> None:
            await adapter.handle_frame(
                b"SIZE 40 mm,30 mm\nCLS\nBAR 5,5,10,10\nPRINT 1,1\n", store, ctx
            )
            await adapter.handle_frame(b"CLS\nBAR 5,5,10,10\nPRINT 1,1\n", store, ctx)

        asyncio.run(_run())
        jobs = adapter.store.list_jobs()
        assert len(jobs) == 2
        assert (jobs[0].pages[0].width_px, jobs[0].pages[0].height_px) == (320, 240)
        assert (jobs[0].media.width_mm, jobs[0].media.height_mm) == (40.0, 30.0)
        assert (jobs[1].pages[0].width_px, jobs[1].pages[0].height_px) == (320, 240)
        assert (jobs[1].media.width_mm, jobs[1].media.height_mm) == (40.0, 30.0)

    def test_pending_bytes_overflow_recovery_caps_and_prealloc_check(self) -> None:
        import asyncio
        from unittest.mock import patch

        from PIL import Image

        from virtrig.printing import MediaConfig, SecurityLimits
        from virtrig.printing.adapters import TsplPrinterAdapter
        from virtrig.printing.backends import PillowTsplBackend
        from virtrig.state import DeviceStateStore
        from virtrig.transport.base import ConnectionContext

        adapter = TsplPrinterAdapter(
            {"media_preset": "50x70", "dpmm": 8.0, "limits": SecurityLimits(max_job_bytes=1024)}
        )
        store = DeviceStateStore("tspl-buf")
        ctx = ConnectionContext(
            device_id="tspl-test", peer_address="127.0.0.1:9100", connection_id="c1"
        )

        async def _flood_cls() -> None:
            await adapter.handle_frame(b"CLS\n", store, ctx)
            assert adapter.printer_state.buffer_used_bytes >= 4
            for _ in range(299):
                await adapter.handle_frame(b"CLS\n", store, ctx)

        asyncio.run(_flood_cls())
        assert adapter.printer_state.jobs_failed >= 1
        assert adapter.printer_state.buffer_used_bytes < 1024

        adapter2 = TsplPrinterAdapter(
            {"media_preset": "50x70", "dpmm": 8.0, "limits": SecurityLimits(max_job_bytes=1024)}
        )
        store2 = DeviceStateStore("tspl-ovf")
        ctx2 = ConnectionContext(
            device_id="tspl-test", peer_address="127.0.0.1:9101", connection_id="c2"
        )

        async def _overflow_and_recover() -> None:
            await adapter2.handle_frame(b"BAR 1,1,10,10\n", store2, ctx2)
            await adapter2.handle_frame(b"X" * 1025, store2, ctx2)
            await adapter2.handle_frame(
                b'CLS\nTEXT 10,10,"3",0,1,1,"CLEAN"\nPRINT 1,1\n', store2, ctx2
            )

        asyncio.run(_overflow_and_recover())
        jobs = adapter2.store.list_jobs()
        assert len(jobs) == 1
        assert jobs[0].completeness.value == "complete"
        assert all(kind != "bar" for kind, _ in jobs[0].pages[0].element_boxes)
        assert not any(d.code == "PRINTER_BLOCKED" for d in jobs[0].diagnostics)

        backend = PillowTsplBackend()
        media = MediaConfig.preset("50x70", dpmm=8.0)
        three_pages = b"BAR 1,1,5,5\nPRINT 1,1\n" * 3
        p_cap, d_cap, _, _ = backend.render(
            three_pages, media, limits=SecurityLimits(max_pages_per_job=1)
        )
        assert len(p_cap) == 1
        assert any(d.code == "MAX_PAGES_EXCEEDED" for d in d_cap)

        eleven_bars = b"CLS\n" + (b"BAR 1,1,5,5\n" * 11) + b"PRINT 1,1\n"
        p_el, d_el, _, _ = backend.render(
            eleven_bars, media, limits=SecurityLimits(max_elements_per_page=10)
        )
        assert len(p_el) == 1
        assert len(p_el[0].element_boxes) == 10
        assert any(d.code == "MAX_ELEMENTS_EXCEEDED" for d in d_el)

        real_new = Image.new
        allocs: list[tuple[int, int]] = []

        def _spy_new(mode: str, size: tuple[int, int], color: object = 0) -> Image.Image:
            allocs.append(size)
            return real_new(mode, size, color)  # type: ignore[arg-type]

        with patch.object(Image, "new", side_effect=_spy_new):
            p_alloc, d_alloc, _, _ = backend.render(
                b"SIZE 10 mm,10 mm\nCLS\nBAR 1,1,100,101\nPRINT 1,1\n",
                media,
                limits=SecurityLimits(max_pixels=10_000),
            )
        assert len(p_alloc) == 1
        assert any(d.code == "RASTER_TOO_LARGE" for d in d_alloc)
        assert all(w * h <= 10_000 for w, h in allocs), f"Oversized allocation: {allocs}"

    def test_bitmap_polarity_and_composition_modes(self) -> None:
        from io import BytesIO

        from PIL import Image

        from virtrig.printing import MediaConfig
        from virtrig.printing.backends import PillowTsplBackend

        backend = PillowTsplBackend()
        media = MediaConfig.preset("50x70", dpmm=8.0)

        # TSPL2 BITMAP polarity: 0 bit = black dot (print), 1 bit = white (no dot)
        p_black, d_black, _, _ = backend.render(
            b"SIZE 40 mm,30 mm\nCLS\nBITMAP 10,10,1,4,0,\x00\x00\x00\x00\nPRINT 1,1\n",
            media,
        )
        assert not d_black
        assert _scan_ink_bbox(p_black[0].png_bytes) == (10, 10, 18, 14)

        p_white, d_white, _, _ = backend.render(
            b"SIZE 40 mm,30 mm\nCLS\nBITMAP 10,10,1,4,0,\xff\xff\xff\xff\nPRINT 1,1\n",
            media,
        )
        assert not d_white
        assert _scan_ink_bbox(p_white[0].png_bytes) is None

        # MSB-first single black dot (0x7f -> bit 7 is 0, bits 6..0 are 1)
        p_msb, _, _, _ = backend.render(
            b"SIZE 40 mm,30 mm\nCLS\nBITMAP 10,10,1,1,0,\x7f\nPRINT 1,1\n",
            media,
        )
        img_msb = Image.open(BytesIO(p_msb[0].png_bytes)).convert("L")
        assert img_msb.getpixel((10, 10)) == 0
        assert img_msb.getpixel((11, 10)) == 255

        # Mode 0 (OVERWRITE): white bits erase underlying black BAR ink
        p_ow, d_ow, _, _ = backend.render(
            b"SIZE 40 mm,30 mm\nCLS\nBAR 10,10,16,8\nBITMAP 10,10,2,8,0,"
            + (b"\xff" * 16)
            + b"\nPRINT 1,1\n",
            media,
        )
        assert not d_ow
        img_ow = Image.open(BytesIO(p_ow[0].png_bytes)).convert("L")
        assert img_ow.getpixel((12, 12)) == 255
        assert _scan_ink_bbox(p_ow[0].png_bytes) is None

        p_ow_mix, _, _, _ = backend.render(
            b"SIZE 40 mm,30 mm\nCLS\nBAR 10,10,16,8\nBITMAP 10,10,2,8,0,"
            + (b"\x0f\xff" * 8)
            + b"\nPRINT 1,1\n",
            media,
        )
        img_ow_mix = Image.open(BytesIO(p_ow_mix[0].png_bytes)).convert("L")
        assert img_ow_mix.getpixel((10, 12)) == 0
        assert img_ow_mix.getpixel((15, 12)) == 255
        assert img_ow_mix.getpixel((20, 12)) == 255

        # Mode 1 (OR): white bits preserve underlying ink, black bits add ink
        p_or, d_or, _, _ = backend.render(
            b"SIZE 40 mm,30 mm\nCLS\nBAR 10,10,16,8\nBITMAP 18,10,2,8,1,"
            + (b"\xff\x00" * 8)
            + b"\nPRINT 1,1\n",
            media,
        )
        assert not d_or
        img_or = Image.open(BytesIO(p_or[0].png_bytes)).convert("L")
        assert img_or.getpixel((12, 12)) == 0
        assert img_or.getpixel((20, 12)) == 0
        assert img_or.getpixel((28, 12)) == 0

        # Mode 2 (XOR): black bits invert canvas pixels, white bits preserve canvas
        p_xor, d_xor, _, _ = backend.render(
            b"SIZE 40 mm,30 mm\nCLS\nBAR 10,10,16,8\nBITMAP 10,10,2,8,2,"
            + (b"\x00" * 16)
            + b"\nPRINT 1,1\n",
            media,
        )
        assert not d_xor
        img_xor = Image.open(BytesIO(p_xor[0].png_bytes)).convert("L")
        assert img_xor.getpixel((12, 12)) == 255
        assert _scan_ink_bbox(p_xor[0].png_bytes) is None

        p_xor_half, _, _, _ = backend.render(
            b"SIZE 40 mm,30 mm\nCLS\nBAR 10,10,16,8\nBITMAP 18,10,2,8,2,"
            + (b"\x00" * 16)
            + b"\nPRINT 1,1\n",
            media,
        )
        img_xor_half = Image.open(BytesIO(p_xor_half[0].png_bytes)).convert("L")
        assert img_xor_half.getpixel((12, 12)) == 0
        assert img_xor_half.getpixel((20, 12)) == 255
        assert img_xor_half.getpixel((28, 12)) == 0

        p_xor_white, _, _, _ = backend.render(
            b"SIZE 40 mm,30 mm\nCLS\nBAR 10,10,16,8\nBITMAP 10,10,2,8,2,"
            + (b"\xff" * 16)
            + b"\nPRINT 1,1\n",
            media,
        )
        img_xor_white = Image.open(BytesIO(p_xor_white[0].png_bytes)).convert("L")
        assert img_xor_white.getpixel((12, 12)) == 0

    def test_qrcode_manual_mode_prefixes_and_warning(self) -> None:
        from io import BytesIO

        import zxingcpp
        from PIL import Image

        from virtrig.printing import MediaConfig
        from virtrig.printing.backends import PillowTsplBackend

        backend = PillowTsplBackend()
        media = MediaConfig.preset("50x70", dpmm=8.0)

        for raw_payload, expected in (
            ("AHELLO", "HELLO"),
            ("N12345", "12345"),
            ("B0005hello", "hello"),
        ):
            pages, diags, _, _ = backend.render(
                f'CLS\nQRCODE 50,50,M,4,M,0,"{raw_payload}"\nPRINT 1,1\n'.encode(),
                media,
            )
            assert not diags
            img = Image.open(BytesIO(pages[0].png_bytes)).convert("L")
            decoded = zxingcpp.read_barcodes(img)
            assert len(decoded) == 1
            assert decoded[0].text == expected

        pages_lit, diags_lit, _, _ = backend.render(
            b'CLS\nQRCODE 50,50,M,4,M,0,"XRAW"\nPRINT 1,1\n',
            media,
        )
        assert any(d.code == "QRCODE_MANUAL_MODE_LITERAL" for d in diags_lit)
        img_lit = Image.open(BytesIO(pages_lit[0].png_bytes)).convert("L")
        decoded_lit = zxingcpp.read_barcodes(img_lit)
        assert len(decoded_lit) == 1
        assert decoded_lit[0].text == "XRAW"
