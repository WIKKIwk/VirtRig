"""Security regression, disconnect-race, and physical rendering qualification tests."""

from __future__ import annotations

import importlib.util
import os
import socket
import sys
import urllib.request
from io import BytesIO
from pathlib import Path

import pytest

from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, TransportConfig
from virtrig.printing import (
    DocumentRenderOptions,
    IppPrinterConfig,
    MediaConfig,
    Orientation,
    PillowZplBackend,
    PrintAssertions,
    PrinterStatus,
    PrintJobInspectorServer,
    PrintJobStore,
    RenderCompleteness,
    SecurityLimits,
    SyntheticPdfPage,
    VirtualIppPrinter,
    build_synthetic_pdf,
    detect_ippeveprinter,
    encode_pwg_raster_page,
    get_printer_store,
    render_document_bytes,
)

HAS_PRINTING = all(
    importlib.util.find_spec(m) is not None for m in ("PIL", "barcode", "segno", "zxingcpp")
)
HAS_IPP_RENDER = all(importlib.util.find_spec(m) is not None for m in ("PIL", "pypdfium2"))
PROVIDER = detect_ippeveprinter()
HAS_LIVE_IPP = HAS_IPP_RENDER and PROVIDER.available and PROVIDER.ipptool_path is not None


def _send_tcp(host: str, port: int, data: bytes, *, chunk_size: int | None = None) -> None:
    with socket.create_connection((host, port), timeout=5.0) as sock:
        if chunk_size is None:
            sock.sendall(data)
        else:
            for i in range(0, len(data), chunk_size):
                sock.sendall(data[i : i + chunk_size])


def _query_dle_eot(host: str, port: int, n: int) -> int:
    with socket.create_connection((host, port), timeout=5.0) as sock:
        sock.sendall(bytes([0x10, 0x04, n]))
        reply = sock.recv(16)
    assert len(reply) == 1
    return reply[0]


# ---------------------------------------------------------------------------
# 1. Security qualification tests (SEC-P1 through SEC-P5)
# ---------------------------------------------------------------------------


def test_sec_p3_rejects_leading_dash_cli_argument_injection() -> None:
    for bad_name in ("-v", "--pam-service", "-p 9999", " leading-space"):
        with pytest.raises(ValueError, match="printer_name"):
            IppPrinterConfig(printer_name=bad_name)


@pytest.mark.skipif(not HAS_IPP_RENDER, reason="virtrig[printing-ipp] extras not installed")
def test_sec_p1_cumulative_pixel_limit_across_multipage_pdf_and_pwg() -> None:
    # 5 pages of 100x100 mm @ 150 DPI (~591x591 = ~349k px/page -> 1.74M px total)
    # Single page fits in max_pixels=500_000, but 5 pages exceed max_total_pixels_per_job=900_000
    five_page_pdf = build_synthetic_pdf(
        [SyntheticPdfPage(width_mm=100.0, height_mm=100.0, title=f"Page {i}") for i in range(1, 6)]
    )
    limits = SecurityLimits(max_pixels=500_000, max_total_pixels_per_job=900_000)
    job = render_document_bytes(
        five_page_pdf,
        "application/pdf",
        limits=limits,
        options=DocumentRenderOptions(dpi=150, isolate_process=False),
    )
    assert job.completeness == RenderCompleteness.FAILED
    assert any(d.code == "MAX_TOTAL_PIXELS_EXCEEDED" for d in job.diagnostics)

    # Multi-page PWG Raster cumulative pixel cap
    page1 = encode_pwg_raster_page(bytes([100] * (200 * 200)), 200, 200, grayscale=True)
    # Concatenate 3 pages (sharing single 4-byte sync word) = 120,000 total px > 90,000 cap
    multi_pwg = page1 + page1[4:] + page1[4:]
    pwg_limits = SecurityLimits(max_pixels=60_000, max_total_pixels_per_job=90_000)
    pwg_job = render_document_bytes(
        multi_pwg,
        "image/pwg-raster",
        limits=pwg_limits,
        options=DocumentRenderOptions(isolate_process=False),
    )
    assert pwg_job.completeness == RenderCompleteness.FAILED
    assert any(d.code == "MAX_TOTAL_PIXELS_EXCEEDED" for d in pwg_job.diagnostics)


