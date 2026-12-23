"""Extended TSPL/TSPL2 industrial fidelity tests (Milestone 38 Phase 4).

Covers official TSC TSPL2 CIRCLE, ELLIPSE, DIAGONAL, and DMATRIX commands
across PNG/SVG/PDF rendering, golden visual regression over live TCP,
independent zxing-cpp Data Matrix decoding (0/90/180/270), custom media & DPI,
GAP/BLINE persistence, multi-copy stock & <ESC>!? status consistency, clipping,
and malformed/oversized graphics bounds.
"""

from __future__ import annotations

import asyncio
import importlib.util
import socket
import time
from io import BytesIO
from pathlib import Path

import pytest

from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.printing import (
    MediaConfig,
    PillowTsplBackend,
    PrintAssertions,
    PrinterStatus,
    RenderCompleteness,
    SecurityLimits,
    compare_png_images,
    decode_barcodes_from_png,
    get_printer_store,
    parse_tspl,
)
from virtrig.testing import SimulationHarness, SyncSimulationHarness

HAS_PRINTING = (
    importlib.util.find_spec("PIL") is not None and importlib.util.find_spec("zxingcpp") is not None
)
HAS_PYPDFIUM2 = importlib.util.find_spec("pypdfium2") is not None
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "printing_interop"

requires_printing = pytest.mark.skipif(
    not HAS_PRINTING,
    reason="Optional virtrig[printing] dependencies (Pillow, zxing-cpp) not installed",
)


@requires_printing
async def test_tspl_shapes_and_dmatrix_golden_visual_regression_over_tcp() -> None:
    """Verify CIRCLE/ELLIPSE/DIAGONAL/DMATRIX bit-exact golden parity & PDF/SVG over live TCP."""
    raw_tspl = (FIXTURE_DIR / "golden_fontfree_tspl_shapes_dmatrix_50x70.tspl").read_bytes()
    golden_png = (FIXTURE_DIR / "golden_fontfree_tspl_shapes_dmatrix_50x70.png").read_bytes()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="tspl-fid-1",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpmm": 8.0,
                    "include_pdf": True,
                    "include_svg": True,
                },
            )
        ]
    )
    async with SimulationHarness(cfg, ephemeral_ports=True) as harness:
        host, port = harness.get_address("tspl-fid-1")
        _reader, writer = await asyncio.open_connection(host, port)
        try:
            writer.write(raw_tspl)
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

        store = get_printer_store("tspl-fid-1")
        assert store is not None
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if store.list_jobs():
                break
            await asyncio.sleep(0.02)
        job = store.list_jobs()[-1]
        assert job.completeness == RenderCompleteness.COMPLETE, job.diagnostics
        page = job.pages[0]
        assert (page.width_px, page.height_px) == (400, 560)

        diff = compare_png_images(golden_png, page.png_bytes, max_mae=0.0, max_diff_ratio=0.0)
        assert diff.matches and diff.mean_abs_error == 0.0

        decoded = {(b.format_name, b.text) for b in decode_barcodes_from_png(page.png_bytes)}
        assert ("DataMatrix", "VIRTRIG-TSPL-DM-001") in decoded
        assert ("DataMatrix", "VIRTRIG-TSPL-DM-ROT90") in decoded

        assert page.svg_text is not None
        assert "<circle " in page.svg_text
        assert "<ellipse " in page.svg_text
        assert "<line " in page.svg_text
        assert page.pdf_bytes is not None

        if HAS_PYPDFIUM2:
            import pypdfium2 as pdfium

            doc = pdfium.PdfDocument(page.pdf_bytes)
            try:
                w_pt, h_pt = doc[0].get_size()
                assert w_pt * 25.4 / 72.0 == pytest.approx(50.0, abs=0.1)
                assert h_pt * 25.4 / 72.0 == pytest.approx(70.0, abs=0.1)
            finally:
                doc.close()


