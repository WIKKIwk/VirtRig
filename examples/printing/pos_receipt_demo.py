#!/usr/bin/env python3
"""Synthetic 80 mm retail POS receipt demo using VirtRig Virtual Printing Lab (ESC/POS).

Demonstrates:
    1. Real TCP virtual Epson ESC/POS receipt printer (80 mm continuous roll, 203 DPI).
    2. Centered bold double-height header, itemized receipt lines, inverted TOTAL banner,
       Code 128 barcode, QR code, and paper cut (GS V).
    3. Real-time Epson DLE EOT status polling before and during COVER_OPEN fault + recovery.
    4. Independent ``zxing-cpp`` barcode decoding and PNG/PDF export.

Synthetic data only — zero physical hardware or production credentials required.

Usage:
    uv run --extra printing python examples/printing/pos_receipt_demo.py --out /tmp/pos_demo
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


def _escpos_qr(payload: str, *, module_size: int = 5) -> bytes:
    data = payload.encode("utf-8")
    store_len = len(data) + 3
    pl = store_len & 0xFF
    ph = (store_len >> 8) & 0xFF
    return b"".join(
        [
            b"\x1d(k\x04\x00\x31\x41\x32\x00",  # Model 2
            bytes([0x1D, 0x28, 0x6B, 0x03, 0x00, 0x31, 0x43, module_size]),  # Size
            b"\x1d(k\x03\x00\x31\x45\x31",  # ECC M
            bytes([0x1D, 0x28, 0x6B, pl, ph, 0x31, 0x50, 0x30]) + data,  # Store
            b"\x1d(k\x03\x00\x31\x51\x30",  # Print
        ]
    )


def build_retail_receipt_escpos(
    *,
    receipt_no: str = "POS-2026-00842",
    qr_url: str = "https://example.invalid/receipt/POS-2026-00842",
) -> bytes:
    """Build a synthetic 80 mm Epson ESC/POS retail receipt stream."""
    bc_payload = f"{{B{receipt_no}".encode("ascii")
    parts = [
        b"\x1b@",  # ESC @ init
        b"\x1ba\x01",  # Center
        b"\x1bE\x01\x1d!\x11",  # Bold + 2x2
        b"VIRTRIG MARKET\n",
        b"\x1d!\x00\x1bE\x00",  # Normal
        b"Synthetic POS Terminal #04\n",
        b"2026-12-09 18:00:00\n",
        b"----------------------------------------\n",
        b"\x1ba\x00",  # Left
        b"1x Thermal Label Roll 50x70      $12.00\n",
        b"2x Barcode Ribbon Wax 110mm      $18.50\n",
        b"1x Calibration Weight 100g       $24.00\n",
        b"----------------------------------------\n",
        b"\x1bE\x01\x1dB\x01",  # Bold + Inverted
        b" TOTAL DUE                       $54.50 \n",
        b"\x1dB\x00\x1bE\x00",  # Normal
        b"PAID (SYNTHETIC CARD)            $54.50\n",
        b"\x1bd\x01",  # Feed 1 line
        b"\x1ba\x01",  # Center
        b"\x1dh\x48\x1dw\x02\x1dH\x02",  # Barcode height=72, width=2, HRI below
        bytes([0x1D, 0x6B, 73, len(bc_payload)]) + bc_payload,
        b"\x1bd\x01",
        _escpos_qr(qr_url, module_size=5),
        b"\x1bd\x01",
        b"Thank you for testing with VirtRig!\n",
        b"\x1bd\x02",
        b"\x1dV\x42\x10",  # Partial cut with feed
    ]
    return b"".join(parts)


def _query_dle_eot(host: str, port: int, n: int) -> int:
    with socket.create_connection((host, port), timeout=5.0) as sock:
        sock.sendall(bytes([0x10, 0x04, n]))
        reply = sock.recv(1)
        assert len(reply) == 1
        return reply[0]


def run_demo(*, output_dir: Path | None = None) -> dict[str, object]:
    """Execute the end-to-end synthetic 80 mm POS receipt, fault, and recovery demo."""
    store = PrintJobStore()
    cfg = EngineConfig(
        seed=42,
        devices=[
            DeviceConfig(
                id="pos-receipt-01",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "receipt_80mm",
                    "dpi": 203,
                    "include_pdf": True,
                    "store": store,
                },
            )
        ],
    )
    payload = build_retail_receipt_escpos()
    assertions = PrintAssertions(store, device_id="pos-receipt-01")

    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("pos-receipt-01")

        # 1. Verify DLE EOT 1 reports ONLINE (bit 3 == 0)
        st_online = _query_dle_eot(host, port, 1)
        assert (st_online & 0x08) == 0

        # 2. Send receipt over real TCP
        with socket.create_connection((host, port), timeout=5.0) as sock:
            sock.sendall(payload)
        jobs = assertions.wait_for_jobs(1, timeout=5.0)
        job1 = jobs[0]
        assertions.assert_complete(job1)
        assertions.assert_text_present(job1, "VIRTRIG MARKET", "TOTAL DUE", "$54.50")
        assertions.assert_barcode_decoded(job1, "POS-2026-00842", expected_format="Code128")
        assertions.assert_barcode_decoded(
            job1,
            "https://example.invalid/receipt/POS-2026-00842",
            expected_format="QRCode",
        )
        assert job1.pages[0].cut_performed is True

        # 3. Inject COVER_OPEN fault -> DLE EOT 2 reports bit 2 set; print job rejected
        sim.set_state("pos-receipt-01", {"printer_status": PrinterStatus.COVER_OPEN.value})
        st_cover = _query_dle_eot(host, port, 2)
        assert (st_cover & 0x04) != 0

        with socket.create_connection((host, port), timeout=5.0) as sock:
            sock.sendall(payload)
        jobs = assertions.wait_for_jobs(2, timeout=5.0)
        assert jobs[1].completeness == RenderCompleteness.FAILED

        # 4. Close cover & recover
        sim.set_state("pos-receipt-01", {"printer_status": PrinterStatus.READY.value})
        assert (_query_dle_eot(host, port, 2) & 0x04) == 0

        exported: list[str] = []
        if output_dir is not None:
            paths = store.export_job(job1.job_id, output_dir, formats=("png", "pdf"))
            exported = [str(p) for p in paths]

        page = job1.pages[0]
        return {
            "dpi": page.dpi,
            "width_px": page.width_px,
            "height_px": page.height_px,
            "jobs_captured": len(jobs),
            "exported": exported,
            "png_bytes": page.png_bytes,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="VirtRig Synthetic 80 mm ESC/POS Receipt Demo")
    parser.add_argument("--out", type=Path, default=None, help="Optional export directory")
    args = parser.parse_args()
    res = run_demo(output_dir=args.out)
    print(
        f"POS_DEMO_OK dpi={res['dpi']} size={res['width_px']}x{res['height_px']}px "
        f"jobs={res['jobs_captured']} exported={len(res['exported'])}"  # type: ignore[arg-type]
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