@pytest.mark.skipif(not HAS_PRINTING, reason="virtrig[printing] extras not installed")
def test_sec_p1_cumulative_pixel_limit_on_multilabel_zpl() -> None:
    backend = PillowZplBackend()
    media = MediaConfig.preset("50x70", dpi=203)  # 400x559 = 223,600 px per label
    three_labels = b"^XA^FO10,10^A0N,20,20^FDL1^FS^XZ" * 3
    limits = SecurityLimits(max_pixels=300_000, max_total_pixels_per_job=500_000)
    pages, diags, completeness, _ = backend.render(three_labels, media, limits=limits)
    assert len(pages) == 2
    assert completeness == RenderCompleteness.FAILED
    assert any(d.code == "MAX_TOTAL_PIXELS_EXCEEDED" for d in diags)


@pytest.mark.skipif(not HAS_IPP_RENDER, reason="virtrig[printing-ipp] extras not installed")
def test_sec_p4_malformed_pwg_raster_and_decompression_bomb() -> None:
    # Truncated PackBits stream
    bad_pwg = b"RaS2" + bytes(1796) + b"\x00\x80"
    j1 = render_document_bytes(
        bad_pwg,
        "image/pwg-raster",
        options=DocumentRenderOptions(isolate_process=False),
    )
    assert j1.completeness == RenderCompleteness.FAILED

    # Corrupt PNG / image bomb header (claims 50,000 x 50,000 px)
    import struct
    import zlib

    ihdr = struct.pack(">IIBBBBB", 50_000, 50_000, 8, 2, 0, 0, 0)
    ihdr_chunk = (
        struct.pack(">I", len(ihdr))
        + b"IHDR"
        + ihdr
        + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    )
    iend_chunk = (
        struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND") & 0xFFFFFFFF)
    )
    fake_bomb_png = b"\x89PNG\r\n\x1a\n" + ihdr_chunk + iend_chunk
    j2 = render_document_bytes(
        fake_bomb_png,
        "image/png",
        limits=SecurityLimits(max_pixels=1_000_000),
        options=DocumentRenderOptions(isolate_process=True),
    )
    assert j2.completeness == RenderCompleteness.FAILED


@pytest.mark.skipif(not HAS_IPP_RENDER, reason="virtrig[printing-ipp] extras not installed")
def test_sec_p5_inspector_security_headers_ipv6_and_export_symlink_guard(tmp_path: Path) -> None:
    store = PrintJobStore()
    pdf_bytes = build_synthetic_pdf([SyntheticPdfPage(width_mm=210.0, height_mm=297.0, title="H")])
    job = render_document_bytes(
        pdf_bytes,
        "application/pdf",
        job_id="sec-job-1",
        options=DocumentRenderOptions(dpi=72, isolate_process=False),
    )
    store.add(job)

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with PrintJobInspectorServer(store, host="127.0.0.1", port=0) as inspector:
        with opener.open(f"{inspector.url}/", timeout=3.0) as resp:
            assert resp.headers.get("X-Content-Type-Options") == "nosniff"
            assert resp.headers.get("X-Frame-Options") == "DENY"
            assert resp.headers.get("Cache-Control") == "no-store"
            assert "default-src 'none'" in (resp.headers.get("Content-Security-Policy") or "")
        with opener.open(f"{inspector.url}/jobs/sec-job-1/raw", timeout=3.0) as raw_resp:
            disp = raw_resp.headers.get("Content-Disposition") or ""
            assert disp.startswith("attachment;")

    # IPv6 ::1 loopback support (skip cleanly if runner disables IPv6)
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
            probe.bind(("::1", 0))
        has_ipv6 = True
    except OSError:
        has_ipv6 = False

    if has_ipv6:
        with PrintJobInspectorServer(store, host="::1", port=0) as ipv6_inspector:
            assert ipv6_inspector.url.startswith("http://[::1]:")
            with opener.open(f"{ipv6_inspector.url}/jobs.json", timeout=3.0) as resp6:
                assert resp6.status == 200

    # Export symlink guard (POSIX)
    if sys.platform != "win32":
        outside = tmp_path / "outside.txt"
        outside.write_text("do-not-overwrite", encoding="utf-8")
        out_dir = tmp_path / "export"
        out_dir.mkdir()
        os.symlink(outside, out_dir / "sec-job-1_page1.png")
        with pytest.raises(ValueError, match="symlink"):
            store.export_job("sec-job-1", out_dir, formats=("png",), include_raw=False)
        assert outside.read_text(encoding="utf-8") == "do-not-overwrite"


