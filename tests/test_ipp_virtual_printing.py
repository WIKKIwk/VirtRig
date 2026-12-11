"""Reproducible tests for Driverless Virtual Network Printing (IPP + PDF/PWG Raster rendering)."""

from __future__ import annotations

import importlib.util
import json
import os
import socket
import subprocess
import time
import urllib.request
from io import BytesIO
from pathlib import Path

import pytest

from virtrig.printing import (
    ColorMode,
    DocumentRenderOptions,
    IppPrinterConfig,
    MediaConfig,
    Orientation,
    PrintAssertions,
    PrinterStatus,
    PrintJobInspectorServer,
    PrintJobStore,
    RenderCompleteness,
    SecurityLimits,
    SyntheticPdfPage,
    VirtualIppPrinter,
    build_synthetic_pdf,
    compare_png_images,
    detect_ippeveprinter,
    encode_pwg_raster_page,
    generate_ipp_ppd,
    render_document_bytes,
)

HAS_PILLOW = importlib.util.find_spec("PIL") is not None
HAS_PYPDFIUM2 = importlib.util.find_spec("pypdfium2") is not None
HAS_IPP_RENDER = HAS_PILLOW and HAS_PYPDFIUM2
PROVIDER = detect_ippeveprinter()
HAS_LIVE_IPP = HAS_IPP_RENDER and PROVIDER.available and PROVIDER.ipptool_path is not None

_NO_PROXY_ENV = {
    k: v
    for k, v in os.environ.items()
    if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
}


def _run_ipptool(
    uri: str,
    test_file: Path,
    *,
    doc_file: Path | None = None,
    defines: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> subprocess.CompletedProcess[str]:
    assert PROVIDER.ipptool_path is not None
    cmd = [PROVIDER.ipptool_path, "-4", "-tv"]
    if doc_file is not None:
        cmd.extend(["-f", str(doc_file)])
    if defines:
        for k, v in defines.items():
            cmd.extend(["-d", f"{k}={v}"])
    cmd.extend([uri, str(test_file)])
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=_NO_PROXY_ENV,
        timeout=timeout,
        check=False,
    )


# ---------------------------------------------------------------------------
# 1. Cross-platform media presets, PWG keywords, PPD & config security tests
# ---------------------------------------------------------------------------


def test_sheet_media_presets_and_pwg_keywords() -> None:
    expected = {
        "a4": (210.0, 297.0, "iso_a4_210x297mm"),
        "a5": (148.0, 210.0, "iso_a5_148x210mm"),
        "letter": (215.9, 279.4, "na_letter_8.5x11in"),
        "legal": (215.9, 355.6, "na_legal_8.5x14in"),
    }
    for name, (w_mm, h_mm, pwg_kw) in expected.items():
        cfg = MediaConfig.preset(name, dpi=150)
        assert cfg.width_mm == pytest.approx(w_mm, abs=0.01)
        assert cfg.height_mm == pytest.approx(h_mm, abs=0.01)
        assert cfg.to_pwg_media_keyword() == pwg_kw

        parsed = MediaConfig.from_pwg_media_keyword(pwg_kw, dpi=150)
        assert parsed.width_mm == pytest.approx(w_mm, abs=0.01)
        assert parsed.height_mm == pytest.approx(h_mm, abs=0.01)

    custom_mm = MediaConfig.from_pwg_media_keyword("custom_badge_120x180mm", dpi=150)
    assert custom_mm.width_mm == pytest.approx(120.0, abs=0.01)
    assert custom_mm.height_mm == pytest.approx(180.0, abs=0.01)

    custom_in = MediaConfig.from_pwg_media_keyword("custom_card_4x6in", dpi=150)
    assert custom_in.width_mm == pytest.approx(101.6, abs=0.1)
    assert custom_in.height_mm == pytest.approx(152.4, abs=0.1)


