"""Independent printing interoperability, visual regression, and fault-resilience tests.

Uses captured wire payloads produced by unmodified, MIT-licensed third-party printing
clients (`simple-zpl2==0.3.0`, `python-escpos==3.1`, and Rust `tspl2==0.3.0`) plus
deterministic font-free golden PNG references across ZPL II, TSPL/TSPL2, and ESC/POS.

Note: All assertions validate VirtRig's simulated virtual printers and offline rendering
backends; they do not claim physical printer firmware or hardware equivalence.
"""

from __future__ import annotations

import asyncio
import importlib.util
import re
import time
from pathlib import Path

import pytest

from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.engine import SimulationEngine

HAS_PRINTING = importlib.util.find_spec("PIL") is not None and (
    importlib.util.find_spec("zxingcpp") is not None
)

requires_printing = pytest.mark.skipif(
    not HAS_PRINTING,
    reason="Optional virtrig[printing] dependencies (Pillow, zxing-cpp) not installed",
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "printing_interop"


async def _send_tcp(host: str, port: int, payload: bytes, *, chunk_size: int | None = None) -> None:
    _reader, writer = await asyncio.open_connection(host, port)
    try:
        if chunk_size is None:
            writer.write(payload)
            await writer.drain()
        else:
            for offset in range(0, len(payload), chunk_size):
                writer.write(payload[offset : offset + chunk_size])
                await writer.drain()
                await asyncio.sleep(0)
    finally:
        writer.close()
        await writer.wait_closed()


async def _wait_for_jobs(device_id: str, expected: int, *, wait_s: float = 10.0) -> list[object]:
    from virtrig.printing import get_printer_store

    store = get_printer_store(device_id)
    assert store is not None
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        jobs = store.list_jobs()
        if len(jobs) >= expected:
            return list(jobs)
        await asyncio.sleep(0.02)
    raise AssertionError(f"Timed out waiting for {expected} job(s) on {device_id}")


def _extract_pdf_mediabox_mm(pdf_bytes: bytes) -> tuple[float, float]:
    match = re.search(
        rb"/MediaBox\s*\[\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s*\]",
        pdf_bytes,
    )
    assert match is not None, "PDF /MediaBox not found"
    x0, y0, x1, y1 = (float(match.group(i)) for i in range(1, 5))
    return (x1 - x0) * 25.4 / 72.0, (y1 - y0) * 25.4 / 72.0


@requires_printing
@pytest.mark.parametrize(
    ("protocol", "fixture_name", "media_opts", "expected_barcodes", "expect_svg"),
    [
        (
            "zpl_printer",
            "simple_zpl2_0_3_0_50x70.zpl",
            {"media_preset": "50x70", "dpmm": 8.0, "include_pdf": True, "include_svg": True},
            {"SZPL2-5070-OK", "https://virtrig.invalid/simple-zpl2"},
            True,
        ),
        (
            "tspl_printer",
            "rust_tspl2_0_3_0_50x70.tspl",
            {"media_preset": "50x70", "dpi": 203, "include_pdf": True, "include_svg": True},
            {"RUST-TSPL2-OK", "https://virtrig.invalid/rust-tspl2"},
            True,
        ),
        (
            "escpos_printer",
            "python_escpos_3_1_80mm.bin",
            {"media_preset": "receipt_80mm", "dpi": 203, "include_pdf": True},
            {"PYESCPOS-80-OK", "https://virtrig.invalid/python-escpos"},
            False,
        ),
    ],
)
async def test_independent_client_fixtures_single_and_fragmented_tcp(
    protocol: str,
    fixture_name: str,
    media_opts: dict[str, object],
    expected_barcodes: set[str],
    expect_svg: bool,
) -> None:
    from virtrig.printing import (
        RenderCompleteness,
        compare_png_images,
        decode_barcodes_from_png,
        get_printer_store,
    )

    payload = (FIXTURES_DIR / fixture_name).read_bytes()
    device_id = f"interop-{protocol}"
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id=device_id,
                protocol=protocol,
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options=media_opts,
            )
        ]
    )

    async with SimulationEngine(cfg) as engine:
        dev = engine.devices.get(device_id)
        assert dev.address is not None
        # 1) Single-shot TCP transmission
        await _send_tcp(dev.address.host, dev.address.port, payload)
        # 2) Fragmented 7-byte TCP transmission
        await _send_tcp(dev.address.host, dev.address.port, payload, chunk_size=7)

        store = get_printer_store(device_id)
        assert store is not None
        await _wait_for_jobs(device_id, 2)
        jobs = store.list_jobs()
        assert len(jobs) == 2

        for job in jobs:
            assert job.completeness == RenderCompleteness.COMPLETE
            assert job.diagnostics == []
            assert len(job.pages) == 1
            page = job.pages[0]
            assert page.png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
            assert page.pdf_bytes is not None and page.pdf_bytes.startswith(b"%PDF-")
            w_mm, h_mm = _extract_pdf_mediabox_mm(page.pdf_bytes)
            assert abs(w_mm - page.width_mm) < 0.25
            assert abs(h_mm - page.height_mm) < 0.25
            if expect_svg:
                assert page.svg_text is not None and "<svg" in page.svg_text
            decoded = {sym.text for sym in decode_barcodes_from_png(page.png_bytes)}
            assert expected_barcodes.issubset(decoded), decoded

        # Single-shot TCP and fragmented TCP must produce bit-identical pixels
        diff = compare_png_images(
            jobs[0].pages[0].png_bytes,
            jobs[1].pages[0].png_bytes,
            max_mae=0.0,
            max_diff_ratio=0.0,
        )
        assert diff.matches is True
        assert diff.mean_abs_error == 0.0
        assert diff.diff_pixel_ratio == 0.0

    # Lifecycle cleanup: store unregistered after shutdown
    assert get_printer_store(device_id) is None


