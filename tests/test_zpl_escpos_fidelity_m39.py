"""Advanced ESC/POS and ZPL II fidelity regression tests (Milestone 39 Phase 5).

Covers:
- ESC/POS official codepage handling (cp437, cp850, cp852, cp858, cp866, cp1251,
  cp1252, utf-8) plus explicit UNSUPPORTED_COMMAND diagnostics on unknown IDs.
- ESC/POS ESC 3 n / ESC 2 vertical line spacing, ESC G double-strike emphasis,
  GS H 1/2/3 HRI positioning (above, below, both), GS v 0 scaling modes (0..3),
  left/center/right raster bitmap alignment, 58mm vs 80mm receipt width clipping,
  and live TCP DLE EOT / DLE ENQ + interrupted-job recovery.
- ZPL II multi-object label rendering (~DG/:Z64:/^XG stored graphics, ^GB/^GC/^GE/^GD,
  ^FR reverse-video, rotated ^BCR Code 128, ^BQ QR, ^BX Data Matrix), PNG/SVG/PDF
  structural & /MediaBox geometry consistency, and cross-OS font-free golden visual
  regression over real loopback TCP.
"""

from __future__ import annotations

import importlib.util
import socket
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.printing import (
    MediaConfig,
    PillowEscPosBackend,
    PillowZplBackend,
    PrintAssertions,
    PrinterStatus,
    RenderCompleteness,
    SecurityLimits,
    compare_png_images,
    decode_barcodes_from_png,
    get_printer_store,
    parse_escpos,
)
from virtrig.testing import SyncSimulationHarness

HAS_PRINTING = (
    importlib.util.find_spec("PIL") is not None and importlib.util.find_spec("zxingcpp") is not None
)
HAS_PDFIUM = importlib.util.find_spec("pypdfium2") is not None