# ---------------------------------------------------------------------------
# 2. Regression tests for state-publish & on_disconnect races (1420fd7, 6274213)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not HAS_PRINTING, reason="virtrig[printing] extras not installed")
def test_regression_zpl_and_escpos_disconnect_state_race() -> None:
    cfg = EngineConfig(
        seed=99,
        devices=[
            DeviceConfig(
                id="race-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpi": 203},
            ),
            DeviceConfig(
                id="race-escpos",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "receipt_80mm", "dpi": 203},
            ),
        ],
    )

    zpl_job = b"^XA^FO20,20^A0N,24,24^FDRACE-OK^FS^XZ"
    esc_job = b"\x1b@RACE RECEIPT\n\x1dV\x00"

    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        z_host, z_port = sim.get_address("race-zpl")
        e_host, e_port = sim.get_address("race-escpos")
        z_store = get_printer_store("race-zpl")
        e_store = get_printer_store("race-escpos")
        assert z_store is not None and e_store is not None
        z_pa = PrintAssertions(z_store, device_id="race-zpl")
        e_pa = PrintAssertions(e_store, device_id="race-escpos")

        z_expected = 0
        for e_expected in range(1, 16):
            # ZPL: MEDIA_OUT -> short-lived TCP job -> immediate READY -> next job MUST succeed
            sim.set_state("race-zpl", {"printer_status": PrinterStatus.MEDIA_OUT.value})
            _send_tcp(z_host, z_port, zpl_job)
            z_expected += 1
            jobs = z_pa.wait_for_jobs(z_expected, timeout=5.0)
            assert jobs[-1].completeness == RenderCompleteness.FAILED

            sim.set_state("race-zpl", {"printer_status": PrinterStatus.READY.value})
            _send_tcp(z_host, z_port, zpl_job)
            z_expected += 1
            jobs = z_pa.wait_for_jobs(z_expected, timeout=5.0)
            z_pa.assert_complete(jobs[-1])

            # ESC/POS: COVER_OPEN -> short-lived TCP job -> immediate READY -> DLE EOT 2 MUST clear
            sim.set_state("race-escpos", {"printer_status": PrinterStatus.COVER_OPEN.value})
            _send_tcp(e_host, e_port, esc_job)
            ejobs = e_pa.wait_for_jobs(e_expected, timeout=5.0)
            assert ejobs[-1].completeness == RenderCompleteness.FAILED

            sim.set_state("race-escpos", {"printer_status": PrinterStatus.READY.value})
            assert (_query_dle_eot(e_host, e_port, 2) & 0x04) == 0


@pytest.mark.skipif(not HAS_PRINTING, reason="virtrig[printing] extras not installed")
def test_fragmented_interrupted_and_fifo_eviction_reliability() -> None:
    limits = SecurityLimits(max_stored_jobs=5, max_store_bytes=1024 * 1024)
    store = PrintJobStore(limits=limits)
    cfg = EngineConfig(
        seed=7,
        devices=[
            DeviceConfig(
                id="frag-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "40x30", "dpi": 203, "store": store},
            )
        ],
    )
    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("frag-zpl")
        pa = PrintAssertions(store, device_id="frag-zpl")

        # 1. Fragmented TCP delivery (7-byte chunks)
        zpl = b"^XA^FO16,16^A0N,22,22^FDFRAG-TEST^FS^XZ"
        _send_tcp(host, port, zpl, chunk_size=7)
        job_frag = pa.wait_for_jobs(1, timeout=5.0)[0]
        pa.assert_complete(job_frag)
        pa.assert_text_present(job_frag, "FRAG-TEST")

        # 2. Interrupted print job (disconnect without ^XZ)
        _send_tcp(host, port, b"^XA^FO16,16^A0N,22,22^FDPARTIAL-CUT^FS")
        job_int = pa.wait_for_jobs(2, timeout=5.0)[1]
        assert job_int.interrupted is True
        assert any(d.code == "INTERRUPTED_JOB" for d in job_int.diagnostics)

        # 3. FIFO eviction when exceeding max_stored_jobs=5
        for i in range(8):
            _send_tcp(host, port, f"^XA^FO16,16^A0N,20,20^FDSEQ-{i}^FS^XZ".encode())
        # Poll until store evicted at least 5 jobs (10 total sent, cap 5)
        import time

        deadline = time.monotonic() + 5.0
        while store.evicted_count < 5 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert store.count() == 5
        assert store.evicted_count >= 5