def test_ipp_config_security_guardrails_and_ppd_generation() -> None:
    # Default config must be loopback-only with mDNS disabled
    cfg = IppPrinterConfig(
        custom_media=(MediaConfig(name="Badge120x180", width_mm=120.0, height_mm=180.0, dpi=150),)
    )
    assert cfg.host == "localhost"
    assert cfg.enable_mdns is False
    assert cfg.isolate_render_process is True

    ppd = generate_ipp_ppd(cfg)
    assert "*DefaultPageSize: A4" in ppd
    assert "*PageSize A5/A5:" in ppd
    assert "*PageSize Letter/US Letter:" in ppd
    assert "*PageSize Legal/US Legal:" in ppd
    assert "*PageSize CustomBadge120x180/" in ppd
    assert "*CustomPageSize True:" in ppd
    assert "*ColorDevice: True" in ppd

    # Reject non-loopback binding
    with pytest.raises(ValueError, match="loopback"):
        IppPrinterConfig(host="0.0.0.0")

    # Reject privileged ports
    with pytest.raises(ValueError, match="Privileged ports"):
        IppPrinterConfig(port=631)

    # Reject shell metacharacters in printer name
    with pytest.raises(ValueError, match="printer_name"):
        IppPrinterConfig(printer_name="Printer; rm -rf /")


# ---------------------------------------------------------------------------
# 2. Cross-platform physical document rendering & security boundary tests
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not HAS_IPP_RENDER, reason="virtrig[printing-ipp] extras not installed")
@pytest.mark.parametrize(
    ("preset_name", "w_mm", "h_mm", "orientation"),
    [
        ("a4", 210.0, 297.0, Orientation.PORTRAIT),
        ("a4", 297.0, 210.0, Orientation.LANDSCAPE),
        ("a5", 148.0, 210.0, Orientation.PORTRAIT),
        ("letter", 215.9, 279.4, Orientation.PORTRAIT),
        ("legal", 215.9, 355.6, Orientation.PORTRAIT),
        ("custom", 120.0, 180.0, Orientation.PORTRAIT),
    ],
)
def test_pdf_physical_dimensions_and_orientation(
    preset_name: str,
    w_mm: float,
    h_mm: float,
    orientation: Orientation,
) -> None:
    import pypdfium2 as pdfium
    from PIL import Image

    dpi = 150
    pdf_bytes = build_synthetic_pdf(
        [
            SyntheticPdfPage(
                width_mm=w_mm,
                height_mm=h_mm,
                title=f"VirtRig Sheet Verification ({preset_name.upper()})",
                lines=(f"Target: {w_mm:.1f} x {h_mm:.1f} mm", "Synthetic test payload"),
            )
        ]
    )

    # Independently verify PDF MediaBox dimensions in points
    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        assert len(doc) == 1
        pw_pt, ph_pt = doc[0].get_size()
        assert pw_pt * 25.4 / 72.0 == pytest.approx(w_mm, abs=0.4)
        assert ph_pt * 25.4 / 72.0 == pytest.approx(h_mm, abs=0.4)
    finally:
        doc.close()

    job = render_document_bytes(
        pdf_bytes,
        "application/pdf",
        options=DocumentRenderOptions(
            dpi=dpi,
            orientation=orientation,
            color_mode=ColorMode.COLOR,
            isolate_process=True,
        ),
    )
    PrintAssertions.assert_complete(job)
    assert job.page_count == 1
    page = job.pages[0]
    expected_w_px = round(w_mm * dpi / 25.4)
    expected_h_px = round(h_mm * dpi / 25.4)
    assert abs(page.width_px - expected_w_px) <= 2
    assert abs(page.height_px - expected_h_px) <= 2
    assert page.width_mm == pytest.approx(w_mm, abs=0.5)
    assert page.height_mm == pytest.approx(h_mm, abs=0.5)
    PrintAssertions.assert_text_present(job, f"VirtRig Sheet Verification ({preset_name.upper()})")

    with Image.open(BytesIO(page.png_bytes)) as img:
        assert img.size == (page.width_px, page.height_px)
        assert img.mode == "RGB"
        assert round(img.info["dpi"][0]) == dpi