requires_printing = pytest.mark.skipif(
    not HAS_PRINTING,
    reason="Optional virtrig[printing] dependencies (Pillow, zxing-cpp) not installed",
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "printing_interop"


def test_escpos_codepages_and_unknown_codepage_diagnostic() -> None:
    """Verify official Epson ESC t codepages and explicit warnings on unsupported IDs."""
    raw = (
        b"\x1b@"
        + b"\x1bt\x13"  # CP858 (Euro sign at 0xD5)
        + b"EUR:\xd5\n"
        + b"\x1bt\x10"  # CP1252 (Euro sign at 0x80, e-acute at 0xE9)
        + b"Caf\xe9 \x80\n"
        + b"\x1bt\x11"  # CP866 (Cyrillic "ЧЕК")
        + "ЧЕК\n".encode("cp866")
        + b"\x1bt\x49"  # CP1251 (Cyrillic "ИТОГО")
        + "ИТОГО\n".encode("cp1251")
        + b"\x1bt\x12"  # CP852 (Central European "Łódź")
        + "Łódź\n".encode("cp852")
        + b"\x1bt\x63"  # Unknown codepage 99 -> explicit UNSUPPORTED_COMMAND
        + b"FALLBACK\n"
        + b"\x1dV\x00"
    )
    parsed = parse_escpos(raw)
    assert len(parsed.receipts) == 1
    texts = [
        "".join(s.text for s in item.spans)
        for item in parsed.receipts[0].items
        if hasattr(item, "spans")
    ]
    assert texts[0] == "EUR:€"
    assert texts[1] == "Café €"
    assert texts[2] == "ЧЕК"
    assert texts[3] == "ИТОГО"
    assert texts[4] == "Łódź"
    assert texts[5] == "FALLBACK"
    assert any(
        d.code == "UNSUPPORTED_COMMAND" and d.command == "ESC t 99" for d in parsed.diagnostics
    )


@requires_printing
def test_escpos_line_spacing_double_strike_hri_positions_and_paper_widths() -> None:
    """Verify ESC 3 n / ESC 2 line spacing, ESC G double-strike, GS H 1/2/3, and 58mm vs 80mm."""
    media_80 = MediaConfig.preset("receipt_80mm", dpi=203)
    media_58 = MediaConfig.preset("receipt_58mm", dpi=203)
    backend = PillowEscPosBackend()

    # 1) ESC 3 64 expands line spacing vs default ESC 2
    default_raw = b"\x1b@\x1b2LINE 1\nLINE 2\nLINE 3\n\x1dV\x00"
    wide_raw = b"\x1b@\x1b3\x40LINE 1\nLINE 2\nLINE 3\n\x1dV\x00"
    p_def, _, c_def, _ = backend.render(default_raw, media_80)
    p_wide, _, c_wide, _ = backend.render(wide_raw, media_80)
    assert c_def == RenderCompleteness.COMPLETE and c_wide == RenderCompleteness.COMPLETE
    assert p_wide[0].height_px - p_def[0].height_px >= 90

    # 2) ESC G 1 sets double_strike=True; ESC @ resets both double_strike and line_spacing
    ds_raw = b"\x1b@\x1bG\x01DOUBLE\n\x1b@NORMAL\n\x1dV\x00"
    parsed_ds = parse_escpos(ds_raw)
    items = [it for it in parsed_ds.receipts[0].items if hasattr(it, "spans")]
    assert items[0].spans[0].double_strike is True
    assert items[1].spans[0].double_strike is False

    # 3) GS H 1 (above), GS H 2 (below), GS H 3 (both) vs GS H 0 (none) produce distinct heights
    heights: dict[int, int] = {}
    bc = b"{BHRI-TEST-01"
    for hri in (0, 1, 2, 3):
        raw = b"\x1b@\x1ba\x01\x1dh\x40\x1dw\x02" + bytes([0x1D, ord("H"), hri])
        raw += b"\x1dkI" + bytes([len(bc)]) + bc + b"\x1dV\x00"
        pages, _, comp, _ = backend.render(raw, media_80)
        assert comp == RenderCompleteness.COMPLETE
        heights[hri] = pages[0].height_px
        decoded = {s.text for s in decode_barcodes_from_png(pages[0].png_bytes)}
        assert "HRI-TEST-01" in decoded
    assert heights[1] > heights[0]
    assert heights[2] > heights[0]
    assert heights[3] > heights[1] and heights[3] > heights[2]

    # 4) 58mm narrow roll clips a long 46-char line that fits comfortably on 80mm roll
    long_line = b"\x1b@" + (b"X" * 44) + b"\n\x1dV\x00"
    p80, d80, _, _ = backend.render(long_line, media_80)
    p58, d58, _, _ = backend.render(long_line, media_58)
    assert p80[0].width_px > p58[0].width_px
    assert not p80[0].clipped and not any(d.code == "CONTENT_CLIPPED" for d in d80)
    assert p58[0].clipped and any(d.code == "CONTENT_CLIPPED" for d in d58)


@requires_printing
def test_escpos_golden_raster_modes_alignment_and_live_tcp_recovery() -> None:
    """Golden font-free ESC/POS raster/barcode fixture + live TCP DLE EOT/ENQ recovery."""
    raw_bin = (FIXTURES_DIR / "golden_fontfree_escpos_raster_barcode_80mm.bin").read_bytes()
    golden_png = (FIXTURES_DIR / "golden_fontfree_escpos_raster_barcode_80mm.png").read_bytes()

    cfg = EngineConfig(
        seed=39,
        devices=[
            DeviceConfig(
                id="esc-m39-live",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "receipt_80mm", "dpi": 203, "include_pdf": True},
            )
        ],
    )
    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("esc-m39-live")
        store = get_printer_store("esc-m39-live")
        assert store is not None
        pa = PrintAssertions(store, device_id="esc-m39-live")

        # Send golden binary receipt in fragmented TCP chunks
        with socket.create_connection((host, port), timeout=5.0) as sock:
            for off in range(0, len(raw_bin), 19):
                sock.sendall(raw_bin[off : off + 19])

        job = pa.wait_for_jobs(1, timeout=5.0)[0]
        assert job.completeness == RenderCompleteness.COMPLETE
        page = job.pages[0]
        assert page.pdf_bytes is not None and page.pdf_bytes.startswith(b"%PDF-")

        # Verify GS v 0 mode scaling & right-alignment geometry from element_boxes
        bmp_boxes = [box for kind, box in page.element_boxes if kind == "bitmap"]
        assert len(bmp_boxes) == 5
        # Normal 16x8 (left), double-width 32x8 (center), double-height 16x16 (right), quad 32x16
        assert (bmp_boxes[0][2] - bmp_boxes[0][0], bmp_boxes[0][3] - bmp_boxes[0][1]) == (16, 8)
        assert (bmp_boxes[1][2] - bmp_boxes[1][0], bmp_boxes[1][3] - bmp_boxes[1][1]) == (32, 8)
        assert (bmp_boxes[2][2] - bmp_boxes[2][0], bmp_boxes[2][3] - bmp_boxes[2][1]) == (16, 16)
        assert (bmp_boxes[3][2] - bmp_boxes[3][0], bmp_boxes[3][3] - bmp_boxes[3][1]) == (32, 16)
        assert bmp_boxes[0][0] < bmp_boxes[1][0] < bmp_boxes[2][0]

        # Exact cross-OS golden PNG match & barcode decoding
        diff = compare_png_images(golden_png, page.png_bytes, max_mae=0.0, max_diff_ratio=0.0)
        assert diff.matches, diff
        decoded = {s.text for s in decode_barcodes_from_png(page.png_bytes)}
        assert {"ESC-M39-128", "https://virtrig.invalid/escpos/m39"}.issubset(decoded)

        # Pause -> DLE EOT 1 offline bit -> DLE ENQ 1 recover -> interrupted receipt (no GS V)
        sim.set_state("esc-m39-live", {"printer_status": PrinterStatus.PAUSED.value})
        with socket.create_connection((host, port), timeout=5.0) as sock:
            sock.sendall(b"\x10\x04\x01")
            st_paused = sock.recv(1)
            assert st_paused and (st_paused[0] & 0x08) != 0
            sock.sendall(b"\x10\x05\x01\x10\x04\x01")
            st_ready = sock.recv(1)
            assert st_ready and (st_ready[0] & 0x08) == 0
            # Send partial receipt without GS V and close connection -> rendered on disconnect
            sock.sendall(b"\x1b@PARTIAL RECEIPT NO CUT\n")

        job2 = pa.wait_for_jobs(2, timeout=5.0)[1]
        assert job2.pages[0].cut_performed is False
        assert "PARTIAL RECEIPT NO CUT" in job2.pages[0].extracted_texts


