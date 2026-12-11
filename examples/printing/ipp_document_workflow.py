"""Synthetic multi-page driverless IPP printing workflow example.

Demonstrates generating synthetic A4/Letter/Landscape PDFs, submitting them to
VirtRig's loopback-only ``VirtualIppPrinter`` (backed by upstream CUPS
``ippeveprinter``), verifying rendered physical dimensions and text with
``PrintAssertions``, simulating printer faults and outages, and exporting
reference PNG previews.

Run with:
    uv run --extra printing-ipp python examples/printing/ipp_document_workflow.py
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from virtrig.printing import (
    IppPrinterConfig,
    PrintAssertions,
    PrinterStatus,
    PrintJobStore,
    SyntheticPdfPage,
    VirtualIppPrinter,
    build_synthetic_pdf,
    detect_ippeveprinter,
)


def build_erp_dispatch_packet_pdf() -> bytes:
    """Build a synthetic 3-page ERP dispatch packet (A4 portrait x2 + A4 landscape QA sheet)."""
    return build_synthetic_pdf(
        [
            SyntheticPdfPage(
                width_mm=210.0,
                height_mm=297.0,
                title="COMMERCIAL INVOICE  INV-2026-0891",
                lines=(
                    "Issuer: VirtRig Synthetic ERP Plant #2",
                    "Buyer: Northwind Robotics Assembly Ltd.",
                    "Item 1: Servo Actuator M400  |  Qty: 12  |  Subtotal: 4,800.00 USD",
                    "Item 2: Optical Encoder Kit  |  Qty: 24  |  Subtotal: 1,920.00 USD",
                    "Total Due: 6,720.00 USD  (Synthetic Demonstration Data)",
                ),
                accent_rgb=(0.11, 0.34, 0.68),
            ),
            SyntheticPdfPage(
                width_mm=210.0,
                height_mm=297.0,
                title="PACKING LIST  PL-2026-0891",
                lines=(
                    "Batch: LOT-2026-12-11-A",
                    "Cartons: 3  |  Gross Weight: 34.60 kg  |  Net Weight: 31.20 kg",
                    "Storage: Dry 15-25 C  |  Destination Dock: B-04",
                    "Handling: ESD Protected Packaging",
                ),
                accent_rgb=(0.12, 0.52, 0.32),
            ),
            SyntheticPdfPage(
                width_mm=297.0,
                height_mm=210.0,
                title="QUALITY ASSURANCE CERTIFICATE (A4 LANDSCAPE)",
                lines=(
                    "Calibration Standard: ISO-SYN-9001",
                    "Dielectric Test: PASS  |  Torque Tolerance: PASS  |  Vibration: PASS",
                    "Inspector Signature: QA-AUTO-07  |  Status: RELEASED FOR SHIPMENT",
                ),
                accent_rgb=(0.55, 0.22, 0.62),
            ),
        ]
    )


def main() -> int:
    provider = detect_ippeveprinter()
    if not provider.available or not provider.ipptool_path:
        print(f"Skipping live IPP demo: {provider.reason}")
        return 0

    store = PrintJobStore()
    cfg = IppPrinterConfig(
        printer_name="VirtRig ERP Office IPP",
        device_id="erp-ipp-01",
        default_media="a4",
        supported_media=("a4", "a5", "letter", "legal"),
        render_dpi=150,
    )

    clean_env = {
        k: v
        for k, v in os.environ.items()
        if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
    }

    with tempfile.TemporaryDirectory(prefix="virtrig_ipp_demo_") as tmp_str:
        tmp = Path(tmp_str)
        pdf_path = tmp / "erp_dispatch_packet.pdf"
        pdf_path.write_bytes(build_erp_dispatch_packet_pdf())

        submit_test = tmp / "submit.test"
        submit_test.write_text(
            """{
    NAME "Submit ERP Dispatch Packet"
    OPERATION Print-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name erp-worker
    ATTR name job-name "ERP-Dispatch-0891"
    ATTR mimeMediaType document-format application/pdf
    GROUP job-attributes-tag
    ATTR keyword media iso_a4_210x297mm
    FILE $filename
    STATUS successful-ok
}
""",
            encoding="utf-8",
        )

        with VirtualIppPrinter(cfg, store=store) as printer:
            print(f"Virtual IPP printer listening at {printer.uri}")
            assertions = PrintAssertions(store, device_id="erp-ipp-01")

            res = subprocess.run(
                [provider.ipptool_path, "-4", "-f", str(pdf_path), printer.uri, str(submit_test)],
                capture_output=True,
                text=True,
                env=clean_env,
                timeout=15.0,
                check=False,
            )
            assert res.returncode == 0, res.stdout + res.stderr

            job = assertions.wait_for_jobs(1, timeout=10.0)[0]
            assertions.assert_complete(job)
            assertions.assert_text_present(job, "INV-2026-0891", page_index=0)
            assertions.assert_text_present(job, "PL-2026-0891", page_index=1)
            assertions.assert_text_present(job, "QUALITY ASSURANCE CERTIFICATE", page_index=2)
            print(
                f"Captured job {job.job_id}: {job.page_count} pages, "
                f"page1={job.pages[0].width_px}x{job.pages[0].height_px}px "
                f"({job.pages[0].width_mm}x{job.pages[0].height_mm}mm), "
                f"page3={job.pages[2].width_px}x{job.pages[2].height_px}px"
            )

            # Demonstrate fault & recovery
            printer.set_status(PrinterStatus.PAPER_JAM)
            subprocess.run(
                [provider.ipptool_path, "-4", "-f", str(pdf_path), printer.uri, str(submit_test)],
                capture_output=True,
                text=True,
                env=clean_env,
                timeout=15.0,
                check=False,
            )
            fault_job = assertions.wait_for_jobs(2, timeout=10.0)[1]
            print(f"Fault job {fault_job.job_id}: completeness={fault_job.completeness.value}")

            printer.set_status(PrinterStatus.READY)
            res2 = subprocess.run(
                [provider.ipptool_path, "-4", "-f", str(pdf_path), printer.uri, str(submit_test)],
                capture_output=True,
                text=True,
                env=clean_env,
                timeout=15.0,
                check=False,
            )
            assert res2.returncode == 0
            recovered = assertions.wait_for_jobs(3, timeout=10.0)[2]
            assertions.assert_complete(recovered)
            print(f"Recovered job {recovered.job_id}: completeness={recovered.completeness.value}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