@requires_printing
def test_tspl_circle_ellipse_diagonal_geometry_and_dmatrix_all_rotations_and_escapes() -> None:
    """Measure rendered shape ink positions & Data Matrix decoding across 0/90/180/270."""
    from PIL import Image

    # 1) All four DMATRIX rotations + c1 ~d029 GS1 escape + a0/a1 & row/col parameters
    payload = (
        "SIZE 80 mm,80 mm\r\n"
        "CLS\r\n"
        'DMATRIX 20,20,140,140,x4,r0,a0,24,24,"DM-ROT-0"\r\n'
        'DMATRIX 220,20,140,140,x4,r90,"DM-ROT-90"\r\n'
        'DMATRIX 20,220,140,140,x4,r180,"DM-ROT-180"\r\n'
        'DMATRIX 220,220,140,140,x4,r270,c1,"GS1~d045OK"\r\n'
        "PRINT 1,1\r\n"
    ).encode("ascii")
    media = MediaConfig(name="80x80", width_mm=80.0, height_mm=80.0, dpmm=8.0)
    pages, diags, comp, _ = PillowTsplBackend().render(payload, media, include_svg=True)
    assert comp == RenderCompleteness.COMPLETE, diags
    decoded = {b.text for b in decode_barcodes_from_png(pages[0].png_bytes)}
    assert {"DM-ROT-0", "DM-ROT-90", "DM-ROT-180", "GS1-OK"}.issubset(decoded), decoded

    # 2) Circle, filled circle, ellipse, and diagonal ink placement verification
    shape_cmd = (
        "SIZE 50 mm,50 mm\r\n"
        "CLS\r\n"
        "CIRCLE 40,40,80,4\r\n"
        "CIRCLE 160,40,40,25\r\n"
        "ELLIPSE 40,160,120,60,4\r\n"
        "DIAGONAL 200,200,320,320,6\r\n"
        "PRINT 1,1\r\n"
    ).encode("ascii")
    m50 = MediaConfig(name="50x50", width_mm=50.0, height_mm=50.0, dpmm=8.0)
    s_pages, s_diags, s_comp, _ = PillowTsplBackend().render(shape_cmd, m50, include_svg=True)
    assert s_comp == RenderCompleteness.COMPLETE, s_diags
    with Image.open(BytesIO(s_pages[0].png_bytes)) as im:
        # Hollow circle center (80,80) stays white (255), top rim (80,41) is black (0)
        assert im.getpixel((80, 80)) == 255
        assert im.getpixel((80, 41)) == 0
        # Filled circle center (180,60) is black (0)
        assert im.getpixel((180, 60)) == 0
        # Diagonal midpoint (260,260) is black (0)
        assert im.getpixel((260, 260)) == 0