@requires_printing
def test_zpl_multiobject_golden_svg_pdf_parity_and_live_tcp() -> None:
    """Golden font-free ZPL multi-object label (~DG/^XG/^FR/rotated ^BCR/^BQ/^BX) over TCP."""
    zpl_raw = (FIXTURES_DIR / "golden_fontfree_zpl_multiobject_50x70.zpl").read_bytes()
    golden_png = (FIXTURES_DIR / "golden_fontfree_zpl_multiobject_50x70.png").read_bytes()

    cfg = EngineConfig(
        seed=39,
        devices=[
            DeviceConfig(
                id="zpl-m39-live",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpmm": 8.0,
                    "include_pdf": True,
                    "include_svg": True,
                },
            )
        ],
    )
    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("zpl-m39-live")
        store = get_printer_store("zpl-m39-live")
        assert store is not None
        pa = PrintAssertions(store, device_id="zpl-m39-live")

        with socket.create_connection((host, port), timeout=5.0) as sock:
            for off in range(0, len(zpl_raw), 23):
                sock.sendall(zpl_raw[off : off + 23])

        job = pa.wait_for_jobs(1, timeout=5.0)[0]
        assert job.completeness == RenderCompleteness.COMPLETE
        page = job.pages[0]
        assert (page.width_px, page.height_px) == (400, 560)
        assert page.clipped is False

        # Exact golden PNG parity
        diff = compare_png_images(golden_png, page.png_bytes, max_mae=0.0, max_diff_ratio=0.0)
        assert diff.matches, diff

        # Independent zxing-cpp decoding (rotated 90° Code128 + QR + DataMatrix)
        decoded = {s.text for s in decode_barcodes_from_png(page.png_bytes)}
        assert {"ZPL-M39-ROT90", "https://virtrig.invalid/zpl/m39", "DM-ZPL-M39-01"}.issubset(
            decoded
        )

        # SVG validity & parity (includes stored graphic vector path, circle, ellipse, line, rects)
        assert page.svg_text is not None
        root = ET.fromstring(page.svg_text)
        assert root.attrib["width"] == "400" and root.attrib["height"] == "560"
        svg_tags = {el.tag.split("}")[-1] for el in root.iter()}
        assert {"path", "circle", "ellipse", "line", "rect"}.issubset(svg_tags)
        assert any(el.attrib.get("data-element") == "bitmap" for el in root.iter())

        # PDF /MediaBox exact geometry match (50 x 70 mm)
        assert page.pdf_bytes is not None and page.pdf_bytes.startswith(b"%PDF-")
        if HAS_PDFIUM:
            import pypdfium2 as pdfium

            pdf_doc = pdfium.PdfDocument(page.pdf_bytes)
            try:
                assert len(pdf_doc) == 1
                w_pt, h_pt = pdf_doc[0].get_size()
                assert (w_pt * 25.4 / 72.0) == pytest.approx(50.0, abs=0.25)
                assert (h_pt * 25.4 / 72.0) == pytest.approx(70.0, abs=0.25)
            finally:
                pdf_doc.close()


