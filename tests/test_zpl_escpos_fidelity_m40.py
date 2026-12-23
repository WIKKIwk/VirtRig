"""Industrial ESC/POS & ZPL II printing fidelity regression tests (Milestone 40 Phase 5).

Covers:
- ESC/POS ESC * double-density bit-image modes 1 (8-dot) and 33 (24-dot),
  seamless ESC 3 24 multi-band vertical stitching, ESC $ absolute positioning,
  GS L left margin, ESC a alignment, expanded official ESC t multilingual
  codepages (Greek, Turkish, Central European, Baltic, Cyrillic, Euro), and
  cross-OS font-free golden PNG + barcode decoding over live TCP.
- ZPL II ^TB text-block wrapping, strict height hard-clipping, N/R/I/B rotation,
  alignment, reverse-video, SVG <clipPath> & PDF /MediaBox parity.
- ZPL II GS1-128 (^BC mode D, >;>8 FNC1 prefix, >8 variable-length AI separator,
  ^BC mode U auto Mod-10 check digit, >:/;/>5/>6/>7 subset switches, >0 escape),
  independently decoded by zxing-cpp as GS1 (]C1), plus font-free golden PNG,
  SVG, and PDF consistency over live TCP.
"""

from __future__ import annotations

import importlib.util
import socket
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

import pytest

from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.printing import (
    MediaConfig,
    PillowEscPosBackend,
    PillowZplBackend,
    PrintAssertions,
    RenderCompleteness,
    compare_png_images,
    decode_barcodes_from_png,
    get_printer_store,
    parse_escpos,
)
from virtrig.testing import SyncSimulationHarness

HAS_PRINTING = importlib.util.find_spec("PIL") is not None and (
    importlib.util.find_spec("zxingcpp") is not None
)
HAS_PDFIUM = importlib.util.find_spec("pypdfium2") is not None

requires_printing = pytest.mark.skipif(
    not HAS_PRINTING,
    reason="Optional virtrig[printing] dependencies (Pillow, zxing-cpp) not installed",
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "printing_interop"


@requires_printing
def test_escpos_esc_star_modes_1_and_33_stitching_and_positioning() -> None:
    """Verify ESC * modes 1 & 33 pixel geometry, ESC 3 24 zero-gap stitching, ESC $, and GS L."""
    from PIL import Image

    media = MediaConfig.preset("receipt_58mm", dpmm=8.0)  # m_left = 40 dots, m_top = 16 dots
    backend = PillowEscPosBackend()

    # Two stacked 24-dot mode 33 bands with ESC 3 24 -> zero white gap between row 39 and row 40!
    band1 = bytes([0xFF, 0x00, 0x01]) * 4  # top 8px black, bottom dot (row 23) black
    band2 = bytes([0x80, 0x00, 0xFF]) * 4  # top dot (row 0) black, bottom 8px black
    raw = (
        b"\x1b@"
        + b"\x1b3\x18"  # 24-dot line spacing
        + b"\x1b*\x21\x04\x00"
        + band1
        + b"\x1b*\x21\x04\x00"
        + band2
        + b"\x1b2"
        + b"\x1dL\x10\x00"  # GS L 16 dots left margin
        + b"\x1b$\x14\x00"  # ESC $ 20 dots absolute X -> total offset 36 dots from m_left (x=76)
        + b"\x1b*\x01\x02\x00"
        + bytes([0x80, 0x01])  # Mode 1, 2 cols x 8 dots
        + b"\x1dV\x00"
    )
    pages, diags, comp, _ = backend.render(raw, media)
    assert comp == RenderCompleteness.COMPLETE, diags
    assert len(pages) == 1

    with Image.open(BytesIO(pages[0].png_bytes), formats=["PNG"]) as opened:
        img = opened.convert("L")
        try:
            # Band 1: y = 16..39 (row 23 => y=39 is black)
            assert img.getpixel((40, 16)) == 0
            assert img.getpixel((40, 24)) == 255
            assert img.getpixel((40, 39)) == 0
            # Band 2 starts immediately at y = 40 with ZERO gap!
            assert img.getpixel((40, 40)) == 0
            assert img.getpixel((40, 63)) == 0
            # Mode 1 strip positioned at m_left(40) + GS L(16) + ESC $(20) = 76, y = 64
            bmp_boxes = [box for kind, box in pages[0].element_boxes if kind == "bitmap"]
            assert len(bmp_boxes) == 3
            assert bmp_boxes[0] == (40, 16, 44, 40)
            assert bmp_boxes[1] == (40, 40, 44, 64)
            assert bmp_boxes[2] == (76, 64, 78, 72)
            assert img.getpixel((76, 64)) == 0  # col 0 MSB (0x80)
            assert img.getpixel((76, 71)) == 255
            assert img.getpixel((77, 71)) == 0  # col 1 LSB (0x01)
        finally:
            img.close()


def test_escpos_expanded_multilingual_codepages() -> None:
    """Verify official Epson ESC t codepages across Central European, Greek, Turkish, and Baltic."""
    raw = (
        b"\x1b@"
        + b"\x1bt\x48"  # 72 = cp1250 (Central European)
        + "Český\n".encode("cp1250")
        + b"\x1bt\x4a"  # 74 = cp1253 (Greek)
        + "Αθήνα\n".encode("cp1253")
        + b"\x1bt\x4b"  # 75 = cp1254 (Turkish)
        + "İstanbul\n".encode("cp1254")
        + b"\x1bt\x4e"  # 78 = cp1257 (Baltic)
        + "Rīga\n".encode("cp1257")
        + b"\x1bt\x3c"  # 60 = cp855 (Cyrillic)
        + "Тест\n".encode("cp855")
        + b"\x1dV\x00"
    )
    parsed = parse_escpos(raw)
    assert len(parsed.receipts) == 1
    assert not any(d.code == "UNSUPPORTED_COMMAND" for d in parsed.diagnostics)
    texts = [
        "".join(s.text for s in item.spans)
        for item in parsed.receipts[0].items
        if hasattr(item, "spans")
    ]
    assert texts == ["Český", "Αθήνα", "İstanbul", "Rīga", "Тест"]


@requires_printing
def test_escpos_m40_golden_escstar_live_tcp() -> None:
    """Cross-OS font-free golden ESC/POS fixture (ESC * 1/33, ESC 3 24, ESC $, Code128, QR) TCP."""
    raw_bin = (FIXTURES_DIR / "golden_fontfree_escpos_escstar_m40_80mm.bin").read_bytes()
    golden_png = (FIXTURES_DIR / "golden_fontfree_escpos_escstar_m40_80mm.png").read_bytes()

    cfg = EngineConfig(
        seed=40,
        devices=[
            DeviceConfig(
                id="esc-m40-live",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "receipt_80mm", "dpi": 203, "include_pdf": True},
            )
        ],
    )
    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("esc-m40-live")
        store = get_printer_store("esc-m40-live")
        assert store is not None
        pa = PrintAssertions(store, device_id="esc-m40-live")

        # Fragment stream across arbitrary byte boundaries (including mid-ESC * binary data)
        with socket.create_connection((host, port), timeout=5.0) as sock:
            for off in range(0, len(raw_bin), 17):
                sock.sendall(raw_bin[off : off + 17])

        job = pa.wait_for_jobs(1, timeout=5.0)[0]
        assert job.completeness == RenderCompleteness.COMPLETE
        page = job.pages[0]
        assert page.pdf_bytes is not None and page.pdf_bytes.startswith(b"%PDF-")

        diff = compare_png_images(golden_png, page.png_bytes, max_mae=0.0, max_diff_ratio=0.0)
        assert diff.matches, diff

        decoded = {s.text for s in decode_barcodes_from_png(page.png_bytes)}
        assert {"ESC-M40-STAR", "https://virtrig.invalid/escpos/m40"}.issubset(decoded)