@requires_printing
@pytest.mark.parametrize(
    ("protocol", "payload_file", "golden_png_file", "expected_barcodes"),
    [
        (
            "zpl_printer",
            "golden_fontfree_zpl_50x70.zpl",
            "golden_fontfree_zpl_50x70.png",
            {"G-ZPL-01", "https://virtrig.invalid/golden/zpl"},
        ),
        (
            "tspl_printer",
            "golden_fontfree_tspl_50x70.tspl",
            "golden_fontfree_tspl_50x70.png",
            {"G-TSPL-01", "https://virtrig.invalid/golden/tspl"},
        ),
    ],
)
async def test_fontfree_golden_visual_regression_over_tcp(
    protocol: str,
    payload_file: str,
    golden_png_file: str,
    expected_barcodes: set[str],
) -> None:
    from virtrig.printing import (
        RenderCompleteness,
        compare_png_images,
        decode_barcodes_from_png,
        get_printer_store,
    )

    payload = (FIXTURES_DIR / payload_file).read_bytes()
    golden_png = (FIXTURES_DIR / golden_png_file).read_bytes()
    device_id = f"golden-{protocol}"
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id=device_id,
                protocol=protocol,
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpmm": 8.0,
                    "include_pdf": True,
                    "include_svg": True,
                },
            )
        ]
    )

    async with SimulationEngine(cfg) as engine:
        dev = engine.devices.get(device_id)
        assert dev.address is not None
        await _send_tcp(dev.address.host, dev.address.port, payload, chunk_size=11)
        await _wait_for_jobs(device_id, 1)
        store = get_printer_store(device_id)
        assert store is not None
        job = store.list_jobs()[0]
        assert job.completeness == RenderCompleteness.COMPLETE
        page = job.pages[0]
        assert (page.width_px, page.height_px) == (400, 560)
        assert page.pdf_bytes is not None
        w_mm, h_mm = _extract_pdf_mediabox_mm(page.pdf_bytes)
        assert abs(w_mm - 50.0) < 0.05
        assert abs(h_mm - 70.0) < 0.05

        diff = compare_png_images(golden_png, page.png_bytes, max_mae=0.0, max_diff_ratio=0.0)
        assert diff.matches is True, f"Golden visual regression mismatch: {diff}"
        decoded = {sym.text for sym in decode_barcodes_from_png(page.png_bytes)}
        assert expected_barcodes == decoded


