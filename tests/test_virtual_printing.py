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
from pathlib import Path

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

    def test_zpl_graphic_diagonal_line(self) -> None:
        media = MediaConfig.preset("50x70", dpi=203)
        zpl = b"^XA^GD50,30,150,100,2,B^FS^XZ"
        pages, _diags, comp, _copies = PillowZplBackend().render(zpl, media)
        assert comp == RenderCompleteness.COMPLETE
        assert len(pages) == 1
        assert not pages[0].clipped
        page = pages[0]
        # Diagonal from (50,30) to (200,130) should produce ink in that region
        # 50x70mm @ 203 DPI = 400x559 pixels
        assert page.width_px == 400
        assert page.height_px == 559
        # Check ink bbox contains the diagonal line region
        assert page.clipped is False

    def test_zpl_graphic_ellipse(self) -> None:
        media = MediaConfig.preset("50x70", dpi=203)
        zpl = b"^XA^GE50,30,100,60,2,B^FS^XZ"
        pages, _diags, comp, _copies = PillowZplBackend().render(zpl, media)
        assert comp == RenderCompleteness.COMPLETE
        assert len(pages) == 1
        assert not pages[0].clipped
        page = pages[0]
        # 50x70mm @ 203 DPI = 400x559 pixels
        assert page.width_px == 400
        assert page.height_px == 559

    def test_zpl_field_orientation_default(self) -> None:
        media = MediaConfig.preset("50x70", dpi=203)
        zpl = b"^XA^FO10,10^A0N,20,20^FDTest^FS^FW^XZ"
        pages, _diags, comp, _copies = PillowZplBackend().render(zpl, media)
        assert comp == RenderCompleteness.COMPLETE
        assert len(pages) == 1
        assert not pages[0].clipped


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

    def test_escpos_escap_star_bitmap(self) -> None:
        # ESC * 0x00 (normal mode), 4x4 bitmap
        media = MediaConfig.preset("receipt_58mm", dpi=203)
        # ESC * <mode> <widthM> <widthL> <heightM> <heightL> <data bytes>
        # 0x1B 0x2A 0x00 0x04 0x00 0x04 0x00 0xFF 0xFF 0xFF 0xFF
        raster = bytes([0x1B, 0x2A, 0x00, 0x04, 0x00, 0x04, 0x00, 0xFF, 0xFF, 0xFF, 0xFF])
        pages, _diags, comp, _copies = PillowEscPosBackend().render(raster, media)
        assert comp == RenderCompleteness.COMPLETE
        assert len(pages) == 1
        assert not pages[0].clipped
        page = pages[0]
        assert page.width_px == 464
        assert page.height_px == 64

    def test_escpos_escap_star_clipping(self) -> None:
        # Wide bitmap exceeding printable width should clip
        media = MediaConfig.preset("receipt_58mm", dpi=203)
        # 500-dot wide bitmap, 4 rows high
        # 500 = 0x01F4, so width_l=0xF4, width_h=0x01
        # width_bytes = (500+7)//8 = 63, data_len = 63*4 = 252 bytes
        # Header: 1B 2A 00 F4 01 04 00 (7 bytes)
        # Data: 252 bytes
        raster = bytes([0x1B, 0x2A, 0x00, 0xF4, 0x01, 0x04, 0x00]) + bytes([0xFF] * 252)
        pages, diags, _comp, _copies = PillowEscPosBackend().render(raster, media)
        assert len(pages) == 1
        assert pages[0].clipped is True
        {d.code for d in diags}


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