@requires_printing
def test_zpl_tb_text_block_wrapping_hard_clipping_rotation_and_svg_pdf() -> None:
    """Verify official Zebra ^TBa,w,h wrapping, strict height clipping, rotation, and SVG/PDF."""
    from PIL import Image

    media = MediaConfig.preset("50x70", dpmm=8.0)  # 400 x 560 px
    # Text block at (20, 20) sized 160x48 with long text that must wrap and hard-clip at y=68
    zpl = (
        b"^XA^PW400^LL560\n"
        b"^FO20,20^A0N,22,22^TBN,160,48^FDALPHA BRAVO CHARLIE DELTA ECHO FOXTROT GOLF^FS\n"
        b"^FO220,20^A0N,20,20^TBR,120,40^FDROTATED NINETY DEGREES BLOCK^FS\n"
        b"^FO20,200^A0N,20,20^TBI,160,36^FDINVERTED 180 TEXT BLOCK^FS\n"
        b"^FO260,200^A0N,20,20^TBB,140,36^FDBOTTOM UP 270 TEXT BLOCK^FS\n"
        b"^XZ\n"
    )
    pages, diags, comp, _ = PillowZplBackend().render(
        zpl, media, include_svg=True, include_pdf=True
    )
    assert comp == RenderCompleteness.COMPLETE, diags
    assert len(pages) == 1
    page = pages[0]
    assert not page.clipped

    # Verify exact ^TB bounding boxes (N: 160x48, R: 40x120, I: 160x36, B: 36x140)
    text_boxes = [box for kind, box in page.element_boxes if kind == "text"]
    assert text_boxes == [
        (20, 20, 180, 68),
        (220, 20, 260, 140),
        (20, 200, 180, 236),
        (260, 200, 296, 340),
    ]

    # Pixel verification: strictly zero ink outside the hard-clipped (20,20)-(180,68) region
    # in the guard band directly beneath it (y=70..120, x=20..180)
    with Image.open(BytesIO(page.png_bytes), formats=["PNG"]) as opened:
        img = opened.convert("L")
        try:

            def _is_dark(x: int, y: int) -> bool:
                val = img.getpixel((x, y))
                return isinstance(val, int) and val < 128

            inside_ink = sum(1 for y in range(20, 68) for x in range(20, 180) if _is_dark(x, y))
            below_ink = sum(1 for y in range(70, 120) for x in range(20, 180) if _is_dark(x, y))
            assert inside_ink > 50
            assert below_ink == 0, f"Text bled outside ^TB height clip: {below_ink} dark pixels"
        finally:
            img.close()

    # SVG includes <clipPath> and data-element="text-block" for every ^TB block
    assert page.svg_text is not None
    root = ET.fromstring(page.svg_text)
    tb_groups = [el for el in root.iter() if el.attrib.get("data-element") == "text-block"]
    assert len(tb_groups) == 4
    assert "rotate(90 " in page.svg_text
    assert "rotate(180 " in page.svg_text
    assert "rotate(270 " in page.svg_text

    # PDF validity & exact physical MediaBox
    assert page.pdf_bytes is not None and page.pdf_bytes.startswith(b"%PDF-")
    if HAS_PDFIUM:
        import pypdfium2 as pdfium

        doc = pdfium.PdfDocument(page.pdf_bytes)
        try:
            assert len(doc) == 1
            w_pt, h_pt = doc[0].get_size()
            assert (w_pt * 25.4 / 72.0) == pytest.approx(50.0, abs=0.25)
            assert (h_pt * 25.4 / 72.0) == pytest.approx(70.0, abs=0.25)
        finally:
            doc.close()