@requires_printing
async def test_media_orientation_and_dpi_interop() -> None:
    from virtrig.printing import MediaConfig, Orientation, PillowTsplBackend, PillowZplBackend

    zpl_raw = (FIXTURES_DIR / "simple_zpl2_0_3_0_50x70.zpl").read_bytes()
    tspl_raw = (FIXTURES_DIR / "rust_tspl2_0_3_0_50x70.tspl").read_bytes()

    # Strip explicit ^PW/^LL and SIZE commands so media preset orientation & DPI control the canvas
    zpl_no_size = zpl_raw.replace(b"^PW400^LL560", b"")
    tspl_no_size = (
        b"\r\n".join(line for line in tspl_raw.splitlines() if not line.startswith(b"SIZE "))
        + b"\r\n"
    )

    for dpi, expected_w, expected_h in ((203, 559, 400), (300, 827, 591)):
        media_land = MediaConfig.preset("50x70", dpi=dpi, orientation=Orientation.LANDSCAPE)
        z_pages, _, z_comp, _ = PillowZplBackend().render(zpl_no_size, media_land, include_pdf=True)
        assert z_comp.value == "complete"
        assert (z_pages[0].width_px, z_pages[0].height_px) == (expected_w, expected_h)

        t_pages, _, t_comp, _ = PillowTsplBackend().render(
            tspl_no_size, media_land, include_pdf=True
        )
        assert t_comp.value == "complete"
        assert (t_pages[0].width_px, t_pages[0].height_px) == (expected_w, expected_h)


@requires_printing
async def test_malformed_and_unsupported_commands_report_explicit_diagnostics() -> None:
    from virtrig.printing import (
        MediaConfig,
        PillowEscPosBackend,
        PillowTsplBackend,
        PillowZplBackend,
        RenderCompleteness,
    )

    media_label = MediaConfig.preset("50x70", dpi=203)
    media_receipt = MediaConfig.preset("receipt_80mm", dpi=203)

    # 1) Rust tspl2==0.3.0 with omitted gap offset (`GAP 3 mm`) -> PARTIAL + explicit warning
    gap_omitted = (FIXTURES_DIR / "rust_tspl2_0_3_0_gap_omitted.tspl").read_bytes()
    pages_t, diags_t, comp_t, _ = PillowTsplBackend().render(gap_omitted, media_label)
    assert len(pages_t) == 1
    assert comp_t == RenderCompleteness.PARTIAL
    assert any(d.code == "UNSUPPORTED_COMMAND" and d.command == "GAP" for d in diags_t)

    # 2) ZPL with unknown ^ZZ command -> PARTIAL + explicit diagnostic (never silent)
    _, diags_z, comp_z, _ = PillowZplBackend().render(
        b"^XA^FO10,10^A0N,24,24^FDHI^FS^ZZ99^XZ", media_label
    )
    assert comp_z == RenderCompleteness.PARTIAL
    assert any(d.code == "UNSUPPORTED_COMMAND" for d in diags_z)

    # 3) ESC/POS double-density ESC * mode 1 -> PARTIAL + explicit diagnostic
    _, diags_e, comp_e, _ = PillowEscPosBackend().render(
        b"\x1b@Hello\n\x1b*\x01\x04\x00\xff\x00\xff\x00\n\x1dV\x00", media_receipt
    )
    assert comp_e == RenderCompleteness.PARTIAL
    assert any(d.code == "UNSUPPORTED_COMMAND" for d in diags_e)

    # 4) Completely malformed ZPL payload -> FAILED
    pages_bad, _, comp_bad, _ = PillowZplBackend().render(b"GARBAGE-NO-ZPL-ENVELOPE", media_label)
    assert pages_bad == []
    assert comp_bad == RenderCompleteness.FAILED