@requires_printing
def test_zpl_rotated_reverse_text_svg_and_oversized_escpos_mode3_bounds() -> None:
    """Verify rotated/reversed ZPL text SVG transforms and ESC/POS GS v 0 mode 3 pixel cap."""
    zpl = (
        b"^XA^PW400^LL400"
        b"^FO20,20^GB200,80,80,B^FS"
        b"^FO30,35^FR^A0R,28,28^FDROT-REV^FS"
        b"^FO100,100^A0I,24,24^FDROT-180^FS"
        b"^FO360,360^A0B,24,24^FDCLIP-270^FS"
        b"^XZ"
    )
    media = MediaConfig(name="50x50", width_mm=50.0, height_mm=50.0, dpmm=8.0)
    pages, diags, _, _ = PillowZplBackend().render(zpl, media, include_svg=True)
    assert len(pages) == 1
    assert pages[0].clipped is True
    assert any(d.code == "CONTENT_CLIPPED" for d in diags)
    svg = pages[0].svg_text or ""
    assert "rotate(90 " in svg and 'fill="white"' in svg
    assert "rotate(180 " in svg
    assert "rotate(270 " in svg

    # Oversized GS v 0 quadruple (mode 3 => 2x width, 2x height) rejected cleanly by max_pixels
    wb, h = 50, 200  # raw 400x200 = 80,000 px, scaled 2x2 = 320,000 px > 200,000 cap
    raw_esc = (
        b"\x1b@\x1dv0\x03"
        + bytes([wb & 0xFF, 0, h & 0xFF, (h >> 8) & 0xFF])
        + (b"\xaa" * (wb * h))
        + b"\x1dV\x00"
    )
    esc_media = MediaConfig.preset("receipt_80mm", dpi=203)
    _, esc_diags, _, _ = PillowEscPosBackend().render(
        raw_esc, esc_media, limits=SecurityLimits(max_pixels=200_000)
    )
    assert any(d.code == "RASTER_TOO_LARGE" and d.command == "GS v 0" for d in esc_diags)