# ---------------------------------------------------------------------------
# 3. Representative physical media & rendering qualification matrix
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not (HAS_PRINTING and HAS_IPP_RENDER),
    reason="Requires both virtrig[printing] and virtrig[printing-ipp]",
)
def test_representative_media_matrix_including_70x50_landscape_and_offsets() -> None:
    from PIL import Image

    backend = PillowZplBackend()
    thermal_cases = [
        ("30x20", 203, Orientation.PORTRAIT, 240, 160),
        ("40x30", 203, Orientation.PORTRAIT, 320, 240),
        ("50x70", 203, Orientation.PORTRAIT, 400, 559),
        ("50x70", 203, Orientation.LANDSCAPE, 559, 400),  # 70 x 50 mm!
        ("50x70", 300, Orientation.LANDSCAPE, 827, 591),  # 70 x 50 mm @ 300 DPI!
        ("100x150", 203, Orientation.PORTRAIT, 799, 1199),
        ("100x150", 300, Orientation.PORTRAIT, 1181, 1772),
    ]
    zpl = b"^XA^FO18,18^A0N,20,20^FDQUAL-MEDIA^FS^BY1,2,48^FO18,52^BCN,48,N,N,N^FDQ12345^FS^XZ"
    for preset, dpi, orient, exp_w, exp_h in thermal_cases:
        media = MediaConfig.preset(preset, dpi=dpi, orientation=orient)
        pages, _, comp, _ = backend.render(zpl, media, include_pdf=True)
        assert comp == RenderCompleteness.COMPLETE
        p = pages[0]
        assert (p.width_px, p.height_px) == (exp_w, exp_h)
        with Image.open(BytesIO(p.png_bytes)) as img:
            assert img.size == (exp_w, exp_h)
        assert p.pdf_bytes is not None and p.pdf_bytes.startswith(b"%PDF-")

    # Custom media with explicit margins, origin offset, and clipping detection
    custom = MediaConfig(
        name="custom_90x60mm",
        width_mm=90.0,
        height_mm=60.0,
        dpi=203,
        margin_left_mm=4.0,
        margin_right_mm=4.0,
        margin_top_mm=3.0,
        margin_bottom_mm=3.0,
        origin_x_dots=8,
        origin_y_dots=6,
    )
    clipped_zpl = b"^XA^FO650,420^A0N,40,40^FDCLIPPED-OUTSIDE-MARGIN^FS^XZ"
    pages_c, diags_c, _, _ = backend.render(clipped_zpl, custom)
    assert pages_c[0].clipped is True
    assert any(d.code == "CONTENT_CLIPPED" for d in diags_c)


@pytest.mark.skipif(not HAS_LIVE_IPP, reason="Requires virtrig[printing-ipp] + CUPS ippeveprinter")
def test_sec_p2_ipp_spool_directory_stays_clean_after_jobs(tmp_path: Path) -> None:
    import os as _os
    import subprocess

    store = PrintJobStore()
    clean_env = {
        k: v
        for k, v in _os.environ.items()
        if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
    }
    pdf = tmp_path / "spool_check.pdf"
    pdf.write_bytes(build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, "Spool Cleanup Check")]))
    submit = tmp_path / "submit.test"
    submit.write_text(
        """{
    NAME "Submit"
    OPERATION Print-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name spool-test
    ATTR mimeMediaType document-format application/pdf
    FILE $filename
    STATUS successful-ok
}
""",
        encoding="utf-8",
    )

    with VirtualIppPrinter(IppPrinterConfig(device_id="spool-check"), store=store) as printer:
        pa = PrintAssertions(store, device_id="spool-check")
        assert PROVIDER.ipptool_path is not None
        for i in range(1, 6):
            res = subprocess.run(
                [PROVIDER.ipptool_path, "-4", "-f", str(pdf), printer.uri, str(submit)],
                capture_output=True,
                text=True,
                env=clean_env,
                timeout=15.0,
                check=False,
            )
            assert res.returncode == 0, res.stdout + res.stderr
            pa.wait_for_jobs(i, timeout=10.0)
        assert printer._spool_dir is not None
        remaining_pdf_files = list(printer._spool_dir.glob("*.pdf"))
        assert remaining_pdf_files == [], f"Spool files were not cleaned up: {remaining_pdf_files}"