@requires_printing
async def test_concurrent_clients_resource_limits_and_abrupt_disconnect_recovery() -> None:
    from virtrig.printing import RenderCompleteness, get_printer_store

    zpl_ok = (FIXTURES_DIR / "simple_zpl2_0_3_0_50x70.zpl").read_bytes()
    tspl_ok = (FIXTURES_DIR / "rust_tspl2_0_3_0_50x70.tspl").read_bytes()
    esc_ok = (FIXTURES_DIR / "python_escpos_3_1_80mm.bin").read_bytes()

    limits_opts = {"max_job_bytes": 2048, "max_stored_jobs": 6}
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="conc-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0, "limits": limits_opts},
            ),
            DeviceConfig(
                id="conc-tspl",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpi": 203, "limits": limits_opts},
            ),
            DeviceConfig(
                id="conc-esc",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "receipt_80mm",
                    "dpi": 203,
                    "limits": limits_opts,
                },
            ),
        ]
    )

    async with SimulationEngine(cfg) as engine:
        dz = engine.devices.get("conc-zpl")
        dt = engine.devices.get("conc-tspl")
        de = engine.devices.get("conc-esc")
        assert dz.address is not None
        assert dt.address is not None
        assert de.address is not None

        # 1) Abrupt mid-job disconnects (missing ^XZ / PRINT terminator)
        await _send_tcp(dz.address.host, dz.address.port, b"^XA^FO10,10^FDTRUNCATED")
        tspl_truncated = b'SIZE 50 mm,70 mm\r\nCLS\r\nTEXT 10,10,"3",0,1,1,"CUT"\r\n'
        await _send_tcp(dt.address.host, dt.address.port, tspl_truncated)

        # 2) Oversized payloads exceeding 2048 B limit (must enforce limit cleanly)
        await _send_tcp(dz.address.host, dz.address.port, b"^XA" + b"A" * 2500 + b"^XZ")
        tspl_oversized = b"REM " + b"B" * 2500 + b"\r\nPRINT 1,1\r\n"
        await _send_tcp(dt.address.host, dt.address.port, tspl_oversized)
        await _send_tcp(de.address.host, de.address.port, b"\x1b@" + b"C" * 2500 + b"\x1dV\x00")

        # Wait for oversized frames to be rejected, then recover ZPL/ESC-POS from BUFFER_FULL
        deadline_ovf = time.monotonic() + 5.0
        while time.monotonic() < deadline_ovf:
            if (
                dz.state.get("printer_status") == "buffer_full"
                and de.state.get("printer_status") == "buffer_full"
                and (dt.state.get("jobs_failed") or 0) >= 1
            ):
                break
            await asyncio.sleep(0.02)
        assert dz.state.get("printer_status") == "buffer_full"
        assert de.state.get("printer_status") == "buffer_full"
        assert dt.state.get("printer_status") == "ready"

        dz.state.set("printer_status", "ready")
        de.state.set("printer_status", "ready")

        # 3) Concurrent valid clients across all 3 protocols (8 jobs each > max_stored_jobs=6)
        tasks = []
        for _ in range(8):
            tasks.append(_send_tcp(dz.address.host, dz.address.port, zpl_ok))
            tasks.append(_send_tcp(dt.address.host, dt.address.port, tspl_ok))
            tasks.append(_send_tcp(de.address.host, de.address.port, esc_ok))
        await asyncio.gather(*tasks)

        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            if (
                (dz.state.get("jobs_rendered") or 0) >= 8
                and (dt.state.get("jobs_rendered") or 0) >= 8
                and (de.state.get("jobs_rendered") or 0) >= 8
            ):
                break
            await asyncio.sleep(0.03)

        assert (dz.state.get("jobs_rendered") or 0) >= 8
        assert (dt.state.get("jobs_rendered") or 0) >= 8
        assert (de.state.get("jobs_rendered") or 0) >= 8

        # FIFO store eviction respected (<= max_stored_jobs=6) and latest jobs are COMPLETE
        for dev_id in ("conc-zpl", "conc-tspl", "conc-esc"):
            store = get_printer_store(dev_id)
            assert store is not None
            stored = store.list_jobs()
            assert len(stored) == 6
            assert stored[-1].completeness == RenderCompleteness.COMPLETE

    # Clean teardown: all printer stores removed
    for dev_id in ("conc-zpl", "conc-tspl", "conc-esc"):
        assert get_printer_store(dev_id) is None


