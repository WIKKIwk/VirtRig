"""Tests for bounded Zebra ZPL II ^GFA Alternative Data Compression (RLE) support.

References the official Zebra ZPL II Programming Guide Alternative Data Compression
Scheme: G-Y (1..19), g-z (20..400 in steps of 20, combinable), ',' (zero-fill row),
'!' (one-fill row), and ':' (repeat previous row).
"""

from __future__ import annotations

import asyncio
import importlib.util
import time
from pathlib import Path

import pytest

from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.engine import SimulationEngine
from virtrig.printing.models import RenderCompleteness, SecurityLimits
from virtrig.printing.zpl_parser import ZplBitmapElement, parse_zpl

HAS_PRINTING = importlib.util.find_spec("PIL") is not None and (
    importlib.util.find_spec("zxingcpp") is not None
)
requires_printing = pytest.mark.skipif(
    not HAS_PRINTING,
    reason="Optional virtrig[printing] dependencies (Pillow, zxing-cpp) not installed",
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "printing_interop"


def _parse_single_bitmap(
    raw_zpl: bytes, *, limits: SecurityLimits | None = None
) -> tuple[bytes, list[str]]:
    parsed = parse_zpl(raw_zpl, limits=limits)
    assert len(parsed.labels) == 1
    bmps = [el for el in parsed.labels[0].elements if isinstance(el, ZplBitmapElement)]
    assert len(bmps) == 1
    return bmps[0].bitmap_bytes, [d.code for d in parsed.diagnostics]


def test_zpl_gfa_rle_uppercase_and_lowercase_repeat_counts() -> None:
    # G=1, H=2, I=3, J=4 -> "G1H2I3J4" = "1" + "22" + "333" + "4444" (10 nibbles = 5 bytes)
    bmp1, d1 = _parse_single_bitmap(b"^XA^FO0,0^GFA,5,5,5,G1H2I3J4^FS^XZ")
    assert d1 == []
    assert bmp1 == bytes.fromhex("1223334444")

    # Y=19, g=20 -> combined "gY5" = 39 '5's + "A" = 40 nibbles = 20 bytes
    bmp2, d2 = _parse_single_bitmap(b"^XA^FO0,0^GFA,20,20,20,gY5A^FS^XZ")
    assert d2 == []
    assert bmp2 == bytes.fromhex("5" * 39 + "A")

    # h=40 + K=5 -> "hK0" = 45 '0's + "F" = 46 nibbles = 23 bytes
    bmp3, d3 = _parse_single_bitmap(b"^XA^FO0,0^GFA,23,23,23,hK0F^FS^XZ")
    assert d3 == []
    assert bmp3 == bytes.fromhex("0" * 45 + "F")

    # z=400 -> "zA" = 400 'A's = 200 bytes
    bmp4, d4 = _parse_single_bitmap(b"^XA^FO0,0^GFA,200,200,20,zA^FS^XZ")
    assert d4 == []
    assert bmp4 == b"\xaa" * 200


def test_zpl_gfa_rle_row_controls_comma_exclamation_and_colon() -> None:
    # 4 bytes/row (8 nibbles/row), 6 rows = 24 bytes:
    #   Row 0: "FF," -> FF000000 (mid-row zero fill)
    #   Row 1: ":"   -> FF000000 (repeat row 0)
    #   Row 2: "00!" -> 00FFFFFF (mid-row one fill)
    #   Row 3: ","   -> 00000000 (full-row zero fill at col 0)
    #   Row 4: "!"   -> FFFFFFFF (full-row one fill at col 0)
    #   Row 5: ":"   -> FFFFFFFF (repeat row 4)
    zpl = b"^XA^FO0,0^GFA,24,24,4,FF,:\r\n00!,!:^FS^XZ"
    bmp, diags = _parse_single_bitmap(zpl)
    assert diags == []
    assert bmp == (
        b"\xff\x00\x00\x00"
        + b"\xff\x00\x00\x00"
        + b"\x00\xff\xff\xff"
        + b"\x00\x00\x00\x00"
        + b"\xff\xff\xff\xff"
        + b"\xff\xff\xff\xff"
    )


def test_zpl_gfa_rle_malformed_and_unsupported_diagnostics() -> None:
    # 1) Invalid non-RLE character ('Z' is not in G..Y, '@' is invalid)
    _, d_inv = _parse_single_bitmap(b"^XA^FO0,0^GFA,4,4,2,ZZ@@^FS^XZ")
    assert "MALFORMED_GF" in d_inv

    # 2) Dangling repeat count at EOF
    _, d_eof = _parse_single_bitmap(b"^XA^FO0,0^GFA,4,4,2,FFFFG^FS^XZ")
    assert "MALFORMED_GF" in d_eof

    # 3) Dangling repeat count before row control
    _, d_ctrl = _parse_single_bitmap(b"^XA^FO0,0^GFA,4,4,2,G!!^FS^XZ")
    assert "MALFORMED_GF" in d_ctrl

    # 4) Colon on first row (no previous row)
    _, d_col0 = _parse_single_bitmap(b"^XA^FO0,0^GFA,4,4,2,:!^FS^XZ")
    assert "MALFORMED_GF" in d_col0

    # 5) Colon mid-row
    _, d_col_mid = _parse_single_bitmap(b"^XA^FO0,0^GFA,4,4,2,FF:00^FS^XZ")
    assert "MALFORMED_GF" in d_col_mid

    # 6) Explicit UNSUPPORTED_COMMAND on :Z64: / :B64: (never misinterpreted as row repeat)
    _, d_z64 = _parse_single_bitmap(b"^XA^FO0,0^GFA,16,16,2,:Z64:eJxjYGBgAAAABAAB:0000^FS^XZ")
    assert "UNSUPPORTED_COMMAND" in d_z64
    assert "MALFORMED_GF" not in d_z64


def test_zpl_gfa_rle_decompression_bomb_is_strictly_bounded() -> None:
    # 1) Small declared total_bytes with huge RLE repeat bomb ("z"*5000 + "F" = 2,000,000 nibbles)
    bomb1 = b"^XA^FO0,0^GFA,16,16,2," + b"z" * 5000 + b"F^FS^XZ"
    t0 = time.perf_counter()
    bmp1, d1 = _parse_single_bitmap(bomb1)
    dt1 = time.perf_counter() - t0
    assert "GF_DECOMPRESSION_LIMIT" in d1
    assert len(bmp1) <= 16
    assert dt1 < 0.2

    # 2) Huge declared total_bytes bounded by tight SecurityLimits.max_pixels (10_000 bits = 1250 B)
    tight = SecurityLimits(max_pixels=10_000)
    bomb2 = b"^XA^FO0,0^GFA,500000,500000,50," + b"z" * 1000 + b"F^FS^XZ"
    t1 = time.perf_counter()
    bmp2, d2 = _parse_single_bitmap(bomb2, limits=tight)
    dt2 = time.perf_counter() - t1
    assert "GF_DECOMPRESSION_LIMIT" in d2
    assert len(bmp2) <= 1250
    assert dt2 < 0.2


@requires_printing
async def test_zpl_gfa_rle_golden_fixture_and_fragmented_tcp_parity() -> None:
    from virtrig.printing import (
        MediaConfig,
        PillowZplBackend,
        compare_png_images,
        decode_barcodes_from_png,
        get_printer_store,
    )

    zpl_rle = (FIXTURES_DIR / "zpl_gfa_rle_logo_50x70.zpl").read_bytes()
    golden_png = (FIXTURES_DIR / "zpl_gfa_rle_logo_50x70.png").read_bytes()

    # Offline render matches committed golden PNG bit-for-bit
    pages, diags, comp, _ = PillowZplBackend().render(
        zpl_rle,
        MediaConfig.preset("50x70", dpmm=8.0),
        include_pdf=True,
        include_svg=True,
    )
    assert comp == RenderCompleteness.COMPLETE
    assert diags == []
    diff = compare_png_images(golden_png, pages[0].png_bytes, max_mae=0.0, max_diff_ratio=0.0)
    assert diff.matches is True
    assert diff.mean_abs_error == 0.0
    assert {b.text for b in decode_barcodes_from_png(pages[0].png_bytes)} == {
        "RLE-GFA-01",
        "https://virtrig.invalid/zpl/gfa-rle",
    }

    # Live loopback TCP with 5-byte fragmentation matches golden PNG bit-for-bit
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="rle-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0},
            )
        ]
    )
    async with SimulationEngine(cfg) as engine:
        dev = engine.devices.get("rle-zpl")
        assert dev.address is not None
        _reader, writer = await asyncio.open_connection(dev.address.host, dev.address.port)
        try:
            for idx in range(0, len(zpl_rle), 5):
                writer.write(zpl_rle[idx : idx + 5])
                await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

        store = get_printer_store("rle-zpl")
        assert store is not None
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            if len(store.list_jobs()) >= 1:
                break
            await asyncio.sleep(0.02)
        job = store.list_jobs()[0]
        assert job.completeness == RenderCompleteness.COMPLETE
        assert job.diagnostics == []
        tcp_diff = compare_png_images(
            golden_png, job.pages[0].png_bytes, max_mae=0.0, max_diff_ratio=0.0
        )
        assert tcp_diff.matches is True
        assert tcp_diff.mean_abs_error == 0.0
