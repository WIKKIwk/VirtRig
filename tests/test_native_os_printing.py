"""Native OS printer integration tests: L1 CLI/SDK, E2E document verification, and disposable L2/L3.

Safety guarantees:
    - Disposable OS CUPS queue tests (`lpadmin -m everywhere`, `lp`, `lpr`, `cancel`, `lpadmin -x`)
      ONLY run when ``VIRTRIG_ALLOW_DISPOSABLE_CUPS_L2=1`` is explicitly set (e.g., ephemeral CI).
    - Controlled mDNS/DNS-SD discovery tests (`enable_mdns=True`, `allow_network_discovery=True`,
      `ippfind`) ONLY run when ``VIRTRIG_ALLOW_DISPOSABLE_MDNS_L3=1`` is explicitly set.
    - Running `pytest` on a developer or maintainer workstation NEVER modifies host printer queues
      or emits mDNS advertisements.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
import urllib.request
from io import BytesIO
from pathlib import Path

import pytest
from pydantic import ValidationError

from virtrig.cli import main as cli_main
from virtrig.printing import (
    CupsQueueManager,
    IppPrinterConfig,
    PrintAssertions,
    PrinterStatus,
    PrintJobInspectorServer,
    PrintJobStore,
    RenderCompleteness,
    SyntheticPdfPage,
    VirtualIppPrinter,
    build_synthetic_pdf,
    detect_ippeveprinter,
    detect_os_printing_capabilities,
    discover_ipp_services_ippfind,
    format_os_registration_instructions,
)
from virtrig.printing.os_integration import validate_loopback_ipp_uri, validate_queue_name

HAS_PRINTING = all(
    importlib.util.find_spec(m) is not None for m in ("PIL", "barcode", "segno", "zxingcpp")
)
HAS_IPP_RENDER = all(importlib.util.find_spec(m) is not None for m in ("PIL", "pypdfium2"))
PROVIDER = detect_ippeveprinter()
ALLOW_DISPOSABLE_L2 = os.environ.get("VIRTRIG_ALLOW_DISPOSABLE_CUPS_L2") == "1"
ALLOW_DISPOSABLE_L3 = os.environ.get("VIRTRIG_ALLOW_DISPOSABLE_MDNS_L3") == "1"


def _build_pdf_with_barcode_qr_and_image(
    *,
    width_mm: float,
    height_mm: float,
    dpi: int,
    title: str,
    code128_value: str,
    qr_value: str,
) -> bytes:
    """Create a synthetic PDF containing vector-like banner, text, Code 128 barcode, and QR code."""
    import barcode
    import segno
    from barcode.writer import ImageWriter
    from PIL import Image, ImageDraw, ImageFont

    w_px = round(width_mm * dpi / 25.4)
    h_px = round(height_mm * dpi / 25.4)
    canvas = Image.new("RGB", (w_px, h_px), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()

    # Color header banner (to verify RGB vs monochrome conversion through OS print pipeline)
    banner_h = max(36, int(h_px * 0.08))
    draw.rectangle((16, 16, w_px - 16, 16 + banner_h), fill=(24, 92, 186))
    draw.text((28, 24), title, fill=(255, 255, 255), font=font)

    # Generate Code 128 image
    bc_buf = BytesIO()
    c128 = barcode.get("code128", code128_value, writer=ImageWriter())
    c128.write(bc_buf, options={"write_text": False, "quiet_zone": 3.0, "module_height": 12.0})
    with Image.open(BytesIO(bc_buf.getvalue())) as bc_img:
        bc_rgb = bc_img.convert("RGB")
        target_w = min(w_px - 48, max(220, int(w_px * 0.65)))
        scale = target_w / max(1, bc_rgb.width)
        bc_resized = bc_rgb.resize((target_w, max(60, int(bc_rgb.height * scale))))
        canvas.paste(bc_resized, (24, 24 + banner_h + 16))

    # Generate QR code image
    qr = segno.make(qr_value, error="M")
    qr_buf = BytesIO()
    qr.save(qr_buf, kind="png", scale=4, border=2)
    with Image.open(BytesIO(qr_buf.getvalue())) as qr_img:
        qr_rgb = qr_img.convert("RGB")
        qr_y = min(h_px - qr_rgb.height - 20, 24 + banner_h + 16 + bc_resized.height + 24)
        canvas.paste(qr_rgb, (24, max(24 + banner_h + 4, qr_y)))

    pdf_out = BytesIO()
    canvas.save(pdf_out, format="PDF", resolution=float(dpi))
    return pdf_out.getvalue()


# ---------------------------------------------------------------------------
# 1. Cross-platform safe unit & read-only capability tests (zero OS mutation)
# ---------------------------------------------------------------------------


def test_mdns_opt_in_safety_gate_and_subtypes() -> None:
    default_cfg = IppPrinterConfig()
    assert default_cfg.enable_mdns is False
    assert default_cfg.allow_network_discovery is False

    # Enabling mDNS without explicit allow_network_discovery=True MUST fail
    with pytest.raises(ValidationError, match="allow_network_discovery"):
        IppPrinterConfig(enable_mdns=True)

    # Invalid subtype characters MUST fail
    with pytest.raises(ValidationError, match="DNS-SD subtype"):
        IppPrinterConfig(
            enable_mdns=True,
            allow_network_discovery=True,
            mdns_subtypes=("bad_no_leading_underscore",),
        )

    # Explicit opt-in with valid subtypes succeeds
    opted_in = IppPrinterConfig(
        enable_mdns=True,
        allow_network_discovery=True,
        mdns_subtypes=("_print", "_universal"),
    )
    assert opted_in.mdns_subtypes == ("_print", "_universal")


def test_os_printing_capabilities_and_cli_doctor_are_read_only(
    capsys: pytest.CaptureFixture[str],
) -> None:
    caps_before = detect_os_printing_capabilities()
    rc = cli_main(["printing", "doctor", "--json"])
    assert rc == 0
    captured = json.loads(capsys.readouterr().out)
    assert captured["platform"] == sys.platform
    assert "max_local_capability_hint" in captured
    caps_after = detect_os_printing_capabilities()
    assert caps_after.existing_queues == caps_before.existing_queues
    assert caps_after.default_queue == caps_before.default_queue


def test_os_registration_instructions_and_validators() -> None:
    cmds = format_os_registration_instructions(
        "ipp://localhost:19631/ipp/print", queue_name="virtrig_lab"
    )
    assert (
        "lpadmin -p virtrig_lab -E -v ipp://localhost:19631/ipp/print -m everywhere"
        in (cmds["linux_cups_register"])
    )
    assert "Microsoft IPP Class Driver" in cmds["windows_ipp_register"]
    assert cmds["linux_cups_remove"] == "lpadmin -x virtrig_lab"

    assert validate_queue_name("virtrig_test_01") == "virtrig_test_01"
    for bad_q in ("-flag", "bad name", "bad;rm", ""):
        with pytest.raises(ValueError, match="queue name"):
            validate_queue_name(bad_q)

    assert (
        validate_loopback_ipp_uri("ipp://localhost:19631/ipp/print")
        == "ipp://localhost:19631/ipp/print"
    )
    for bad_uri in (
        "ipp://192.168.1.50:631/ipp/print",
        "ipp://localhost:631/ipp/print",
        "file:///etc/passwd",
    ):
        with pytest.raises(ValueError, match="loopback"):
            validate_loopback_ipp_uri(bad_uri)


@pytest.mark.skipif(
    not (HAS_IPP_RENDER and PROVIDER.available),
    reason="Requires virtrig[printing-ipp] and upstream CUPS ippeveprinter",
)
def test_cli_printing_ipp_short_lifecycle_smoke() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "virtrig.cli",
            "printing",
            "ipp",
            "--name",
            "VirtRigCliSmoke",
            "--inspector",
            "--duration",
            "0.4",
        ],
        capture_output=True,
        text=True,
        timeout=15.0,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "READY ipp_uri=ipp://localhost:" in proc.stdout
    assert "INSPECTOR url=http://127.0.0.1:" in proc.stdout
    assert "L2_LINUX_MACOS_REGISTER:" in proc.stdout


@pytest.mark.skipif(
    not (HAS_PRINTING and HAS_IPP_RENDER and PROVIDER.available and PROVIDER.ipptool_path),
    reason="Requires virtrig[printing,printing-ipp] and CUPS ippeveprinter + ipptool",
)
def test_e2e_ipp_documents_preserve_barcodes_qr_and_product_labels(tmp_path: Path) -> None:
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
    }
    invoice_pdf = tmp_path / "invoice_barcode_qr.pdf"
    invoice_pdf.write_bytes(
        _build_pdf_with_barcode_qr_and_image(
            width_mm=210.0,
            height_mm=297.0,
            dpi=150,
            title="SYNTHETIC INVOICE INV-9001",
            code128_value="INV-9001-BAR",
            qr_value="VIRTRIG|INV:9001|TOTAL:420USD",
        )
    )
    label_pdf = tmp_path / "label_50x70_barcode.pdf"
    label_pdf.write_bytes(
        _build_pdf_with_barcode_qr_and_image(
            width_mm=70.0,
            height_mm=90.0,
            dpi=203,
            title="SYNTHETIC LABEL",
            code128_value="LBL-7788",
            qr_value="VIRTRIG|LBL:7788",
        )
    )
    submit = tmp_path / "submit.test"
    submit.write_text(
        """{
    NAME "Submit"
    OPERATION Print-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name e2e-test
    ATTR mimeMediaType document-format application/pdf
    FILE $filename
    STATUS successful-ok
}
""",
        encoding="utf-8",
    )

    store = PrintJobStore()
    with VirtualIppPrinter(
        IppPrinterConfig(device_id="e2e-bc-ipp", render_dpi=203), store=store
    ) as printer:
        pa = PrintAssertions(store, device_id="e2e-bc-ipp")
        assert PROVIDER.ipptool_path is not None
        for idx, doc_path in enumerate((invoice_pdf, label_pdf), start=1):
            r = subprocess.run(
                [PROVIDER.ipptool_path, "-4", "-f", str(doc_path), printer.uri, str(submit)],
                capture_output=True,
                text=True,
                env=clean_env,
                timeout=15.0,
                check=False,
            )
            assert r.returncode == 0, r.stdout + r.stderr
            pa.wait_for_jobs(idx, timeout=10.0)

        jobs = store.list_jobs(device_id="e2e-bc-ipp")
        pa.assert_complete(jobs[0])
        pa.assert_barcode_decoded(jobs[0], "INV-9001-BAR", expected_format="Code128")
        pa.assert_barcode_decoded(
            jobs[0], "VIRTRIG|INV:9001|TOTAL:420USD", expected_format="QRCode"
        )

        pa.assert_complete(jobs[1])
        pa.assert_barcode_decoded(jobs[1], "LBL-7788", expected_format="Code128")
        pa.assert_barcode_decoded(jobs[1], "VIRTRIG|LBL:7788", expected_format="QRCode")


# ---------------------------------------------------------------------------
# 2. Disposable OS CUPS L2 integration tests (ephemeral CI runners only!)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not (ALLOW_DISPOSABLE_L2 and HAS_PRINTING and HAS_IPP_RENDER and PROVIDER.available),
    reason=(
        "Disposable OS CUPS L2 test requires VIRTRIG_ALLOW_DISPOSABLE_CUPS_L2=1 "
        "on an isolated Linux/macOS CUPS environment"
    ),
)
def test_disposable_os_cups_l2_full_workflow(tmp_path: Path) -> None:
    """Verify full L2 OS queue registration, lp/lpr submission, cancellation, fault, & cleanup."""
    caps_before = detect_os_printing_capabilities()
    assert caps_before.cups_scheduler_running, "CUPS scheduler must be running in disposable L2 env"

    queue_name = f"virtrig_l2_{os.getpid()}"
    store = PrintJobStore()
    cfg = IppPrinterConfig(
        printer_name="VirtRig OS L2 Lab",
        device_id="os-l2-ipp",
        default_media="a4",
        supported_media=("a4", "a5", "letter", "legal"),
        render_dpi=150,
    )

    # Build representative synthetic OS documents:
    # 1. Multi-page invoice PDF (A4 portrait + A4 landscape)
    multipage_pdf = tmp_path / "os_invoice_2page.pdf"
    multipage_pdf.write_bytes(
        build_synthetic_pdf(
            [
                SyntheticPdfPage(
                    210.0,
                    297.0,
                    "OS CUPS INVOICE INV-2026-L2",
                    ("Submitted via unmodified OS lp command", "Media: A4 Portrait"),
                ),
                SyntheticPdfPage(
                    297.0,
                    210.0,
                    "OS CUPS QA SHEET (LANDSCAPE)",
                    ("Page 2 of multi-page OS pipeline test",),
                ),
            ]
        )
    )
    # 2. A4 PDF with embedded Code 128 barcode & QR code
    barcode_pdf = tmp_path / "os_barcode_qr.pdf"
    barcode_pdf.write_bytes(
        _build_pdf_with_barcode_qr_and_image(
            width_mm=210.0,
            height_mm=297.0,
            dpi=150,
            title="OS BARCODE VERIFICATION",
            code128_value="OS-L2-128",
            qr_value="VIRTRIG|OS-L2|VERIFIED",
        )
    )
    # 3. Letter sheet PDF
    letter_pdf = tmp_path / "os_letter.pdf"
    letter_pdf.write_bytes(
        build_synthetic_pdf(
            [SyntheticPdfPage(215.9, 279.4, "US LETTER VIA LPR", ("Submitted via OS lpr",))]
        )
    )

    with (
        VirtualIppPrinter(cfg, store=store) as printer,
        CupsQueueManager(printer.uri, queue_name) as queue,
        PrintJobInspectorServer(store, host="127.0.0.1", port=0) as inspector,
    ):
        pa = PrintAssertions(store, device_id="os-l2-ipp")

        # 1. Verify CUPS detected driverless printer capabilities via lpoptions -l & lpstat
        opts_out = queue.list_options()
        assert "PageSize" in opts_out or "media" in opts_out.lower()
        assert queue_name in queue.status()

        # 2. Submit multi-page PDF via unmodified OS `lp`
        job_id_1 = queue.submit_lp(
            multipage_pdf,
            media="iso_a4_210x297mm",
            title="VirtRig-L2-Invoice",
        )
        assert job_id_1
        try:
            jobs = pa.wait_for_jobs(1, timeout=20.0)
        except TimeoutError as exc:
            q_stat = queue.status()
            lpq_out = subprocess.run(
                ["lpstat", "-l", "-o"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout.strip()
            ipp_log = (
                printer._log_path.read_text(encoding="utf-8", errors="replace")[-600:]
                if printer._log_path and printer._log_path.exists()
                else ""
            )
            raise AssertionError(
                f"{exc}\nqueue_status={q_stat!r}\nlpstat_o={lpq_out!r}\nippeve_log={ipp_log!r}"
            ) from exc
        pa.assert_complete(jobs[0])
        assert jobs[0].page_count == 2

        # 3. Submit barcode+QR PDF via `lp` with monochrome + 2 copies
        queue.submit_lp(
            barcode_pdf,
            media="iso_a4_210x297mm",
            color_mode="monochrome",
            copies=2,
            title="VirtRig-L2-Barcode-Mono",
        )
        jobs = pa.wait_for_jobs(2, timeout=20.0)
        pa.assert_complete(jobs[1])
        pa.assert_barcode_decoded(jobs[1], "OS-L2-128", expected_format="Code128")
        pa.assert_barcode_decoded(jobs[1], "VIRTRIG|OS-L2|VERIFIED", expected_format="QRCode")

        # 4. Submit Letter PDF via unmodified OS `lpr`
        queue.submit_lpr(letter_pdf, copies=1, options={"media": "na_letter_8.5x11in"})
        jobs = pa.wait_for_jobs(3, timeout=20.0)
        pa.assert_complete(jobs[2])

        # 5. Held job cancellation via `lp -H hold` + `cancel`
        held_id = queue.submit_lp(letter_pdf, hold=True, title="VirtRig-L2-Cancel")
        queue.cancel_job(held_id)

        # 6. Fault injection (MEDIA_OUT) and recovery through live OS queue
        printer.set_status(PrinterStatus.MEDIA_OUT)
        queue.submit_lp(letter_pdf, title="VirtRig-L2-Fault")
        jobs = pa.wait_for_jobs(4, timeout=20.0)
        assert jobs[3].completeness == RenderCompleteness.FAILED

        printer.set_status(PrinterStatus.READY)
        queue.submit_lp(letter_pdf, title="VirtRig-L2-Recovered")
        jobs = pa.wait_for_jobs(5, timeout=20.0)
        pa.assert_complete(jobs[4])

        # 7. Inspect OS-submitted output through read-only local PrintJobInspectorServer
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"{inspector.url}/jobs.json", timeout=5.0) as resp:
            feed = json.loads(resp.read().decode("utf-8"))
            assert len(feed["jobs"]) >= 5

    # 8. Confirm complete cleanup: temporary queue removed, original queues & default restored
    caps_after = detect_os_printing_capabilities()
    assert queue_name not in caps_after.existing_queues
    assert caps_after.existing_queues == caps_before.existing_queues
    assert caps_after.default_queue == caps_before.default_queue


# ---------------------------------------------------------------------------
# 3. Disposable Linux L3 mDNS / DNS-SD automatic discovery test (ephemeral CI)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not (ALLOW_DISPOSABLE_L3 and HAS_IPP_RENDER and PROVIDER.available),
    reason=(
        "Disposable mDNS L3 discovery test requires VIRTRIG_ALLOW_DISPOSABLE_MDNS_L3=1 "
        "in an isolated test environment with Avahi/Bonjour + ippfind"
    ),
)
def test_disposable_mdns_l3_automatic_discovery_and_withdrawal() -> None:
    unique_name = f"VirtRigL3Lab{os.getpid()}"
    cfg = IppPrinterConfig(
        printer_name=unique_name,
        device_id="os-l3-mdns",
        enable_mdns=True,
        allow_network_discovery=True,
        mdns_subtypes=("_print",),
    )

    discovered_before = discover_ipp_services_ippfind(timeout=2.0)
    assert not any(unique_name.lower() in u.lower() for u in discovered_before)

    with VirtualIppPrinter(cfg) as printer:
        assert printer.is_running
        deadline = time.monotonic() + 10.0
        found: list[str] = []
        while time.monotonic() < deadline:
            found = discover_ipp_services_ippfind(timeout=2.0)
            if any(str(printer.port) in u or unique_name.lower() in u.lower() for u in found):
                break
            time.sleep(0.5)
        assert any(str(printer.port) in u or unique_name.lower() in u.lower() for u in found), (
            f"Expected {unique_name} (port {printer.port}) in ippfind results, got: {found}"
        )

    # Confirm service withdrawal after shutdown
    time.sleep(1.0)
    discovered_after = discover_ipp_services_ippfind(timeout=2.0)
    assert not any(unique_name.lower() in u.lower() for u in discovered_after)