@requires_printing
async def test_tspl_custom_media_dpi_bline_multicopy_stock_and_status_consistency() -> None:
    """Verify custom media/12 dpmm, BLINE/GAP persistence, PRINT 2,3 stock & <ESC>!? status."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="tspl-stock-1",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "width_mm": 60.0,
                    "height_mm": 45.0,
                    "dpmm": 12.0,
                    "media_remaining_labels": 6,
                },
            )
        ]
    )
    async with SimulationHarness(cfg, ephemeral_ports=True) as harness:
        host, port = harness.get_address("tspl-stock-1")

        async def _send(data: bytes, expect: int = 0) -> bytes:
            r, w = await asyncio.open_connection(host, port)
            try:
                w.write(data)
                await w.drain()
                return await asyncio.wait_for(r.read(expect), timeout=2.0) if expect else b""
            finally:
                w.close()
                await w.wait_closed()

        assert await _send(b"\x1b!?", expect=1) == b"\x00"

        job_bytes = (
            "SIZE 60 mm,45 mm\r\n"
            "BLINE 4 mm,1 mm\r\n"
            "DIRECTION 0,0\r\n"
            "CLS\r\n"
            "CIRCLE 20,20,60,4\r\n"
            'DMATRIX 120,40,180,180,x6,r0,"STOCK-6-COPIES"\r\n'
            "PRINT 2,3\r\n"
        ).encode("ascii")
        await _send(job_bytes)

        store = get_printer_store("tspl-stock-1")
        assert store is not None
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if store.list_jobs():
                break
            await asyncio.sleep(0.02)
        job = store.list_jobs()[-1]
        assert job.completeness == RenderCompleteness.COMPLETE, job.diagnostics
        assert job.copies == 6
        assert (job.pages[0].width_px, job.pages[0].height_px) == (720, 540)
        assert {b.text for b in decode_barcodes_from_png(job.pages[0].png_bytes)} == {
            "STOCK-6-COPIES"
        }

        # Stock depleted (6 - 6 = 0) -> <ESC>!? must immediately report paper-out bit (0x04)
        st_after = await _send(b"\x1b!?", expect=1)
        assert (st_after[0] & 0x04) != 0, f"Expected paper-out bit 0x04, got 0x{st_after[0]:02x}"

        # BLINE parser persistence verified across parsed job state
        parsed = parse_tspl(job_bytes)
        assert parsed.final_state.bline_mm == pytest.approx(4.0)
        assert parsed.final_state.bline_offset_mm == pytest.approx(1.0)


@requires_printing
def test_tspl_malformed_clipped_and_oversized_shape_diagnostics() -> None:
    """Malformed operands, clipping, and oversized rasters emit explicit diagnostics."""
    bad_tspl = (
        "SIZE 50 mm,50 mm\r\n"
        "CLS\r\n"
        "CIRCLE 10,10,-5,2\r\n"
        "ELLIPSE 10,10,50,0,2\r\n"
        "DIAGONAL 10,10,50,50,0\r\n"
        'DMATRIX 10,10,80,80,r45,"BAD-ROT"\r\n'
        'DMATRIX 10,10,80,80,z9,"BAD-OPT"\r\n'
        "CIRCLE 360,360,80,4\r\n"
        "PRINT 1,1\r\n"
    ).encode("ascii")
    media = MediaConfig(name="50x50", width_mm=50.0, height_mm=50.0, dpmm=8.0)
    pages, diags, comp, _ = PillowTsplBackend().render(bad_tspl, media)
    assert comp == RenderCompleteness.PARTIAL
    assert len(pages) == 1
    assert pages[0].clipped is True
    codes = [d.code for d in diags]
    assert codes.count("UNSUPPORTED_COMMAND") == 5
    assert "CONTENT_CLIPPED" in codes

    # Oversized circle & DMATRIX pre-allocation guard
    huge_tspl = (
        "SIZE 50 mm,50 mm\r\n"
        "CLS\r\n"
        "CIRCLE 0,0,5000,4\r\n"
        'DMATRIX 0,0,200,200,x32,"TOO-BIG-FOR-TINY-LIMIT"\r\n'
        "PRINT 1,1\r\n"
    ).encode("ascii")
    tiny = SecurityLimits(max_pixels=200_000)
    _, h_diags, _, _ = PillowTsplBackend().render(huge_tspl, media, limits=tiny)
    assert any(d.code == "RASTER_TOO_LARGE" and d.command == "CIRCLE" for d in h_diags)
    assert any(d.code == "RASTER_TOO_LARGE" and d.command == "DMATRIX" for d in h_diags)


@requires_printing
def test_tspl_post_render_fault_injection_not_clobbered() -> None:
    """Regression: injecting COVER_OPEN right after job completion must never be overwritten."""
    cfg = EngineConfig(
        seed=77,
        devices=[
            DeviceConfig(
                id="tspl-race-reg",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0},
            )
        ],
    )
    job_bytes = b"SIZE 50 mm,70 mm\r\nCLS\r\nBOX 10,10,100,100,2\r\nPRINT 1,1\r\n"
    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("tspl-race-reg")
        store = get_printer_store("tspl-race-reg")
        assert store is not None
        pa = PrintAssertions(store, device_id="tspl-race-reg")

        for idx in range(1, 16):
            sim.set_state("tspl-race-reg", {"printer_status": PrinterStatus.READY.value})
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(job_bytes)
            pa.wait_for_jobs(idx, timeout=5.0)
            # Inject fault immediately upon job visibility before handle_frame finishes unwinding
            sim.set_state("tspl-race-reg", {"printer_status": PrinterStatus.COVER_OPEN.value})
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(b"\x1b!?")
                reply = sock.recv(1)
            assert reply == b"\x01", f"Iteration {idx}: COVER_OPEN clobbered (got {reply!r})"
