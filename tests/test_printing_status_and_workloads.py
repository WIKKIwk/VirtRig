"""Protocol-specific printer status/fault simulation, synthetic workloads, and lifecycle tests.

Covers:
- Zebra ZPL II (~HS, ~HI, ~PP, ~PS, ~JA) live status and recovery over loopback TCP.
- TSC TSPL/TSPL2 (<ESC>!?) immediate 1-byte status bitmask over loopback TCP (including
  1-byte fragmentation and binary BITMAP transparency).
- Epson ESC/POS (DLE EOT 1..4 and DLE ENQ 1/2) status and recovery over loopback TCP.
- Realistic synthetic manufacturing label (50x70 mm ZPL + :Z64: logo), shipping label
  (100x150 mm TSPL2), and retail receipt (80 mm ESC/POS) with independent barcode decoding.
- Repeated startup/shutdown FD and asyncio task leak verification.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import re
import time

import psutil
import pytest

from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.engine import SimulationEngine
from virtrig.printing.models import RenderCompleteness
from virtrig.printing.zpl_parser import encode_zpl_z64

HAS_PRINTING = importlib.util.find_spec("PIL") is not None and (
    importlib.util.find_spec("zxingcpp") is not None
)
requires_printing = pytest.mark.skipif(
    not HAS_PRINTING,
    reason="Optional virtrig[printing] dependencies (Pillow, zxing-cpp) not installed",
)


async def _query_tcp(
    host: str, port: int, payload: bytes, expected_min_bytes: int, *, chunk_size: int | None = None
) -> bytes:
    reader, writer = await asyncio.open_connection(host, port)
    try:
        if chunk_size is None:
            writer.write(payload)
            await writer.drain()
        else:
            for off in range(0, len(payload), chunk_size):
                writer.write(payload[off : off + chunk_size])
                await writer.drain()
                await asyncio.sleep(0.005)
        buf = bytearray()
        deadline = time.monotonic() + 3.0
        while len(buf) < expected_min_bytes and time.monotonic() < deadline:
            chunk = await asyncio.wait_for(reader.read(512), timeout=2.0)
            if not chunk:
                break
            buf.extend(chunk)
        return bytes(buf)
    finally:
        writer.close()
        await writer.wait_closed()


async def _send_tcp(host: str, port: int, payload: bytes) -> None:
    _r, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(payload)
        await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()


async def _wait_jobs(device_id: str, expected: int, *, wait_s: float = 5.0) -> list[object]:
    from virtrig.printing import get_printer_store

    store = get_printer_store(device_id)
    assert store is not None
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        jobs = store.list_jobs()
        if len(jobs) >= expected:
            return list(jobs)
        await asyncio.sleep(0.02)
    raise AssertionError(f"Timed out waiting for {expected} jobs on {device_id}")


def _extract_pdf_mediabox_mm(pdf_bytes: bytes) -> tuple[float, float]:
    match = re.search(
        rb"/MediaBox\s*\[\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s*\]",
        pdf_bytes,
    )
    assert match is not None
    x0, y0, x1, y1 = (float(match.group(i)) for i in range(1, 5))
    return (x1 - x0) * 25.4 / 72.0, (y1 - y0) * 25.4 / 72.0


def _parse_zpl_hs(raw: bytes) -> tuple[list[str], list[str], list[str]]:
    lines = raw.decode("ascii").strip().splitlines()
    assert len(lines) == 3, raw
    return (
        lines[0].strip("\x02\x03").split(","),
        lines[1].strip("\x02\x03").split(","),
        lines[2].strip("\x02\x03").split(","),
    )


@requires_printing
async def test_zpl_protocol_status_queries_faults_and_recovery() -> None:
    from virtrig.printing import get_printer_store

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="status-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpmm": 8.0,
                    "limits": {"max_job_bytes": 1024},
                },
            )
        ]
    )
    async with SimulationEngine(cfg) as engine:
        dev = engine.devices.get("status-zpl")
        assert dev.address is not None
        host, port = dev.address.host, dev.address.port

        # ~HI identification
        hi = await _query_tcp(host, port, b"~HI", 10)
        assert hi.startswith(b"\x02VirtRig-ZPL,") and hi.endswith(b"\x03\r\n")

        # ~HS in READY state (sent fragmented 1 byte at a time!)
        l1, l2, _l3 = _parse_zpl_hs(await _query_tcp(host, port, b"~HS", 60, chunk_size=1))
        assert l1[1] == "0" and l1[2] == "0" and l1[3] == "0560" and l1[5] == "0"
        assert l2[2] == "0" and l2[3] == "0"

        # Inject MEDIA_OUT -> paper_out=1 and job rejected with PRINTER_BLOCKED
        dev.state.set("printer_status", "media_out")
        l1, l2, _ = _parse_zpl_hs(await _query_tcp(host, port, b"~HS", 60))
        assert l1[1] == "1" and l2[2] == "0"
        await _send_tcp(host, port, b"^XA^FO10,10^A0N,20,20^FDFAIL^FS^XZ")
        await _wait_jobs("status-zpl", 1)
        store = get_printer_store("status-zpl")
        assert store is not None
        assert store.list_jobs()[-1].completeness == RenderCompleteness.FAILED
        assert store.list_jobs()[-1].diagnostics[0].code == "PRINTER_BLOCKED"

        # Inject COVER_OPEN -> head_up=1
        dev.state.set("printer_status", "cover_open")
        l1, l2, _ = _parse_zpl_hs(await _query_tcp(host, port, b"~HS", 60))
        assert l1[1] == "0" and l2[2] == "1"

        # Recover to READY, test ~PP pause and ~PS resume via protocol commands
        dev.state.set("printer_status", "ready")
        l1, _, _ = _parse_zpl_hs(await _query_tcp(host, port, b"~PP~HS", 60))
        assert l1[2] == "1"
        l1, _, _ = _parse_zpl_hs(await _query_tcp(host, port, b"~PS~HS", 60))
        assert l1[2] == "0"

        # Trigger BUFFER_FULL (> 1024 B) -> buf_full=1, then recover via ~JA -> buf_full=0
        await _send_tcp(host, port, b"^XA" + b"X" * 1200 + b"^XZ")
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if dev.state.get("printer_status") == "buffer_full":
                break
            await asyncio.sleep(0.02)
        l1, _, _ = _parse_zpl_hs(await _query_tcp(host, port, b"~HS", 60))
        assert l1[5] == "1"
        l1, _, _ = _parse_zpl_hs(await _query_tcp(host, port, b"~JA~HS", 60))
        assert l1[5] == "0"
        assert dev.state.get("printer_status") == "ready"

        # Final valid job after recovery must render COMPLETE
        await _send_tcp(host, port, b"^XA^FO20,20^A0N,24,24^FDRECOVERED^FS^XZ")
        await _wait_jobs("status-zpl", 2)
        assert store.list_jobs()[-1].completeness == RenderCompleteness.COMPLETE


@requires_printing
async def test_tspl_immediate_status_query_faults_recovery_and_bitmap_safety() -> None:
    from virtrig.printing import get_printer_store

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="status-tspl",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0},
            )
        ]
    )
    async with SimulationEngine(cfg) as engine:
        dev = engine.devices.get("status-tspl")
        assert dev.address is not None
        host, port = dev.address.host, dev.address.port

        # Verify official TSC <ESC>!? bitmask across all fault states (incl. 1-byte fragmentation)
        expected_map = [
            ("ready", 0x00),
            ("cover_open", 0x01),
            ("paper_jam", 0x02),
            ("media_out", 0x04),
            ("ribbon_out", 0x08),
            ("paused", 0x10),
            ("buffer_full", 0x80),
            ("ready", 0x00),
        ]
        for status_name, expected_byte in expected_map:
            dev.state.set("printer_status", status_name)
            reply = await _query_tcp(host, port, b"\x1b!?", 1, chunk_size=1)
            assert reply == bytes([expected_byte]), (status_name, reply)

        # Binary BITMAP containing literal b"\x1b!?" bytes must NOT trigger false status reply
        bmp_payload = b"\x1b!?\xff"  # 4 bytes = 4 bytes wide x 1 dot high
        tspl_job = (
            b"SIZE 50 mm,70 mm\r\nCLS\r\nBITMAP 10,10,4,1,0," + bmp_payload + b"\r\nPRINT 1,1\r\n"
        )
        await _send_tcp(host, port, tspl_job)
        await _wait_jobs("status-tspl", 1)
        store = get_printer_store("status-tspl")
        assert store is not None
        jobs = store.list_jobs()
        assert len(jobs) == 1
        assert jobs[0].completeness == RenderCompleteness.COMPLETE


@requires_printing
async def test_escpos_status_faults_and_dle_enq_recovery() -> None:
    from virtrig.printing import get_printer_store

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="status-escpos",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "receipt_80mm",
                    "dpi": 203,
                    "limits": {"max_job_bytes": 1024},
                },
            )
        ]
    )
    async with SimulationEngine(cfg) as engine:
        dev = engine.devices.get("status-escpos")
        assert dev.address is not None
        host, port = dev.address.host, dev.address.port

        # PAUSED -> offline bit set on DLE EOT 1 -> recovered via DLE ENQ 1
        dev.state.set("printer_status", "paused")
        s1 = await _query_tcp(host, port, b"\x10\x04\x01", 1)
        assert s1[0] & 0x08
        s1_after = await _query_tcp(host, port, b"\x10\x05\x01\x10\x04\x01", 1)
        assert (s1_after[0] & 0x08) == 0
        assert dev.state.get("printer_status") == "ready"

        # BUFFER_FULL -> n=2 error bit (0x40) & n=3 unrecoverable (0x20) -> recovered via DLE ENQ 2
        await _send_tcp(host, port, b"\x1b@" + b"Z" * 1200 + b"\x1dV\x00")
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if dev.state.get("printer_status") == "buffer_full":
                break
            await asyncio.sleep(0.02)
        s23 = await _query_tcp(host, port, b"\x10\x04\x02\x10\x04\x03", 2)
        assert s23[0] & 0x40
        assert s23[1] & 0x20

        s1_rec = await _query_tcp(host, port, b"\x10\x05\x02\x10\x04\x01", 1)
        assert (s1_rec[0] & 0x08) == 0
        assert dev.state.get("printer_status") == "ready"

        # Print valid receipt after recovery
        await _send_tcp(host, port, b"\x1b@RECOVERED RECEIPT\n\x1dV\x00")
        await _wait_jobs("status-escpos", 1)
        store = get_printer_store("status-escpos")
        assert store is not None
        assert store.list_jobs()[-1].completeness == RenderCompleteness.COMPLETE


@requires_printing
async def test_synthetic_manufacturing_shipping_and_retail_workloads() -> None:
    from virtrig.printing import decode_barcodes_from_png, get_printer_store

    # 1) Manufacturing label (50x70 mm ZPL with :Z64: logo via ~DG/^XG + Code 128 + QR)
    logo_bytes = b"\xff\xff\x81\x81\xbd\xbd\x81\x81\xff\xff" * 2  # 2 B/row, 10 rows = 20 B
    mfg_zpl = (
        f"~DGR:MFG.GRF,20,2,{encode_zpl_z64(logo_bytes)}\r\n"
        "^XA^PW400^LL560\r\n"
        "^FO16,16^GB368,528,2^FS\r\n"
        "^FO28,28^XGR:MFG.GRF,2,2^FS\r\n"
        "^FO76,30^A0N,26,26^FDLOT-2026-0419^FS\r\n"
        "^FO28,80^A0N,22,22^FDNET WT: 12.50 KG^FS\r\n"
        "^FO28,130^BY2,2,80^BCN,80,Y,N,N^FDMFG-LOT-0419^FS\r\n"
        "^FO120,270^BQN,2,5^FDQA,https://virtrig.invalid/mfg/0419^FS\r\n"
        "^XZ\r\n"
    ).encode("ascii")

    # 2) Shipping label (100x150 mm TSPL2 with boxes + Code 128 + QR)
    ship_tspl = (
        b"SIZE 100 mm,150 mm\r\n"
        b"GAP 3 mm,0 mm\r\n"
        b"DIRECTION 1,0\r\n"
        b"CLS\r\n"
        b"BOX 20,20,780,1180,4\r\n"
        b'TEXT 40,40,"4",0,1,1,"SYNTHETIC CARRIER EXPRESS"\r\n'
        b'TEXT 40,110,"3",0,1,1,"SHIP TO: WAREHOUSE-B7"\r\n'
        b'BARCODE 60,220,"128",120,1,0,3,3,"SHIP-100150-99"\r\n'
        b'QRCODE 260,460,M,6,A,0,"https://virtrig.invalid/ship/99"\r\n'
        b"PRINT 1,1\r\n"
    )

    # 3) Retail receipt (80 mm ESC/POS with title + line items + Code 128 + QR + cut)
    qr_url = b"https://virtrig.invalid/pos/R80"
    qr_store_len = len(qr_url) + 3
    retail_esc = (
        b"\x1b@"
        b"\x1ba\x01\x1bE\x01SYNTHETIC RETAIL POS\n\x1bE\x00"
        b"\x1ba\x00Item A          12.00\nItem B           8.50\nTOTAL           20.50\n"
        b"\x1ba\x01"
        b"\x1dh\x50\x1dw\x02\x1dH\x02"
        b"\x1dk\x49\x0c{BPOS-80MM-1"
        b"\n"
        b"\x1d(k\x03\x001C\x05"
        + b"\x1d(k"
        + bytes([qr_store_len & 0xFF, (qr_store_len >> 8) & 0xFF])
        + b"1P0"
        + qr_url
        + b"\x1d(k\x03\x001Q0"
        + b"\n\n\x1dV\x00"
    )

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="wk-mfg-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0, "include_pdf": True},
            ),
            DeviceConfig(
                id="wk-ship-tspl",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "100x150", "dpmm": 8.0, "include_pdf": True},
            ),
            DeviceConfig(
                id="wk-pos-esc",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "receipt_80mm", "dpi": 203, "include_pdf": True},
            ),
        ]
    )

    async with SimulationEngine(cfg) as engine:
        await asyncio.gather(
            _send_tcp(
                engine.devices.get("wk-mfg-zpl").address.host,  # type: ignore[union-attr]
                engine.devices.get("wk-mfg-zpl").address.port,  # type: ignore[union-attr]
                mfg_zpl,
            ),
            _send_tcp(
                engine.devices.get("wk-ship-tspl").address.host,  # type: ignore[union-attr]
                engine.devices.get("wk-ship-tspl").address.port,  # type: ignore[union-attr]
                ship_tspl,
            ),
            _send_tcp(
                engine.devices.get("wk-pos-esc").address.host,  # type: ignore[union-attr]
                engine.devices.get("wk-pos-esc").address.port,  # type: ignore[union-attr]
                retail_esc,
            ),
        )
        await asyncio.gather(
            _wait_jobs("wk-mfg-zpl", 1),
            _wait_jobs("wk-ship-tspl", 1),
            _wait_jobs("wk-pos-esc", 1),
        )

        expectations = [
            ("wk-mfg-zpl", (50.0, 70.0), {"MFG-LOT-0419", "https://virtrig.invalid/mfg/0419"}),
            ("wk-ship-tspl", (100.0, 150.0), {"SHIP-100150-99", "https://virtrig.invalid/ship/99"}),
            ("wk-pos-esc", (80.0, None), {"POS-80MM-1", "https://virtrig.invalid/pos/R80"}),
        ]
        for dev_id, (exp_w, exp_h), exp_codes in expectations:
            store = get_printer_store(dev_id)
            assert store is not None
            job = store.list_jobs()[0]
            assert job.completeness == RenderCompleteness.COMPLETE, (dev_id, job.diagnostics)
            assert job.diagnostics == []
            page = job.pages[0]
            assert page.pdf_bytes is not None
            pdf_w, pdf_h = _extract_pdf_mediabox_mm(page.pdf_bytes)
            assert abs(pdf_w - exp_w) < 0.35
            if exp_h is not None:
                assert abs(pdf_h - exp_h) < 0.35
            decoded = {b.text for b in decode_barcodes_from_png(page.png_bytes)}
            assert exp_codes.issubset(decoded), (dev_id, decoded)


@requires_printing
async def test_repeated_startup_shutdown_no_fd_or_task_leaks() -> None:
    from virtrig.printing import get_printer_store

    proc = psutil.Process(os.getpid())
    fds_before = proc.num_fds() if hasattr(proc, "num_fds") else -1
    tasks_before = len(asyncio.all_tasks())

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="cycle-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0},
            ),
            DeviceConfig(
                id="cycle-tspl",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0},
            ),
        ]
    )

    for idx in range(5):
        async with SimulationEngine(cfg) as engine:
            dz = engine.devices.get("cycle-zpl")
            dt = engine.devices.get("cycle-tspl")
            assert dz.address is not None and dt.address is not None
            await _query_tcp(dz.address.host, dz.address.port, b"~HS", 60)
            await _query_tcp(dt.address.host, dt.address.port, b"\x1b!?", 1)
            await _send_tcp(
                dz.address.host,
                dz.address.port,
                f"^XA^FO10,10^A0N,20,20^FDCYCLE-{idx}^FS^XZ".encode("ascii"),
            )
            await _wait_jobs("cycle-zpl", 1)
        assert get_printer_store("cycle-zpl") is None
        assert get_printer_store("cycle-tspl") is None

    await asyncio.sleep(0.05)
    tasks_after = len(asyncio.all_tasks())
    assert tasks_after == tasks_before
    if fds_before >= 0:
        fds_after = proc.num_fds()
        assert fds_after <= fds_before + 1