@pytest.mark.skipif(not HAS_IPP_RENDER, reason="virtrig[printing-ipp] extras not installed")
def test_multipage_color_vs_monochrome_and_determinism() -> None:
    from PIL import Image

    pdf_bytes = build_synthetic_pdf(
        [
            SyntheticPdfPage(
                width_mm=210.0,
                height_mm=297.0,
                title="INVOICE INV-2026-0042",
                lines=("Customer: Synthetic Manufacturing Co.", "Total: 1,450.00 USD"),
                accent_rgb=(0.10, 0.35, 0.78),
            ),
            SyntheticPdfPage(
                width_mm=210.0,
                height_mm=297.0,
                title="PACKING LIST PL-2026-0042",
                lines=("Lot: LOT-SYN-8821", "Boxes: 4", "Gross Weight: 48.20 kg"),
                accent_rgb=(0.12, 0.56, 0.30),
            ),
            SyntheticPdfPage(
                width_mm=297.0,
                height_mm=210.0,
                title="QA CERTIFICATE (LANDSCAPE)",
                lines=("Inspection: PASSED", "Synthetic Reference Document"),
                accent_rgb=(0.75, 0.20, 0.15),
            ),
        ]
    )

    color_job = render_document_bytes(
        pdf_bytes,
        "application/pdf",
        options=DocumentRenderOptions(dpi=150, color_mode=ColorMode.COLOR, isolate_process=False),
    )
    mono_job = render_document_bytes(
        pdf_bytes,
        "application/pdf",
        options=DocumentRenderOptions(
            dpi=150, color_mode=ColorMode.MONOCHROME, isolate_process=False
        ),
    )
    color_job_repeat = render_document_bytes(
        pdf_bytes,
        "application/pdf",
        options=DocumentRenderOptions(dpi=150, color_mode=ColorMode.COLOR, isolate_process=False),
    )

    assert color_job.page_count == 3
    assert mono_job.page_count == 3
    PrintAssertions.assert_text_present(color_job, "INV-2026-0042", page_index=0)
    PrintAssertions.assert_text_present(color_job, "LOT-SYN-8821", page_index=1)
    PrintAssertions.assert_text_present(color_job, "QA CERTIFICATE", page_index=2)
    # Page 3 is landscape
    assert color_job.pages[2].width_px > color_job.pages[2].height_px

    with Image.open(BytesIO(color_job.pages[0].png_bytes)) as color_img:
        assert color_img.mode == "RGB"
        # Verify real chromatic pixels exist in the blue header banner (Pillow 11-14 safe)
        raw_rgb = color_img.tobytes()
        assert any(raw_rgb[i] != raw_rgb[i + 2] for i in range(0, len(raw_rgb), 300))

    with Image.open(BytesIO(mono_job.pages[0].png_bytes)) as mono_img:
        assert mono_img.mode == "L"

    # Same-host determinism check
    diff = compare_png_images(
        color_job.pages[0].png_bytes,
        color_job_repeat.pages[0].png_bytes,
        max_mae=0.0,
        max_diff_ratio=0.0,
    )
    assert diff.matches
    assert diff.mean_abs_error == 0.0