@requires_printing
@pytest.mark.parametrize(
    ("protocol", "fixture_name", "media_opts", "expected_barcodes"),
    [
        (
            "zpl_printer",
            "golden_fontfree_zpl_50x70.zpl",
            {"media_preset": "50x70", "dpmm": 8.0, "include_pdf": True, "include_svg": True},
            {"G-ZPL-01", "https://virtrig.invalid/golden/zpl"},
        ),
        (
            "tspl_printer",
            "golden_fontfree_tspl_50x70.tspl",
            {"media_preset": "50x70", "dpmm": 8.0, "include_pdf": True, "include_svg": True},
            {"G-TSPL-01", "https://virtrig.invalid/golden/tspl"},
        ),
        (
            "escpos_printer",
            "python_escpos_3_1_80mm.bin",
            {"media_preset": "receipt_80mm", "dpi": 203, "include_pdf": True},
            {"PYESCPOS-80-OK", "https://virtrig.invalid/python-escpos"},
        ),
    ],
)
async def test_one_byte_tcp_fragmentation_preserves_binary_and_bit_exact_pixels(
    protocol: str,
    fixture_name: str,
    media_opts: dict[str, object],
    expected_barcodes: set[str],
) -> None:
    """1-byte TCP chunks (including binary BITMAP and GS v 0 rasters) match single-shot TCP."""
    from virtrig.printing import (
        RenderCompleteness,
        compare_png_images,
        decode_barcodes_from_png,
        get_printer_store,
    )

    payload = (FIXTURES_DIR / fixture_name).read_bytes()
    device_id = f"frag1-{protocol}"
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id=device_id,
                protocol=protocol,
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options=media_opts,
            )
        ]
    )

    async with SimulationEngine(cfg) as engine:
        dev = engine.devices.get(device_id)
        assert dev.address is not None
        await _send_tcp(dev.address.host, dev.address.port, payload)
        await _send_tcp(dev.address.host, dev.address.port, payload, chunk_size=1)

        await _wait_for_jobs(device_id, 2)
        store = get_printer_store(device_id)
        assert store is not None
        jobs = store.list_jobs()
        assert len(jobs) == 2
        assert jobs[0].completeness == RenderCompleteness.COMPLETE
        assert jobs[1].completeness == RenderCompleteness.COMPLETE

        diff = compare_png_images(
            jobs[0].pages[0].png_bytes,
            jobs[1].pages[0].png_bytes,
            max_mae=0.0,
            max_diff_ratio=0.0,
        )
        assert diff.matches is True
        assert diff.mean_abs_error == 0.0
        assert diff.diff_pixel_ratio == 0.0
        decoded = {sym.text for sym in decode_barcodes_from_png(jobs[1].pages[0].png_bytes)}
        assert expected_barcodes.issubset(decoded)

    assert get_printer_store(device_id) is None


@requires_printing
async def test_malformed_binary_payloads_and_copy_limits_across_protocols() -> None:
    """Truncated/corrupt binary bitmaps and excessive copy counts never crash and stay bounded."""
    from virtrig.printing import (
        MediaConfig,
        PillowEscPosBackend,
        PillowTsplBackend,
        PillowZplBackend,
        RenderCompleteness,
        SecurityLimits,
    )

    media_label = MediaConfig.preset("50x70", dpmm=8.0)
    media_receipt = MediaConfig.preset("receipt_80mm", dpi=203)
    tight_limits = SecurityLimits(max_copies_per_job=5, max_pages_per_job=4)

    # 1) Truncated TSPL BITMAP (declares 2x8 = 16 bytes, provides only 5 bytes)
    tspl_trunc_bmp = (
        b"SIZE 50 mm,70 mm\r\nCLS\r\nBITMAP 10,10,2,8,0,\x00\xff\x00\xff\x00\r\nPRINT 1,1\r\n"
    )
    _, d_tbmp, c_tbmp, _ = PillowTsplBackend().render(
        tspl_trunc_bmp, media_label, limits=tight_limits
    )
    assert c_tbmp in (RenderCompleteness.PARTIAL, RenderCompleteness.FAILED)
    assert len(d_tbmp) >= 1

    # 2) Malformed ZPL ^GF (invalid hex & truncated payload)
    zpl_bad_gf = b"^XA^FO10,10^GFA,16,16,2,ZZZZNOTHEX^FS^XZ"
    _, d_zgf, c_zgf, _ = PillowZplBackend().render(zpl_bad_gf, media_label, limits=tight_limits)
    assert c_zgf in (RenderCompleteness.PARTIAL, RenderCompleteness.FAILED)
    assert len(d_zgf) >= 1

    # 3) Truncated ESC/POS GS v 0 raster bitmap + truncated GS ( k QR header
    esc_trunc = b"\x1b@Header\n\x1dv0\x00\x04\x00\x04\x00\xaa\xbb\x1d(k\x0a\x00\x31\x50\x30"
    pages_e, _, c_e, _ = PillowEscPosBackend().render(esc_trunc, media_receipt, limits=tight_limits)
    assert len(pages_e) >= 1
    assert c_e in (RenderCompleteness.COMPLETE, RenderCompleteness.PARTIAL)

    # 4) Copy-count limit clamping on ZPL (^PQ250) and TSPL (PRINT 10,25)
    _, d_zpq, _, z_copies = PillowZplBackend().render(
        b"^XA^FO10,10^A0N,24,24^FDLIMIT^FS^PQ250^XZ",
        media_label,
        limits=tight_limits,
    )
    assert z_copies <= tight_limits.max_copies_per_job
    assert any(d.code == "COPIES_CLAMPED" for d in d_zpq)

    _, d_tpq, _, t_copies = PillowTsplBackend().render(
        b'SIZE 50 mm,70 mm\r\nCLS\r\nTEXT 10,10,"3",0,1,1,"LIMIT"\r\nPRINT 10,25\r\n',
        media_label,
        limits=tight_limits,
    )
    assert t_copies <= tight_limits.max_copies_per_job
    assert len(d_tpq) >= 1


