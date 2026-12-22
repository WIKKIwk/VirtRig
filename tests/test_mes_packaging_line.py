"""Multi-device MES line, fault fidelity, printing reliability, and Pillow hardening tests."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import os
import sys
import time
from pathlib import Path

import psutil
import pytest

from virtrig.config import EngineConfig, FaultRuleConfig
from virtrig.faults import FaultInjectionEngine
from virtrig.printing.models import PrinterStatus, RenderCompleteness
from virtrig.state import DeviceStateStore
from virtrig.testing import SimulationHarness

HAS_PRINTING = importlib.util.find_spec("PIL") is not None and (
    importlib.util.find_spec("zxingcpp") is not None
)
HAS_IPP_RENDER = (
    importlib.util.find_spec("PIL") is not None
    and importlib.util.find_spec("pypdfium2") is not None
)
requires_printing = pytest.mark.skipif(
    not HAS_PRINTING,
    reason="Optional virtrig[printing] dependencies (Pillow, zxing-cpp) not installed",
)
requires_ipp_render = pytest.mark.skipif(
    not HAS_IPP_RENDER,
    reason="Optional virtrig[printing-ipp] dependencies (Pillow, pypdfium2) not installed",
)

MES_DIR = Path(__file__).resolve().parent.parent / "examples" / "mes_packaging_line"


@requires_ipp_render
def test_strict_pillow_format_allowlist_rejects_spoofed_mode_i_tiff() -> None:
    """Defense-in-depth for CVE-2026-137940: block TIFF/non-PNG/JPEG decoders on MIME spoofing."""
    from PIL import Image, UnidentifiedImageError

    from virtrig.printing import (
        compare_png_images,
        decode_barcodes_from_png,
        render_document_bytes,
    )

    # Craft a real signed 32-bit mode-'I' TIFF carrying INT32_MIN (-2147483648)
    tiff_buf = io.BytesIO()
    Image.new("I", (16, 16), -2147483648).save(tiff_buf, format="TIFF")
    crafted_tiff = tiff_buf.getvalue()
    assert crafted_tiff.startswith((b"II*\x00", b"MM\x00*"))

    # Direct image/tiff rejected as unsupported
    j_tiff = render_document_bytes(crafted_tiff, content_type="image/tiff")
    assert j_tiff.completeness == RenderCompleteness.FAILED
    assert any(d.code == "UNSUPPORTED_FORMAT" for d in j_tiff.diagnostics)

    # Spoofed image/png and image/jpeg MUST reject TIFF instead of invoking TiffImagePlugin
    for spoofed_ct in ("image/png", "image/jpeg"):
        job = render_document_bytes(crafted_tiff, content_type=spoofed_ct)
        assert job.completeness == RenderCompleteness.FAILED, spoofed_ct
        assert any(d.code == "IMAGE_DECODE_ERROR" for d in job.diagnostics), job.diagnostics

    # Genuine PNG and JPEG continue to decode cleanly
    png_buf = io.BytesIO()
    Image.new("RGB", (64, 64), (240, 240, 240)).save(png_buf, format="PNG")
    jpg_buf = io.BytesIO()
    Image.new("RGB", (64, 64), (240, 240, 240)).save(jpg_buf, format="JPEG")
    assert (
        render_document_bytes(png_buf.getvalue(), content_type="image/png").completeness
        == RenderCompleteness.COMPLETE
    )
    assert (
        render_document_bytes(jpg_buf.getvalue(), content_type="image/jpeg").completeness
        == RenderCompleteness.COMPLETE
    )

    # PNG-only barcode/comparison helpers also reject spoofed TIFFs
    with pytest.raises(UnidentifiedImageError):
        decode_barcodes_from_png(crafted_tiff)
    with pytest.raises(UnidentifiedImageError):
        compare_png_images(crafted_tiff, crafted_tiff)

    # Vulnerable PIL.ImageMath / _imagingmath modules are never imported
    assert "PIL.ImageMath" not in sys.modules
    assert "PIL._imagingmath" not in sys.modules


def test_deterministic_seeded_latency_and_jitter_reproducibility() -> None:
    """Identical RNG seeds must produce bit-identical delay + jitter plans across runs."""
    rule = FaultRuleConfig(
        id="jitter-rule",
        device_id="weigh-scale",
        kind="delay",
        delay_ms=40.0,
        jitter_ms=15.0,
    )
    state = DeviceStateStore("weigh-scale")

    def _sample(seed: int) -> list[float]:
        eng = FaultInjectionEngine(seed=seed)
        eng.add_rule(rule)
        return [
            eng.evaluate(
                device_id="weigh-scale",
                connection_id="c1",
                request_number=i,
                request_frame=b"S\r\n",
                state=state,
            ).delay_seconds
            for i in range(1, 21)
        ]

    run_a = _sample(seed=77)
    run_b = _sample(seed=77)
    assert run_a == run_b
    assert all(0.025 <= d <= 0.055 for d in run_a)
    assert len(set(run_a)) > 5  # genuine jitter variation, not constant


@requires_printing
async def test_mes_packaging_line_e2e_and_multi_label_copies() -> None:
    from examples.mes_packaging_line.line_controller import LineEndpoints, run_packaging_cycle

    from virtrig.printing import decode_barcodes_from_png, get_printer_store

    cfg = EngineConfig.from_file(MES_DIR / "profile.yaml")
    async with SimulationHarness(cfg, ephemeral_ports=True) as harness:
        endpoints = LineEndpoints(
            weigh_scale=harness.get_address("weigh-scale"),
            conveyor_plc=harness.get_address("conveyor-plc"),
            energy_meter=harness.get_address("line-energy-meter"),
            temp_controller=harness.get_address("sealer-temp-ctrl"),
            product_labeler=harness.get_address("product-labeler"),
            shipping_labeler=harness.get_address("shipping-labeler"),
            packing_receipt=harness.get_address("packing-receipt"),
        )
        res = await run_packaging_cycle(endpoints, lot_id="LOT-M36-001", copies=2)
        assert res.weight_kg == pytest.approx(12.5)
        assert res.power_w == pytest.approx(920.0)
        assert res.sealer_temp_c == pytest.approx(23.4, abs=1e-4)
        assert res.plc_batch_count == 1
        assert res.zpl_hs_ready is True
        assert res.tspl_status_byte == 0x00
        assert (res.escpos_status_byte & 0x08) == 0

        expected = {
            "product-labeler": (
                2,
                {"LOT-M36-001", "https://virtrig.invalid/mes/LOT-M36-001"},
            ),
            "shipping-labeler": (
                2,
                {"SHIP-LOT-M36-001", "https://virtrig.invalid/ship/LOT-M36-001"},
            ),
            "packing-receipt": (
                1,
                {"https://virtrig.invalid/slip/LOT-M36-001"},
            ),
        }
        for dev_id, (exp_copies, exp_codes) in expected.items():
            store = get_printer_store(dev_id)
            assert store is not None
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                if len(store.list_jobs()) >= 1:
                    break
                await asyncio.sleep(0.02)
            job = store.list_jobs()[-1]
            assert job.completeness == RenderCompleteness.COMPLETE, (dev_id, job.diagnostics)
            assert job.copies == exp_copies
            decoded = {b.text for b in decode_barcodes_from_png(job.pages[0].png_bytes)}
            assert exp_codes.issubset(decoded), (dev_id, decoded)


@requires_printing
async def test_mes_line_fault_injection_offline_online_and_device_isolation() -> None:
    from examples.mes_packaging_line.line_controller import (
        _query_line_with_retry,
        _tcp_send_and_optional_recv,
    )

    from virtrig.printing import get_printer_store

    proc = psutil.Process(os.getpid())
    fds_before = proc.num_fds() if hasattr(proc, "num_fds") else -1
    tasks_before = len(asyncio.all_tasks())

    cfg = EngineConfig.from_file(MES_DIR / "profile.yaml")
    async with SimulationHarness(cfg, ephemeral_ports=True) as harness:
        scale_addr = harness.get_address("weigh-scale")
        zpl_addr = harness.get_address("product-labeler")
        tspl_addr = harness.get_address("shipping-labeler")
        esc_addr = harness.get_address("packing-receipt")

        # 1) Partial response + 1-shot disconnect on weigh-scale -> client recovers cleanly
        await harness.inject_fault(
            FaultRuleConfig(
                id="scale-partial",
                device_id="weigh-scale",
                kind="partial_response",
                partial_chunk_size=4,
                partial_delay_ms=5.0,
                max_triggers=1,
            )
        )
        partial_reply = await _query_line_with_retry(*scale_addr, b"S\r\n")
        assert b"12.500 kg" in partial_reply

        await harness.inject_fault(
            FaultRuleConfig(
                id="scale-drop-once",
                device_id="weigh-scale",
                kind="disconnect",
                disconnect_phase="before_response",
                max_triggers=1,
            )
        )
        recovered_reply = await _query_line_with_retry(*scale_addr, b"S\r\n", retries=3)
        assert b"12.500 kg" in recovered_reply

        # 2) Device offline (connection_refused) and online recovery on weigh-scale
        await harness.set_refusing_connections("weigh-scale", True)
        with pytest.raises(OSError):
            await asyncio.wait_for(asyncio.open_connection(*scale_addr), timeout=1.0)

        # Isolation: while weigh-scale is offline, printers remain 100% responsive
        tspl_st = await _tcp_send_and_optional_recv(*tspl_addr, b"\x1b!?", expect_bytes=1)
        esc_st = await _tcp_send_and_optional_recv(*esc_addr, b"\x10\x04\x01", expect_bytes=1)
        assert tspl_st == b"\x00" and (esc_st[0] & 0x08) == 0

        await harness.set_refusing_connections("weigh-scale", False)
        online_reply = await _query_line_with_retry(*scale_addr, b"S\r\n")
        assert b"12.500 kg" in online_reply

        # 3) ZPL offline & paper_jam status reflection on ~HS + interrupted job recovery
        harness.set_state("product-labeler", {"printer_status": PrinterStatus.OFFLINE.value})
        hs_off = (await _tcp_send_and_optional_recv(*zpl_addr, b"~HS", expect_bytes=60)).decode(
            "ascii"
        )
        assert hs_off.splitlines()[0].strip("\x02\x03").split(",")[2] == "1"

        harness.set_state("product-labeler", {"printer_status": PrinterStatus.PAPER_JAM.value})
        hs_jam = (await _tcp_send_and_optional_recv(*zpl_addr, b"~HS", expect_bytes=60)).decode(
            "ascii"
        )
        assert hs_jam.splitlines()[0].strip("\x02\x03").split(",")[1] == "1"

        # Recover ZPL, send an interrupted job (missing ^XZ), then a valid job
        harness.set_state("product-labeler", {"printer_status": PrinterStatus.READY.value})
        await _tcp_send_and_optional_recv(*zpl_addr, b"^XA^FO10,10^A0N,20,20^FDINTERR")
        await _tcp_send_and_optional_recv(*zpl_addr, b"^XA^FO10,10^A0N,20,20^FDRECOVERED^FS^XZ")

        store = get_printer_store("product-labeler")
        assert store is not None
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if len(store.list_jobs()) >= 2:
                break
            await asyncio.sleep(0.02)
        jobs = store.list_jobs()
        assert jobs[0].interrupted is True
        assert jobs[-1].completeness == RenderCompleteness.COMPLETE

    await asyncio.sleep(0.05)
    assert len(asyncio.all_tasks()) == tasks_before
    if fds_before >= 0:
        assert proc.num_fds() <= fds_before + 1


@requires_printing
@requires_ipp_render
async def test_mes_packaging_line_optional_ipp_manifest_workflow() -> None:
    """Optional multi-document IPP dispatch manifest works alongside the unchanged 7-device line."""
    from examples.mes_packaging_line.line_controller import (
        LineEndpoints,
        run_packaging_cycle,
        submit_ipp_dispatch_manifest,
    )

    from virtrig.printing import (
        IppJobState,
        IppServerConfig,
        PrintAssertions,
        SyntheticPdfPage,
        VirtualIppServer,
        build_synthetic_pdf,
    )

    cfg = EngineConfig.from_file(MES_DIR / "profile.yaml")
    async with SimulationHarness(cfg, ephemeral_ports=True) as harness:
        endpoints = LineEndpoints(
            weigh_scale=harness.get_address("weigh-scale"),
            conveyor_plc=harness.get_address("conveyor-plc"),
            energy_meter=harness.get_address("line-energy-meter"),
            temp_controller=harness.get_address("sealer-temp-ctrl"),
            product_labeler=harness.get_address("product-labeler"),
            shipping_labeler=harness.get_address("shipping-labeler"),
            packing_receipt=harness.get_address("packing-receipt"),
        )
        cycle = await run_packaging_cycle(endpoints, lot_id="LOT-M37-IPP", copies=1)

    bol_pdf = build_synthetic_pdf(
        [
            SyntheticPdfPage(
                width_mm=210.0,
                height_mm=297.0,
                title=f"MES BILL OF LADING {cycle.lot_id}",
                lines=(f"Weight: {cycle.weight_kg:.3f} kg", f"Power: {cycle.power_w:.0f} W"),
            )
        ]
    )
    qa_pdf = build_synthetic_pdf(
        [
            SyntheticPdfPage(
                width_mm=210.0,
                height_mm=297.0,
                title=f"MES QA CERTIFICATE {cycle.lot_id}",
                lines=(f"Sealer Temp: {cycle.sealer_temp_c:.1f} C",),
            )
        ]
    )
    with VirtualIppServer(
        IppServerConfig(
            device_id="mes-dispatch-ipp",
            printer_name="MES-Dispatch-IPP",
            default_media="a4",
            render_dpi=150,
            isolate_render_process=False,
        )
    ) as ipp_srv:
        ipp_res = await asyncio.to_thread(
            submit_ipp_dispatch_manifest,
            ipp_srv.uri,
            cycle,
            [("bill-of-lading.pdf", bol_pdf), ("qa-certificate.pdf", qa_pdf)],
        )
        assert ipp_res.job_state == int(IppJobState.COMPLETED)
        assert ipp_res.documents_submitted == 2
        assert ipp_res.impressions_completed == 2

        assertions = PrintAssertions(ipp_srv.store, device_id="mes-dispatch-ipp")
        job = assertions.wait_for_jobs(1, timeout=5.0)[0]
        assertions.assert_complete(job)
        assert job.page_count == 2
        assertions.assert_text_present(job, "MES BILL OF LADING LOT-M37-IPP", page_index=0)
        assertions.assert_text_present(job, "MES QA CERTIFICATE LOT-M37-IPP", page_index=1)