@pytest.mark.skipif(not HAS_IPP_RENDER, reason="virtrig[printing-ipp] extras not installed")
def test_pwg_raster_and_security_limits() -> None:
    # 1. Valid synthetic PWG Raster (sRGB 8-bit)
    w, h = 120, 80
    rgb = bytes([20, 90, 200] * (w * h))
    pwg_bytes = encode_pwg_raster_page(rgb, w, h, dpi=150, grayscale=False)
    pwg_job = render_document_bytes(
        pwg_bytes,
        "image/pwg-raster",
        options=DocumentRenderOptions(dpi=150, isolate_process=False),
    )
    PrintAssertions.assert_complete(pwg_job)
    assert pwg_job.backend_name == "pwg_raster"
    assert pwg_job.pages[0].width_px == w
    assert pwg_job.pages[0].height_px == h

    # 2. Safe rejection of application/postscript (never executes Ghostscript)
    ps_job = render_document_bytes(
        b"%!PS-Adobe-3.0\n/showpage {} def\n%%EOF\n",
        "application/postscript",
        options=DocumentRenderOptions(isolate_process=True),
    )
    assert ps_job.completeness == RenderCompleteness.FAILED
    assert any(d.code == "UNSUPPORTED_FORMAT" for d in ps_job.diagnostics)

    # 3. Oversized document rejected BEFORE PDFium runs
    tiny_limits = SecurityLimits(max_job_bytes=1024, max_pages_per_job=2, max_pixels=50_000)
    big_job = render_document_bytes(
        b"%PDF-1.4\n" + b"0" * 2048,
        "application/pdf",
        limits=tiny_limits,
    )
    assert big_job.completeness == RenderCompleteness.FAILED
    assert any(d.code == "MAX_JOB_BYTES_EXCEEDED" for d in big_job.diagnostics)

    # 4. Page count cap enforced cleanly (PARTIAL + PAGE_LIMIT_EXCEEDED)
    four_page_pdf = build_synthetic_pdf(
        [SyntheticPdfPage(width_mm=100.0, height_mm=100.0, title=f"Page {i}") for i in range(1, 5)]
    )
    capped_job = render_document_bytes(
        four_page_pdf,
        "application/pdf",
        limits=SecurityLimits(max_pages_per_job=2),
        options=DocumentRenderOptions(dpi=72, isolate_process=False),
    )
    assert capped_job.completeness == RenderCompleteness.PARTIAL
    assert capped_job.page_count == 2
    assert any(d.code == "PAGE_LIMIT_EXCEEDED" for d in capped_job.diagnostics)

    # 5. Pixel cap enforced cleanly
    px_job = render_document_bytes(
        build_synthetic_pdf([SyntheticPdfPage(width_mm=210.0, height_mm=297.0, title="Big")]),
        "application/pdf",
        limits=SecurityLimits(max_pixels=50_000),
        options=DocumentRenderOptions(dpi=300, isolate_process=False),
    )
    assert px_job.completeness == RenderCompleteness.FAILED
    assert any(d.code == "MAX_PIXELS_EXCEEDED" for d in px_job.diagnostics)

    # 6. Malformed PDF fails cleanly inside isolated subprocess without crashing parent
    corrupt_job = render_document_bytes(
        b"%PDF-1.4\n<<<CORRUPT-GARBAGE>>>\n%%EOF\n",
        "application/pdf",
        options=DocumentRenderOptions(isolate_process=True),
    )
    assert corrupt_job.completeness == RenderCompleteness.FAILED
    assert any(d.code == "PDF_LOAD_ERROR" for d in corrupt_job.diagnostics)


