#!/usr/bin/env python3
"""Synthetic ERP 50x70 mm product label printing demo using VirtRig Virtual Printing Lab.

Demonstrates:
    1. Real TCP virtual ZPL II printer (50 x 70 mm, configurable 203 or 300 DPI).
    2. Product name, batch number, production date, weight, Code 128 barcode, and QR code.
    3. Printer media-out fault injection and recovery.
    4. Independent ``zxing-cpp`` barcode verification and PNG/PDF export.

Synthetic data only — zero physical hardware or production credentials required.

Usage:
    uv run --extra printing python examples/printing/erp_label_demo.py --dpi 203 --out /tmp/erp_demo
"""

from __future__ import annotations

import argparse
import socket
from pathlib import Path

from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, TransportConfig
from virtrig.printing import (
    PrintAssertions,
    PrinterStatus,
    PrintJobStore,
    RenderCompleteness,
)


def build_erp_product_label_zpl(
    *,
    product_name: str = "SYNTHETIC POLYMER RESIN",
    batch_number: str = "BATCH-2026-0419",
    production_date: str = "2026-12-09",
    weight_text: str = "12.50 kg",
    qr_payload: str = "VIRTRIG|LOT:BATCH-2026-0419|WT:12.50KG|DATE:2026-12-09",
    dpi: int = 203,
) -> bytes:
    """Build a 50x70 mm ZPL II industrial product label scaled cleanly for 203 or 300 DPI."""
    s = dpi / 203.0

    def d(val: int) -> int:
        return round(val * s)

    zpl = (
        "^XA\n"
        "^CI28\n"
        f"^FO{d(12)},{d(12)}^GB{d(376)},{d(535)},{d(3)},B,0^FS\n"
        # Inverted top banner
        f"^FO{d(12)},{d(12)}^GB{d(376)},{d(48)},{d(48)}^FS\n"
        f"^FO{d(24)},{d(26)}^FR^A0N,{d(24)},{d(24)}^FDVIRTRIG ERP - LOT LABEL^FS\n"
        # Product details
        f"^FO{d(26)},{d(78)}^A0N,{d(22)},{d(22)}^FD{product_name}^FS\n"
        f"^FO{d(26)},{d(110)}^GB{d(348)},{d(2)},{d(2)}^FS\n"
        f"^FO{d(26)},{d(124)}^A0N,{d(20)},{d(20)}^FDBATCH: {batch_number}^FS\n"
        f"^FO{d(26)},{d(154)}^A0N,{d(20)},{d(20)}^FDDATE:  {production_date}^FS\n"
        f"^FO{d(26)},{d(184)}^A0N,{d(22)},{d(22)}^FDNET WT: {weight_text}^FS\n"
        f"^FO{d(26)},{d(218)}^GB{d(348)},{d(2)},{d(2)}^FS\n"
        # Code 128 barcode (module width sized for physical 50 mm label width)
        f"^BY{1 if dpi <= 203 else (2 if dpi <= 300 else 4)},2,{d(76)}\n"
        f"^FO{d(28)},{d(234)}^BCN,{d(76)},Y,N,N^FD{batch_number}^FS\n"
        # QR Code + Resolution tag
        f"^FO{d(28)},{d(356)}^BQN,2,{max(3, round(4 * s))}^FDMA,{qr_payload}^FS\n"
        f"^FO{d(216)},{d(376)}^A0N,{d(18)},{d(18)}^FD50 x 70 mm^FS\n"
        f"^FO{d(216)},{d(404)}^A0N,{d(18)},{d(18)}^FD{dpi} DPI^FS\n"
        f"^FO{d(216)},{d(432)}^A0N,{d(18)},{d(18)}^FDSYNTHETIC QC^FS\n"
        "^PQ1\n"
        "^XZ\n"
    )
    return zpl.encode("utf-8")


def _send_tcp(host: str, port: int, payload: bytes) -> None:
    with socket.create_connection((host, port), timeout=5.0) as sock:
        sock.sendall(payload)


def run_demo(*, dpi: int = 203, output_dir: Path | None = None) -> dict[str, object]:
    """Execute the end-to-end synthetic ERP printing, fault, and recovery demo."""
    store = PrintJobStore()
    cfg = EngineConfig(
        seed=42,
        devices=[
            DeviceConfig(
                id="erp-line-printer",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpi": dpi,
                    "include_pdf": True,
                    "include_svg": True,
                    "media_remaining_labels": 1,
                    "store": store,
                },
            )
        ],
    )
    zpl_payload = build_erp_product_label_zpl(dpi=dpi)
    assertions = PrintAssertions(store, device_id="erp-line-printer")

    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("erp-line-printer")

        # 1. Print first label -> succeeds and exhausts the 1-label test roll
        _send_tcp(host, port, zpl_payload)
        jobs = assertions.wait_for_jobs(1, timeout=5.0)
        job1 = jobs[0]
        assertions.assert_complete(job1)
        assertions.assert_no_clipping(job1)
        assertions.assert_text_present(
            job1, "SYNTHETIC POLYMER RESIN", "BATCH-2026-0419", "12.50 kg"
        )
        assertions.assert_barcode_decoded(job1, "BATCH-2026-0419", expected_format="Code128")
        assertions.assert_barcode_decoded(
            job1,
            "VIRTRIG|LOT:BATCH-2026-0419|WT:12.50KG|DATE:2026-12-09",
            expected_format="QRCode",
        )
        assert sim.get_state("erp-line-printer")["printer_status"] == PrinterStatus.MEDIA_OUT.value

        # 2. Second label while MEDIA_OUT -> rejected with FAILED completeness
        _send_tcp(host, port, zpl_payload)
        jobs = assertions.wait_for_jobs(2, timeout=5.0)
        job2 = jobs[1]
        assert job2.completeness == RenderCompleteness.FAILED

        # 3. Reload media & recover printer -> third label prints cleanly
        sim.set_state(
            "erp-line-printer",
            {"printer_status": PrinterStatus.READY.value, "media_remaining_labels": 50},
        )
        _send_tcp(host, port, zpl_payload)
        jobs = assertions.wait_for_jobs(3, timeout=5.0)
        job3 = jobs[2]
        assertions.assert_complete(job3)
        assertions.assert_barcode_decoded(job3, "BATCH-2026-0419", expected_format="Code128")

        exported: list[str] = []
        if output_dir is not None:
            paths = store.export_job(job3.job_id, output_dir, formats=("png", "pdf", "svg"))
            exported = [str(p) for p in paths]

        page = job3.pages[0]
        return {
            "dpi": page.dpi,
            "width_px": page.width_px,
            "height_px": page.height_px,
            "jobs_captured": len(jobs),
            "exported": exported,
            "png_bytes": page.png_bytes,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="VirtRig Synthetic ERP 50x70 mm ZPL Label Demo")
    parser.add_argument("--dpi", type=int, default=203, choices=(203, 300, 600))
    parser.add_argument("--out", type=Path, default=None, help="Optional export directory")
    args = parser.parse_args()
    res = run_demo(dpi=args.dpi, output_dir=args.out)
    print(
        f"ERP_DEMO_OK dpi={res['dpi']} size={res['width_px']}x{res['height_px']}px "
        f"jobs={res['jobs_captured']} exported={len(res['exported'])}"  # type: ignore[arg-type]
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