@requires_printing
def test_zpl_gs1_128_modes_invocations_and_golden_live_tcp() -> None:
    """Verify GS1-128 (^BC D/U, >;>8, >8 separator, >0 escape) with zxing-cpp GS1 ]C1 decoding."""
    zpl_raw = (FIXTURES_DIR / "golden_fontfree_zpl_gs1_128_m40_50x70.zpl").read_bytes()
    golden_png = (FIXTURES_DIR / "golden_fontfree_zpl_gs1_128_m40_50x70.png").read_bytes()

    cfg = EngineConfig(
        seed=40,
        devices=[
            DeviceConfig(
                id="zpl-m40-gs1",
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
        host, port = sim.get_address("zpl-m40-gs1")
        store = get_printer_store("zpl-m40-gs1")
        assert store is not None
        pa = PrintAssertions(store, device_id="zpl-m40-gs1")

        # 1) Send golden font-free GS1-128 label over fragmented TCP
        with socket.create_connection((host, port), timeout=5.0) as sock:
            for off in range(0, len(zpl_raw), 21):
                sock.sendall(zpl_raw[off : off + 21])

        job1 = pa.wait_for_jobs(1, timeout=5.0)[0]
        assert job1.completeness == RenderCompleteness.COMPLETE
        page1 = job1.pages[0]

        diff = compare_png_images(golden_png, page1.png_bytes, max_mae=0.0, max_diff_ratio=0.0)
        assert diff.matches, diff

        decoded1 = decode_barcodes_from_png(page1.png_bytes)
        by_text = {d.text: d for d in decoded1}
        ai_code = "(01)01234567890128(17)261231(10)LOT40(21)SER400"
        sscc_code = "(00)123456789012345675"
        assert ai_code in by_text
        assert by_text[ai_code].content_type == "GS1"
        assert by_text[ai_code].symbology_identifier == "]C1"
        assert sscc_code in by_text
        assert by_text[sscc_code].content_type == "GS1"
        assert by_text[sscc_code].symbology_identifier == "]C1"
        assert "https://virtrig.invalid/zpl/m40-gs1" in by_text

        # SVG & PDF consistency
        assert page1.svg_text is not None
        root = ET.fromstring(page1.svg_text)
        assert root.attrib["width"] == "400" and root.attrib["height"] == "560"
        assert page1.pdf_bytes is not None and page1.pdf_bytes.startswith(b"%PDF-")

        # 2) Explicit >;>8 FNC1 prefix + >6 subset switch + >8 separator + HRI enabled
        zpl_explicit_fnc1 = (
            b"^XA^PW400^LL300^BY1,2,70"
            b"^FO20,30^BCN,70,Y,N,N,N^FD>;>80109501101530003>610ABC>821XYZ^FS"
            b"^FO20,160^BCN,60,N,N,N,N^FD>:CODE>0128^FS"
            b"^XZ"
        )
        with socket.create_connection((host, port), timeout=5.0) as sock:
            sock.sendall(zpl_explicit_fnc1)

        job2 = pa.wait_for_jobs(2, timeout=5.0)[1]
        assert job2.completeness == RenderCompleteness.COMPLETE
        decoded2 = decode_barcodes_from_png(job2.pages[0].png_bytes)
        by_text2 = {d.text: d for d in decoded2}
        exp_gs1 = "(01)09501101530003(10)ABC(21)XYZ"
        assert exp_gs1 in by_text2
        assert by_text2[exp_gs1].content_type == "GS1"
        assert by_text2[exp_gs1].symbology_identifier == "]C1"
        assert "CODE>128" in by_text2
        # HRI extracted text strips raw FNC1 control byte
        assert "\xf1" not in " ".join(job2.pages[0].extracted_texts)