# ---------------------------------------------------------------------------
# 3. Live upstream CUPS ippeveprinter + ipptool interoperability tests
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not HAS_LIVE_IPP,
    reason="Requires virtrig[printing-ipp] plus upstream CUPS ippeveprinter and ipptool",
)
def test_live_ipp_capabilities_submission_media_cancel_fault_and_inspector(tmp_path: Path) -> None:
    store = PrintJobStore()
    cfg = IppPrinterConfig(
        printer_name="VirtRig Lab IPP",
        device_id="ipp-lab-1",
        default_media="a4",
        supported_media=("a4", "a5", "letter", "legal"),
        custom_media=(MediaConfig(name="Label100x150", width_mm=100.0, height_mm=150.0, dpi=150),),
        render_dpi=150,
        color_supported=True,
        duplex_supported=True,
        enable_mdns=False,
        isolate_render_process=True,
    )

    with VirtualIppPrinter(cfg, store=store) as printer:
        assert printer.is_running
        assertions = PrintAssertions(store, device_id="ipp-lab-1")

        # 1. Capability discovery (Get-Printer-Attributes)
        attr_test = tmp_path / "get_attrs.test"
        attr_test.write_text(
            """{
    NAME "Get-Printer-Attributes"
    OPERATION Get-Printer-Attributes
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    STATUS successful-ok
    EXPECT media-default OF-TYPE keyword WITH-VALUE iso_a4_210x297mm
    EXPECT media-supported OF-TYPE keyword WITH-VALUE iso_a4_210x297mm
    EXPECT media-supported OF-TYPE keyword WITH-VALUE iso_a5_148x210mm
    EXPECT media-supported OF-TYPE keyword WITH-VALUE na_letter_8.5x11in
    EXPECT media-supported OF-TYPE keyword WITH-VALUE na_legal_8.5x14in
    EXPECT color-supported OF-TYPE boolean WITH-VALUE true
    EXPECT print-color-mode-supported OF-TYPE keyword WITH-VALUE monochrome
    EXPECT document-format-supported OF-TYPE mimeMediaType WITH-VALUE application/pdf
    EXPECT document-format-supported OF-TYPE mimeMediaType WITH-VALUE image/pwg-raster
}
""",
            encoding="utf-8",
        )
        r_attr = _run_ipptool(printer.uri, attr_test)
        assert r_attr.returncode == 0, (
            f"Get-Printer-Attributes failed:\n{r_attr.stdout}\n{r_attr.stderr}"
        )

        # 2. Multi-page A4 PDF submission via Print-Job
        multipage_pdf = tmp_path / "invoice_multipage.pdf"
        multipage_pdf.write_bytes(
            build_synthetic_pdf(
                [
                    SyntheticPdfPage(
                        width_mm=210.0,
                        height_mm=297.0,
                        title="ORDER ORD-7701",
                        lines=("Warehouse: Tashkent Central", "Items: 12"),
                    ),
                    SyntheticPdfPage(
                        width_mm=210.0,
                        height_mm=297.0,
                        title="DELIVERY NOTE DN-7701",
                        lines=("Carrier: Synthetic Express", "Verified over live IPP"),
                    ),
                ]
            )
        )
        print_a4_test = tmp_path / "print_a4.test"
        print_a4_test.write_text(
            """{
    NAME "Print Multi-Page A4 PDF"
    OPERATION Print-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name virtrig-test
    ATTR name job-name "Invoice-ORD-7701"
    ATTR mimeMediaType document-format application/pdf
    GROUP job-attributes-tag
    ATTR keyword media iso_a4_210x297mm
    ATTR keyword print-color-mode color
    FILE $filename
    STATUS successful-ok
    EXPECT job-id OF-TYPE integer
}
""",
            encoding="utf-8",
        )
        r_a4 = _run_ipptool(printer.uri, print_a4_test, doc_file=multipage_pdf)
        assert r_a4.returncode == 0, r_a4.stdout + r_a4.stderr

        jobs = assertions.wait_for_jobs(1, timeout=10.0)
        job1 = jobs[0]
        assertions.assert_complete(job1)
        assert job1.page_count == 2
        assertions.assert_text_present(job1, "ORDER ORD-7701", page_index=0)
        assertions.assert_text_present(job1, "DELIVERY NOTE DN-7701", page_index=1)
        assertions.assert_dimensions(
            job1,
            expected_width_px=round(210.0 * 150 / 25.4),
            expected_height_px=round(297.0 * 150 / 25.4),
            expected_dpi=150,
            tolerance_px=2,
        )

        # 3. Media selection (A5) + Landscape + Monochrome + 2 copies via Create-Job + Send-Document
        a5_pdf = tmp_path / "sheet_a5.pdf"
        a5_pdf.write_bytes(
            build_synthetic_pdf(
                [
                    SyntheticPdfPage(
                        width_mm=148.0,
                        height_mm=210.0,
                        title="A5 DISPATCH SLIP",
                        lines=("Rotated to landscape & monochrome",),
                    )
                ]
            )
        )
        send_doc_test = tmp_path / "create_send_a5.test"
        send_doc_test.write_text(
            """{
    NAME "Create-Job A5 Landscape Monochrome"
    OPERATION Create-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name virtrig-test
    ATTR name job-name "A5-Dispatch"
    GROUP job-attributes-tag
    ATTR keyword media iso_a5_148x210mm
    ATTR enum orientation-requested 4
    ATTR keyword print-color-mode monochrome
    ATTR integer copies 2
    STATUS successful-ok
    EXPECT job-id OF-TYPE integer DEFINE-VALUE JID
}
{
    NAME "Send-Document A5 PDF"
    OPERATION Send-Document
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR integer job-id $JID
    ATTR name requesting-user-name virtrig-test
    ATTR mimeMediaType document-format application/pdf
    ATTR boolean last-document true
    FILE $filename
    STATUS successful-ok
}
""",
            encoding="utf-8",
        )
        r_a5 = _run_ipptool(printer.uri, send_doc_test, doc_file=a5_pdf)
        assert r_a5.returncode == 0, r_a5.stdout + r_a5.stderr

        jobs = assertions.wait_for_jobs(2, timeout=10.0)
        job2 = jobs[1]
        assertions.assert_complete(job2)
        assert job2.copies == 2
        assert job2.pages[0].width_px > job2.pages[0].height_px  # Landscape rotated!
        from PIL import Image

        with Image.open(BytesIO(job2.pages[0].png_bytes)) as img2:
            assert img2.mode == "L"

        # 4. PWG Raster submission over live IPP
        pwg_file = tmp_path / "test.pwg"
        pwg_file.write_bytes(encode_pwg_raster_page(bytes([40, 140, 60] * (100 * 60)), 100, 60))
        pwg_test = tmp_path / "print_pwg.test"
        pwg_test.write_text(
            """{
    NAME "Print PWG Raster"
    OPERATION Print-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name virtrig-test
    ATTR name job-name "PWG-Raster-Sample"
    ATTR mimeMediaType document-format image/pwg-raster
    FILE $filename
    STATUS successful-ok
    EXPECT job-id OF-TYPE integer
}
""",
            encoding="utf-8",
        )
        r_pwg = _run_ipptool(printer.uri, pwg_test, doc_file=pwg_file)
        assert r_pwg.returncode == 0, r_pwg.stdout + r_pwg.stderr
        jobs = assertions.wait_for_jobs(3, timeout=10.0)
        assert jobs[2].backend_name == "pwg_raster"
        assert jobs[2].pages[0].width_px == 100
        assert jobs[2].pages[0].height_px == 60

        # 5. Job cancellation (Create-Job -> Cancel-Job -> Get-Job-Attributes == canceled(7))
        # Ensure previous job finished processing in ippeveprinter before Create-Job
        time.sleep(0.25)
        cancel_test = tmp_path / "cancel.test"
        cancel_test.write_text(
            """{
    NAME "Create-Job for Cancel"
    OPERATION Create-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name virtrig-test
    ATTR name job-name "To-Be-Canceled"
    STATUS successful-ok
    EXPECT job-id OF-TYPE integer DEFINE-VALUE CJID
}
{
    NAME "Cancel-Job"
    OPERATION Cancel-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR integer job-id $CJID
    ATTR name requesting-user-name virtrig-test
    STATUS successful-ok
}
{
    NAME "Verify Job Canceled"
    OPERATION Get-Job-Attributes
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR integer job-id $CJID
    ATTR name requesting-user-name virtrig-test
    STATUS successful-ok
    EXPECT job-state OF-TYPE enum WITH-VALUE 7
}
""",
            encoding="utf-8",
        )
        r_cancel = _run_ipptool(printer.uri, cancel_test)
        assert r_cancel.returncode == 0, r_cancel.stdout + r_cancel.stderr

        # 6. Fault injection (MEDIA_OUT -> job aborted) and recovery (READY -> completed)
        printer.set_status(PrinterStatus.MEDIA_OUT)
        r_fault = _run_ipptool(printer.uri, print_a4_test, doc_file=multipage_pdf)
        assert r_fault.returncode == 0  # Print-Job accepted then aborted by hook
        jobs = assertions.wait_for_jobs(4, timeout=10.0)
        assert jobs[3].completeness == RenderCompleteness.FAILED
        assert jobs[3].printer_status_at_ingest == PrinterStatus.MEDIA_OUT
        assert any(d.code == "PRINTER_FAULT" for d in jobs[3].diagnostics)

        printer.set_status(PrinterStatus.READY)
        r_recover = _run_ipptool(printer.uri, print_a4_test, doc_file=multipage_pdf)
        assert r_recover.returncode == 0, r_recover.stdout + r_recover.stderr
        jobs = assertions.wait_for_jobs(5, timeout=10.0)
        assertions.assert_complete(jobs[4])

        # 7. Network outage (set_unavailable) & recovery on the exact same URI/port
        saved_port = printer.port
        saved_uri = printer.uri
        printer.set_unavailable(True)
        assert not printer.is_running
        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", saved_port), timeout=0.5)
        r_down = _run_ipptool(saved_uri, attr_test, timeout=5.0)
        assert r_down.returncode != 0

        printer.set_unavailable(False)
        assert printer.is_running
        assert printer.port == saved_port
        r_up = _run_ipptool(saved_uri, attr_test)
        assert r_up.returncode == 0

        # 8. Read-only local inspector integration (zero Issue #5 overlap)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with PrintJobInspectorServer(store) as inspector:
            with opener.open(f"{inspector.url}/jobs.json", timeout=3.0) as resp:
                feed = json.loads(resp.read().decode("utf-8"))
                assert len(feed["jobs"]) == 5
            with opener.open(
                f"{inspector.url}/jobs/{job1.job_id}/page/0.png", timeout=3.0
            ) as img_resp:
                png_data = img_resp.read()
                assert png_data.startswith(b"\x89PNG\r\n\x1a\n")

    # 9. Clean resource teardown
    assert not printer.is_running
    assert printer._tmpdir is None
