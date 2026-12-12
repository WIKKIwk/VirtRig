"""Independent print-rendering geometry fidelity, synthetic industrial label, and inspector tests.

Measures rendered output independently from raw PNG pixels, PDFium ``/MediaBox``
page sizes, and ``zxing-cpp`` barcode decoding rather than trusting internal
layout calculations.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from io import BytesIO

import pytest

pytest.importorskip("PIL")
pytest.importorskip("zxingcpp")

from PIL import Image

from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, TransportConfig
from virtrig.printing import (
    DiagnosticSeverity,
    MediaConfig,
    PillowEscPosBackend,
    PillowZplBackend,
    PrintAssertions,
    PrinterStatus,
    PrintJob,
    PrintJobInspectorServer,
    PrintJobStore,
    RenderCompleteness,
    RenderDiagnostic,
    RenderedPage,
    decode_barcodes_from_png,
    get_printer_store,
)

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _scan_ink_bbox(png_bytes: bytes, threshold: int = 128) -> tuple[int, int, int, int] | None:
    """Scan PNG pixels (< threshold) and return ``(min_x, min_y, max_x+1, max_y+1)``."""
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


def _scan_row_runs(png_bytes: bytes, y: int, threshold: int = 128) -> list[tuple[bool, int]]:
    """Return ``(is_black, run_width_px)`` runs along horizontal scanline ``y``."""
    with Image.open(BytesIO(png_bytes)) as im:
        gray = im.convert("L")
        w, _ = gray.size
        buf = gray.tobytes()
        row_off = y * w
        runs: list[tuple[bool, int]] = []
        cur = buf[row_off] < threshold
        cnt = 1
        for x in range(1, w):
            val = buf[row_off + x] < threshold
            if val == cur:
                cnt += 1
            else:
                runs.append((cur, cnt))
                cur, cnt = val, 1
        runs.append((cur, cnt))
        return runs


def _scan_col_runs(png_bytes: bytes, x: int, threshold: int = 128) -> list[tuple[bool, int]]:
    """Return ``(is_black, run_height_px)`` runs along vertical scanline ``x``."""
    with Image.open(BytesIO(png_bytes)) as im:
        gray = im.convert("L")
        w, h = gray.size
        buf = gray.tobytes()
        runs: list[tuple[bool, int]] = []
        cur = buf[x] < threshold
        cnt = 1
        for y in range(1, h):
            val = buf[y * w + x] < threshold
            if val == cur:
                cnt += 1
            else:
                runs.append((cur, cnt))
                cur, cnt = val, 1
        runs.append((cur, cnt))
        return runs


class TestIndependentRenderingGeometryFidelity:
    def test_nominal_dpi_vs_native_dpmm_and_pdf_mediabox_exactness(self) -> None:
        pypdfium2 = pytest.importorskip("pypdfium2")
        backend = PillowZplBackend()

        cases = [
            (MediaConfig.preset("50x70", dpmm=8.0), (400, 560), (50.0, 70.0), 0.01),
            (MediaConfig.preset("100x150", dpmm=8.0), (800, 1200), (100.0, 150.0), 0.01),
            (MediaConfig.preset("100x150", dpmm=12.0), (1200, 1800), (100.0, 150.0), 0.01),
            (MediaConfig.preset("100x150", dpi=203), (799, 1199), (100.0, 150.0), 0.06),
            (MediaConfig.preset("100x150", dpi=300), (1181, 1772), (100.0, 150.0), 0.05),
        ]
        for media, exp_px, exp_mm, tol_mm in cases:
            pages, _, comp, _ = backend.render(
                b"^XA^FO10,10^GB20,20,2^FS^XZ", media, include_pdf=True
            )
            assert comp == RenderCompleteness.COMPLETE
            page = pages[0]
            assert (page.width_px, page.height_px) == exp_px
            assert page.pdf_bytes is not None

            with Image.open(BytesIO(page.png_bytes)) as im:
                assert im.size == exp_px

            doc = pypdfium2.PdfDocument(page.pdf_bytes)
            try:
                w_pt, h_pt = doc[0].get_size()
            finally:
                doc.close()
            actual_w_mm = w_pt * 25.4 / 72.0
            actual_h_mm = h_pt * 25.4 / 72.0
            assert abs(actual_w_mm - exp_mm[0]) <= tol_mm
            assert abs(actual_h_mm - exp_mm[1]) <= tol_mm

    def test_zpl_box_label_home_bitmap_and_white_erase_exact_pixels(self) -> None:
        media = MediaConfig.preset("50x70", dpmm=8.0)
        backend = PillowZplBackend()

        # 1. Exact box position & dimensions (0-dot error)
        p_box = backend.render(b"^XA^FO40,60^GB120,80,4,B^FS^XZ", media)[0][0]
        assert _scan_ink_bbox(p_box.png_bytes) == (40, 60, 160, 140)

        # 2. Label home offset (^LH15,25 + ^FO40,60 -> 55,85)
        p_lh = backend.render(b"^XA^LH15,25^FO40,60^GB120,80,4,B^FS^XZ", media)[0][0]
        assert _scan_ink_bbox(p_lh.png_bytes) == (55, 85, 175, 165)

        # 3. White-erase box (^GB...,W) knocks out black background cleanly
        p_w = backend.render(b"^XA^FO40,60^GB100,100,100,B^FS^FO60,80^GB60,60,60,W^FS^XZ", media)[
            0
        ][0]
        with Image.open(BytesIO(p_w.png_bytes)) as im:
            g = im.convert("L")
            assert g.getpixel((45, 65)) == 0  # Outer black border preserved
            assert g.getpixel((90, 110)) == 255  # Inner white-erased center

        # 4. Monochrome ^GFA bitmap exact pixel placement
        p_gf = backend.render(b"^XA^FO30,50^GFA,8,8,2,FFFFFFFFFFFFFFFF^FS^XZ", media)[0][0]
        assert _scan_ink_bbox(p_gf.png_bytes) == (30, 50, 46, 54)

    def test_zpl_barcode_origin_module_width_baseline_and_rotation_accuracy(self) -> None:
        media = MediaConfig.preset("50x70", dpmm=8.0)
        backend = PillowZplBackend()

        # 1. ^FO30,100 ^BY2 ^BCN,60,N -> first bar starts at exact X=30, Y=100, height=60, mod=2px
        p_fo = backend.render(b"^XA^BY2,3,60^FO30,100^BCN,60,N,N,N^FDABC123^FS^XZ", media)[0][0]
        bb = _scan_ink_bbox(p_fo.png_bytes)
        assert bb is not None
        assert bb[0] == 30 and bb[1] == 100 and (bb[3] - bb[1]) == 60
        runs = _scan_row_runs(p_fo.png_bytes, 130)
        black_runs = [cnt for is_b, cnt in runs if is_b]
        white_inner = [cnt for is_b, cnt in runs[1:-1] if not is_b]
        assert min(black_runs) == 2
        assert min(white_inner) == 2
        # Left quiet zone on label canvas = 30px >= 10X (20px)
        assert runs[0] == (False, 30)
        assert [d.text for d in decode_barcodes_from_png(p_fo.png_bytes)] == ["ABC123"]

        # 2. ^FT30,160 ^BY2 ^BCN,60,N -> bottom baseline at Y=160 -> top at Y=100 (0-dot error)
        p_ft = backend.render(b"^XA^BY2,3,60^FT30,160^BCN,60,N,N,N^FDABC123^FS^XZ", media)[0][0]
        assert _scan_ink_bbox(p_ft.png_bytes) == bb

        # 3. 90-degree rotated barcode (^BCR) swaps width & height and remains decodable
        p_rot = backend.render(b"^XA^BY2,3,60^FO80,40^BCR,60,N,N,N^FDABC123^FS^XZ", media)[0][0]
        bb_rot = _scan_ink_bbox(p_rot.png_bytes)
        assert bb_rot is not None
        assert bb_rot[0] == 80 and bb_rot[1] == 40
        assert (bb_rot[2] - bb_rot[0]) == 60  # Original bar height becomes horizontal width
        assert (bb_rot[3] - bb_rot[1]) == (bb[2] - bb[0])  # Original bar width becomes height
        col_runs = _scan_col_runs(p_rot.png_bytes, 110)
        assert min(cnt for is_b, cnt in col_runs if is_b) == 2
        assert [d.text for d in decode_barcodes_from_png(p_rot.png_bytes)] == ["ABC123"]

    def test_zpl_font_width_scaling_and_pixel_accurate_fb_wrapping(self) -> None:
        media = MediaConfig.preset("50x70", dpmm=8.0)
        backend = PillowZplBackend()

        # 1. Condensed font (^A0N,40,20 vs ^A0N,40,40) scales horizontally ~0.5x
        p_sq = backend.render(b"^XA^FO20,20^A0N,40,40^FDABCDEF^FS^XZ", media)[0][0]
        p_cond = backend.render(b"^XA^FO20,20^A0N,40,20^FDABCDEF^FS^XZ", media)[0][0]
        bb_sq = _scan_ink_bbox(p_sq.png_bytes)
        bb_cond = _scan_ink_bbox(p_cond.png_bytes)
        assert bb_sq is not None and bb_cond is not None
        ratio = (bb_cond[2] - bb_cond[0]) / (bb_sq[2] - bb_sq[0])
        assert 0.45 <= ratio <= 0.55

        # 2. Pixel-accurate ^FB wrapping keeps wide 'W' tokens inside block_width=200px
        p_fb, diags, comp, _ = backend.render(
            b"^XA^FO20,20^A0N,24,24^FB200,4,0,C^FDWWWWWWWWWWWWWWWWWW^FS^XZ", media
        )
        assert comp == RenderCompleteness.COMPLETE
        assert not diags
        bb_fb = _scan_ink_bbox(p_fb[0].png_bytes)
        assert bb_fb is not None
        assert (bb_fb[2] - bb_fb[0]) <= 200
        assert bb_fb[0] >= 20 and bb_fb[2] <= 220

    def test_escpos_wide_barcode_qr_and_bitmap_emit_clipping_diagnostics(self) -> None:
        media_58 = MediaConfig.preset("receipt_58mm", dpi=203)
        backend = PillowEscPosBackend()

        # Wide 1D barcode exceeding 384px printable width
        raw_bc = b"\x1b@\x1dw\x03\x1dh\x40\x1dk\x49\x10ABCDEFGHIJKLMNOP\n"
        pages_bc, diags_bc, _, _ = backend.render(raw_bc, media_58)
        assert pages_bc[0].clipped is True
        assert any(d.code == "CONTENT_CLIPPED" and "GS k" in (d.command or "") for d in diags_bc)

        # Wide QR exceeding 384px printable width
        payload = b"https://wikkiwk.github.io/VirtRig/hardware-hub/virtual-printing-lab/"
        slen = len(payload) + 3
        raw_qr = (
            b"\x1b@\x1d(k\x03\x00\x31\x43\x0c"
            + b"\x1d(k"
            + bytes([slen & 0xFF, (slen >> 8) & 0xFF])
            + b"\x31\x50\x30"
            + payload
            + b"\x1d(k\x03\x00\x31\x51\x30\n"
        )
        pages_qr, diags_qr, _, _ = backend.render(raw_qr, media_58)
        assert pages_qr[0].clipped is True
        assert any(d.code == "CONTENT_CLIPPED" and d.command == "GS ( k" for d in diags_qr)

        # Wide GS v 0 bitmap (56 bytes = 448px > 384px printable width)
        raw_bmp = b"\x1b@\x1dv0\x00\x38\x00\x02\x00" + (b"\xff" * 112)
        pages_bmp, diags_bmp, _, _ = backend.render(raw_bmp, media_58)
        assert pages_bmp[0].clipped is True
        assert any(d.code == "CONTENT_CLIPPED" and d.command == "GS v 0" for d in diags_bmp)

    def test_rendering_determinism_sha256_identical(self) -> None:
        media = MediaConfig.preset("50x70", dpmm=8.0)
        zpl = (
            b"^XA^FO16,16^GB368,528,3^FS^FO32,32^A0N,28,22^FDDETERMINISTIC^FS"
            b"^BY2,3,64^FO32,96^BCN,64,Y^FDDET-2026^FS^XZ"
        )
        backend = PillowZplBackend()
        digests = {
            hashlib.sha256(backend.render(zpl, media)[0][0].png_bytes).hexdigest() for _ in range(3)
        }
        assert len(digests) == 1


class TestSyntheticIndustrialLabelWorkloads:
    """Synthetic industrial labels: 50x70, 40x30, 100x150, rotated, copies, and boundary faults."""

    @staticmethod
    def _synthetic_logo_gf(x: int, y: int) -> str:
        # 16x8 synthetic striped/checker emblem (2 bytes/row * 8 rows = 16 bytes)
        rows = ["FFFF", "8001", "9FF9", "9009", "9009", "9FF9", "8001", "FFFF"]
        return f"^FO{x},{y}^GFA,16,16,2,{''.join(rows)}^FS"

    def test_50x70_product_label_with_logo_code128_and_qr(self) -> None:
        media = MediaConfig.preset("50x70", dpmm=8.0)
        zpl = (
            "^XA^CI28\n"
            "^FO12,12^GB376,536,3,B^FS\n"
            "^FO12,12^GB376,48,48,B^FS\n"
            "^FO24,24^FR^A0N,22,20^FDSYNTHETIC INDUSTRIAL PRODUCT^FS\n"
            + self._synthetic_logo_gf(352, 72)
            + "\n"
            "^FO24,72^A0N,20,20^FDSKU: SYN-VALVE-042^FS\n"
            "^FO24,104^A0N,18,18^FDBATCH: B2026-0912^FS\n"
            "^FO24,132^A0N,18,18^FDPROD:  2026-12-12^FS\n"
            "^FO24,160^A0N,18,18^FDWEIGHT: 4.85 kg^FS\n"
            "^BY2,2,72\n"
            "^FO28,200^BCN,72,Y,N,N^FDB2026-0912^FS\n"
            "^FO28,320^BQN,2,5^FDMA,SYN|SKU:SYN-VALVE-042|B:B2026-0912|W:4.85KG^FS\n"
            "^PQ1^XZ\n"
        ).encode()
        pages, diags, comp, copies = PillowZplBackend().render(zpl, media, include_pdf=True)
        assert comp == RenderCompleteness.COMPLETE
        assert not diags
        assert copies == 1
        assert (pages[0].width_px, pages[0].height_px) == (400, 560)
        assert not pages[0].clipped
        decoded = {d.text: d.format_name for d in decode_barcodes_from_png(pages[0].png_bytes)}
        assert decoded.get("B2026-0912") == "Code128"
        assert decoded.get("SYN|SKU:SYN-VALVE-042|B:B2026-0912|W:4.85KG") == "QRCode"

    def test_40x30_inventory_label_ean13_and_datamatrix(self) -> None:
        media = MediaConfig.preset("40x30", dpmm=8.0)  # exact 320 x 240 dots
        zpl = (
            b"^XA^CI28\n"
            b"^FO8,8^GB304,224,2,B^FS\n"
            b"^FO18,16^A0N,18,16^FDSYN-INV BIN-A14^FS\n"
            b"^FO18,40^A0N,14,14^FDQTY: 24 PCS  WT: 1.2kg^FS\n"
            b"^BY2,2,56\n"
            b"^FO22,68^BEN,56,Y,N^FD5901234123457^FS\n"
            b"^FO22,154^BXN,4,200^FDSYN-BIN-A14^FS\n"
            b"^FO188,168^A0N,14,14^FD40x30mm 8dpmm^FS\n"
            b"^XZ\n"
        )
        pages, diags, comp, _ = PillowZplBackend().render(zpl, media)
        assert comp == RenderCompleteness.COMPLETE
        assert not diags
        assert (pages[0].width_px, pages[0].height_px) == (320, 240)
        assert not pages[0].clipped
        decoded = {d.text: d.format_name for d in decode_barcodes_from_png(pages[0].png_bytes)}
        assert decoded.get("5901234123457") == "EAN13"
        assert decoded.get("SYN-BIN-A14") == "DataMatrix"

    def test_100x150_shipping_label_multi_symbology_and_copies(self) -> None:
        media = MediaConfig.preset("100x150", dpmm=8.0)  # exact 800 x 1200 dots
        zpl = (
            "^XA^CI28\n"
            "^FO20,20^GB760,1160,4,B^FS\n"
            "^FO20,20^GB760,72,72,B^FS\n"
            "^FO40,36^FR^A0N,38,34^FDSYNTHETIC CARRIER - EXPRESS^FS\n"
            "^FO40,112^A0N,26,24^FB720,3,6,L^FDSHIP TO: ACME SYNTHETIC WAREHOUSE 07\\&"
            "100 TEST LOGISTICS BLVD, DOCK 4B\\&POSTAL 00000-SYN^FS\n"
            "^FO40,228^GB720,3,3,B^FS\n"
            "^FO40,248^A0N,24,24^FDBATCH: SHP-2026-8841  GROSS WT: 18.40 KG^FS\n"
            "^FO40,286^A0N,22,22^FDPROD DATE: 2026-12-12  BOX 1 OF 3^FS\n"
            "^BY3,2,110\n"
            "^FO60,340^BCN,110,Y,N,N^FDSHP20268841^FS\n"
            "^FO60,520^BQN,2,7^FDMA,SYN-SHIP|SSCC:000123456789012345|WT:18.40KG^FS\n"
            "^FO420,540^BXN,8,200^FDSHP-2026-8841-DOCK4B^FS\n"
            + self._synthetic_logo_gf(720, 112)
            + "\n^PQ3^XZ\n"
        ).encode()
        pages, diags, comp, copies = PillowZplBackend().render(zpl, media, include_pdf=True)
        assert comp == RenderCompleteness.COMPLETE
        assert not diags
        assert copies == 3
        assert (pages[0].width_px, pages[0].height_px) == (800, 1200)
        assert not pages[0].clipped
        decoded = {d.text: d.format_name for d in decode_barcodes_from_png(pages[0].png_bytes)}
        assert decoded.get("SHP20268841") == "Code128"
        assert decoded.get("SYN-SHIP|SSCC:000123456789012345|WT:18.40KG") == "QRCode"
        assert decoded.get("SHP-2026-8841-DOCK4B") == "DataMatrix"

    def test_rotated_landscape_label_via_adapter_orientation_option(self) -> None:
        store = PrintJobStore()
        cfg = EngineConfig(
            seed=99,
            devices=[
                DeviceConfig(
                    id="rot-zpl",
                    protocol="zpl_printer",
                    transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                    protocol_options={
                        "media_preset": "50x70",
                        "dpmm": 8.0,
                        "orientation": "landscape",
                        "store": store,
                    },
                )
            ],
        )
        import socket

        zpl = (
            b"^XA^FO16,16^GB528,368,2,B^FS"
            b"^FO36,36^A0N,24,24^FDLANDSCAPE 70x50^FS"
            b"^BY2,2,64^FO420,40^BCR,64,N,N,N^FDROT-90^FS^XZ"
        )
        with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
            host, port = sim.get_address("rot-zpl")
            assert get_printer_store("rot-zpl") is store
            pa = PrintAssertions(store, device_id="rot-zpl")
            with socket.create_connection((host, port), timeout=5.0) as sock:
                sock.sendall(zpl)
            job = pa.wait_for_jobs(1)[0]
            pa.assert_complete(job)
            pa.assert_no_clipping(job)
            # Landscape swaps 50x70mm -> 70x50mm = 560x400 dots at 8 dpmm
            pa.assert_dimensions(job, expected_width_px=560, expected_height_px=400, tolerance_px=0)
            pa.assert_barcode_decoded(job, "ROT-90", expected_format="Code128")

    def test_tight_boundary_valid_vs_intentionally_invalid_layouts(self) -> None:
        media = MediaConfig(
            name="tight-40x30",
            width_mm=40.0,
            height_mm=30.0,
            dpmm=8.0,
            margin_left_mm=2.0,
            margin_right_mm=2.0,
            margin_top_mm=2.0,
            margin_bottom_mm=2.0,
        )  # Printable box: (16, 16, 304, 224) = 288 x 208 dots
        backend = PillowZplBackend()

        # Valid tight layout touching exact printable edge (288x208 box at offset 0,0)
        p_ok, d_ok, c_ok, _ = backend.render(b"^XA^FO0,0^GB288,208,2,B^FS^XZ", media)
        assert c_ok == RenderCompleteness.COMPLETE
        assert not p_ok[0].clipped and not d_ok

        # Intentionally invalid overflowing box (290 > 288 printable width)
        p_clip, d_clip, _, _ = backend.render(b"^XA^FO0,0^GB290,208,2,B^FS^XZ", media)
        assert p_clip[0].clipped is True
        assert any(d.code == "CONTENT_CLIPPED" for d in d_clip)

        # Intentionally invalid EAN-13 payload (non-numeric) -> BARCODE_RENDER_ERROR + PARTIAL
        p_bad, d_bad, c_bad, _ = backend.render(
            b"^XA^FO20,20^BEN,60,Y,N^FDNOT_NUMERIC^FS^XZ", media
        )
        assert c_bad == RenderCompleteness.PARTIAL
        assert any(d.code == "BARCODE_RENDER_ERROR" for d in d_bad)
        assert len(p_bad) == 1


class TestPrintJobInspectorUsabilityAndSecurity:
    def test_inspector_empty_multi_printer_zoom_pagination_exports_and_xss(self) -> None:
        store = PrintJobStore()
        media = MediaConfig.preset("50x70", dpmm=8.0)
        backend = PillowZplBackend()

        with PrintJobInspectorServer(store, host="127.0.0.1", port=0) as inspector:
            # 1. Empty state
            with _LOCAL_OPENER.open(f"{inspector.url}/", timeout=5.0) as resp:
                html_empty = resp.read().decode("utf-8")
                assert resp.status == 200
                assert "No print jobs captured yet" in html_empty
                assert "default-src 'none'" in resp.headers.get("Content-Security-Policy", "")
                assert resp.headers.get("X-Content-Type-Options") == "nosniff"
                assert resp.headers.get("X-Frame-Options") == "DENY"

            # 2. Populate multi-printer, multi-page, failed, and XSS-payload jobs
            zpl_ok = b"^XA^FO20,20^A0N,24,24^FD<script>alert(1)</script>^FS^XZ"
            pages_ok, diags_ok, comp_ok, _ = backend.render(
                zpl_ok, media, include_pdf=True, include_svg=True
            )
            store.add(
                PrintJob(
                    job_id="zpl-xss-01",
                    device_id="printer-<img src=x onerror=alert(1)>",
                    language="zpl",
                    backend_name="pillow-zpl",
                    media=media,
                    raw_bytes=zpl_ok,
                    completeness=comp_ok,
                    pages=pages_ok,
                    diagnostics=diags_ok,
                )
            )
            # Failed job (0 pages, printer blocked)
            store.add(
                PrintJob(
                    job_id="zpl-fail-02",
                    device_id="erp-line-1",
                    language="zpl",
                    backend_name="pillow-zpl",
                    media=media,
                    raw_bytes=b"^XA^FDFAILED^FS^XZ",
                    completeness=RenderCompleteness.FAILED,
                    printer_status_at_ingest=PrinterStatus.MEDIA_OUT,
                    pages=[],
                    diagnostics=[
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="PRINTER_BLOCKED",
                            message="Printer rejected job while in MEDIA_OUT",
                        )
                    ],
                )
            )
            # Multi-page job (15 pages) with large binary raw payload (>4 KiB)
            tiny_png = pages_ok[0].png_bytes
            multi_pages = [
                RenderedPage(
                    page_index=i,
                    width_px=400,
                    height_px=560,
                    dpi=203,
                    width_mm=50.0,
                    height_mm=70.0,
                    png_bytes=tiny_png,
                )
                for i in range(15)
            ]
            store.add(
                PrintJob(
                    job_id="ipp-multi-03",
                    device_id="office-ipp",
                    language="pdf",
                    backend_name="pypdfium2",
                    media=MediaConfig.preset("a4", dpi=150),
                    raw_bytes=b"%PDF-1.4\n" + (b"X" * 10_000),
                    completeness=RenderCompleteness.COMPLETE,
                    pages=multi_pages,
                )
            )

            # 3. Default view shows latest (multi-page) with pagination & bounded raw hex preview
            with _LOCAL_OPENER.open(
                f"{inspector.url}/?job=ipp-multi-03&page=7&zoom=150", timeout=5.0
            ) as resp:
                body = resp.read().decode("utf-8")
                assert "Page <strong>8</strong> of <strong>15</strong>" in body
                assert "width:600px" in body  # 400 * 1.5
                assert "showing first 4,096 of 10,009 bytes" in body
                assert "office-ipp (1)" in body
                assert "erp-line-1 (1)" in body
                # XSS payload in sidebar device_id must be escaped, never raw HTML
                assert "<img src=x onerror=alert(1)>" not in body
                assert "&lt;img src=x onerror=alert(1)&gt;" in body

            # 4. Failed job view renders clear failed state + ERROR diagnostic
            with _LOCAL_OPENER.open(f"{inspector.url}/?device=erp-line-1", timeout=5.0) as resp:
                body_fail = resp.read().decode("utf-8")
                assert "No rendered pages (job failed or blocked)" in body_fail
                assert "PRINTER_BLOCKED" in body_fail
                assert "media_out" in body_fail

            # 5. XSS payload in ZPL raw preview + PDF/SVG/JSON/PNG download exports
            with _LOCAL_OPENER.open(
                f"{inspector.url}/?job=zpl-xss-01&zoom=100", timeout=5.0
            ) as resp:
                body_xss = resp.read().decode("utf-8")
                assert "<script>alert(1)</script>" not in body_xss
                assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body_xss
                assert "Download PDF" in body_xss
                assert "Download SVG" in body_xss

            with _LOCAL_OPENER.open(
                f"{inspector.url}/jobs/zpl-xss-01/page/0.pdf", timeout=5.0
            ) as r:
                assert r.read().startswith(b"%PDF")
            with _LOCAL_OPENER.open(
                f"{inspector.url}/jobs/zpl-xss-01/page/0.svg", timeout=5.0
            ) as r:
                assert b"<svg" in r.read()
                assert r.headers.get("Content-Security-Policy") == "sandbox"
            with _LOCAL_OPENER.open(
                f"{inspector.url}/jobs/zpl-xss-01/summary.json", timeout=5.0
            ) as r:
                summary = json.loads(r.read().decode("utf-8"))
                assert summary["job_id"] == "zpl-xss-01"
            with _LOCAL_OPENER.open(
                f"{inspector.url}/jobs.json?device=office-ipp", timeout=5.0
            ) as r:
                filtered = json.loads(r.read().decode("utf-8"))
                assert [j["job_id"] for j in filtered["jobs"]] == ["ipp-multi-03"]

            # 6. Invalid zoom parameter safely falls back to 'fit', missing job returns 404
            with _LOCAL_OPENER.open(
                f"{inspector.url}/?job=zpl-xss-01&zoom=<script>", timeout=5.0
            ) as r:
                b_safe = r.read().decode("utf-8")
                assert "<script>" not in b_safe
                assert "max-width:100%" in b_safe
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                _LOCAL_OPENER.open(f"{inspector.url}/jobs/nonexistent/summary.json", timeout=5.0)
            assert exc_info.value.code == 404