@requires_printing
async def test_high_concurrency_36_clients_across_all_three_protocols() -> None:
    """36 simultaneous TCP clients (12 per protocol) render cleanly with zero leaks."""
    from virtrig.printing import RenderCompleteness, get_printer_store

    zpl_ok = (FIXTURES_DIR / "simple_zpl2_0_3_0_50x70.zpl").read_bytes()
    tspl_ok = (FIXTURES_DIR / "rust_tspl2_0_3_0_50x70.tspl").read_bytes()
    esc_ok = (FIXTURES_DIR / "python_escpos_3_1_80mm.bin").read_bytes()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="burst-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpmm": 8.0,
                    "limits": {"max_stored_jobs": 10},
                },
            ),
            DeviceConfig(
                id="burst-tspl",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpi": 203,
                    "limits": {"max_stored_jobs": 10},
                },
            ),
            DeviceConfig(
                id="burst-esc",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "receipt_80mm",
                    "dpi": 203,
                    "limits": {"max_stored_jobs": 10},
                },
            ),
        ]
    )

    async with SimulationEngine(cfg) as engine:
        dz = engine.devices.get("burst-zpl")
        dt = engine.devices.get("burst-tspl")
        de = engine.devices.get("burst-esc")
        assert dz.address is not None and dt.address is not None and de.address is not None

        tasks = []
        for idx in range(12):
            chunk = 19 if idx % 2 == 0 else None
            tasks.append(_send_tcp(dz.address.host, dz.address.port, zpl_ok, chunk_size=chunk))
            tasks.append(_send_tcp(dt.address.host, dt.address.port, tspl_ok, chunk_size=chunk))
            tasks.append(_send_tcp(de.address.host, de.address.port, esc_ok, chunk_size=chunk))
        await asyncio.gather(*tasks)

        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            if (
                (dz.state.get("jobs_rendered") or 0) == 12
                and (dt.state.get("jobs_rendered") or 0) == 12
                and (de.state.get("jobs_rendered") or 0) == 12
            ):
                break
            await asyncio.sleep(0.02)

        assert dz.state.get("jobs_rendered") == 12
        assert dt.state.get("jobs_rendered") == 12
        assert de.state.get("jobs_rendered") == 12

        for dev_id in ("burst-zpl", "burst-tspl", "burst-esc"):
            store = get_printer_store(dev_id)
            assert store is not None
            stored = store.list_jobs()
            assert len(stored) == 10
            assert all(j.completeness == RenderCompleteness.COMPLETE for j in stored)

    for dev_id in ("burst-zpl", "burst-tspl", "burst-esc"):
        assert get_printer_store(dev_id) is None
