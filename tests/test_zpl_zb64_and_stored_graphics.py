"""Tests for official Zebra ZPL II :Z64:/:B64: decoding and bounded ~DG/^XG stored graphics.

Specification references:
- Zebra ZPL II Programming Guide: Graphic Field (^GF), Download Graphics (~DG),
  Recall Graphic (^XG), and ZB64 (:Z64: / :B64:) MIME Base64 + zlib + CRC-16-CCITT
  (polynomial 0x1021, initial value 0x0000, '0000' checksum bypass).
"""

from __future__ import annotations

import asyncio
import base64
import importlib.util
import time
import zlib

import pytest

from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.engine import SimulationEngine
from virtrig.printing.models import RenderCompleteness, SecurityLimits
from virtrig.printing.zpl_parser import (
    ZplBitmapElement,
    ZplGraphicStore,
    ZplStoredGraphic,
    encode_zpl_b64,
    encode_zpl_z64,
    normalize_zpl_graphic_key,
    parse_zpl,
    zpl_crc16_ccitt,
)

HAS_PRINTING = importlib.util.find_spec("PIL") is not None and (
    importlib.util.find_spec("zxingcpp") is not None
)
requires_printing = pytest.mark.skipif(
    not HAS_PRINTING,
    reason="Optional virtrig[printing] dependencies (Pillow, zxing-cpp) not installed",
)


def _sample_logo_bytes() -> tuple[bytes, int, int]:
    """Deterministic 32x16 monochrome logo (4 bytes/row, 16 rows = 64 bytes)."""
    bpr = 4
    rows = 16
    buf = bytearray()
    for r in range(rows):
        if r in (0, 1, rows - 2, rows - 1):
            buf.extend(b"\xff\xff\xff\xff")
        elif r % 2 == 0:
            buf.extend(b"\xc0\xf0\x0f\x03")
        else:
            buf.extend(b"\xc0\x0f\xf0\x03")
    return bytes(buf), bpr, rows


def test_zpl_crc16_ccitt_standard_vector() -> None:
    # Official CRC-16/XMODEM (CCITT poly 0x1021, init 0x0000) check value for "123456789"
    assert zpl_crc16_ccitt(b"123456789") == 0x31C3


def test_zpl_z64_and_b64_decode_with_crc_and_bypass() -> None:
    raw, bpr, _rows = _sample_logo_bytes()
    total = len(raw)

    z64 = encode_zpl_z64(raw)
    b64 = encode_zpl_b64(raw)
    assert z64.startswith(":Z64:")
    assert b64.startswith(":B64:")

    # Valid :Z64:, lowercase CRC, whitespace inside Base64, and '0000' bypass
    z64_parts = z64.split(":")
    z64_lower_crc = f":Z64:{z64_parts[2][:10]}\r\n{z64_parts[2][10:]}:{z64_parts[3].lower()}"
    z64_bypass = f":Z64:{z64_parts[2]}:0000"

    for encoded in (z64, b64, z64_lower_crc, z64_bypass):
        zpl = f"^XA^FO10,10^GFA,{total},{total},{bpr},{encoded}^FS^XZ".encode("ascii")
        parsed = parse_zpl(zpl)
        assert parsed.diagnostics == [], parsed.diagnostics
        assert len(parsed.labels) == 1
        bmps = [e for e in parsed.labels[0].elements if isinstance(e, ZplBitmapElement)]
        assert len(bmps) == 1
        assert bmps[0].bitmap_bytes == raw


def test_zpl_zb64_crc_mismatch_malformed_and_decompression_bomb() -> None:
    raw, bpr, _ = _sample_logo_bytes()
    total = len(raw)
    z64 = encode_zpl_z64(raw)
    parts = z64.split(":")
    bad_crc_int = (int(parts[3], 16) ^ 0x0001) or 0x0001
    bad_z64 = f":Z64:{parts[2]}:{bad_crc_int:04X}"

    # 1) Corrupted CRC must be rejected and NOT silently render a bitmap
    parsed_bad_crc = parse_zpl(
        f"^XA^FO0,0^GFA,{total},{total},{bpr},{bad_z64}^FS^XZ".encode("ascii")
    )
    assert any(d.code == "GF_CRC_MISMATCH" for d in parsed_bad_crc.diagnostics)
    assert not any(
        isinstance(e, ZplBitmapElement) for lbl in parsed_bad_crc.labels for e in lbl.elements
    )

    # 2) Malformed syntax, bad CRC length, bad Base64, bad zlib stream
    for bad_payload in (
        ":Z64:missing_crc_colon",
        ":Z64:AAAA:12",
        ":B64:not!valid!base64:0000",
        f":Z64:{base64.b64encode(b'not-zlib-bytes').decode('ascii')}:0000",
    ):
        p = parse_zpl(f"^XA^FO0,0^GFA,16,16,2,{bad_payload}^FS^XZ".encode("ascii"))
        assert any(d.code == "MALFORMED_GF" for d in p.diagnostics), bad_payload

    # 3) Zlib decompression bomb: 4 MiB zeros compressed into ~4 KiB declared as 64 bytes
    huge_compressed = zlib.compress(b"\x00" * (4 * 1024 * 1024))
    bomb_b64 = base64.b64encode(huge_compressed)
    bomb_crc = zpl_crc16_ccitt(bomb_b64)
    bomb_zpl = (
        f"^XA^FO0,0^GFA,64,64,4,:Z64:{bomb_b64.decode('ascii')}:{bomb_crc:04X}^FS^XZ"
    ).encode("ascii")
    t0 = time.perf_counter()
    p_bomb = parse_zpl(bomb_zpl)
    elapsed = time.perf_counter() - t0
    assert any(d.code == "GF_DECOMPRESSION_LIMIT" for d in p_bomb.diagnostics)
    assert elapsed < 0.25


def test_zpl_graphic_key_validation_and_bounded_store_eviction() -> None:
    assert normalize_zpl_graphic_key("R:LOGO.GRF") == "R:LOGO.GRF"
    assert normalize_zpl_graphic_key("logo") == "R:LOGO.GRF"
    assert normalize_zpl_graphic_key("e:badge_01.grf") == "E:BADGE_01.GRF"

    for unsafe in (
        "",
        "../ETC/PASSWD.GRF",
        "R:../EVIL.GRF",
        "R:SUB/LOGO.GRF",
        "R:SUB\\LOGO.GRF",
        "C:LOGO.GRF",
        "R:LOGO.ZPL",
        "R:LOGO\x00.GRF",
    ):
        assert normalize_zpl_graphic_key(unsafe) is None, unsafe

    limits = SecurityLimits(
        max_stored_graphics=2,
        max_stored_graphic_bytes=1024,
        max_total_graphic_store_bytes=4096,
    )
    store = ZplGraphicStore(limits=limits)

    ok_big, err = store.put(ZplStoredGraphic("R:BIG.GRF", 32, 64, b"\xff" * 2048))
    assert not ok_big and err is not None
    assert len(store) == 0

    for name in ("R:G1.GRF", "R:G2.GRF", "R:G3.GRF"):
        ok, err = store.put(ZplStoredGraphic(name, 8, 8, b"\xaa" * 64))
        assert ok and err is None

    # FIFO eviction: G1 evicted, G2 and G3 retained
    assert store.keys() == ("R:G2.GRF", "R:G3.GRF")
    assert store.total_bytes == 128
    store.clear()
    assert len(store) == 0 and store.total_bytes == 0


@requires_printing
def test_zpl_z64_b64_and_dg_xg_pixel_parity_and_magnification() -> None:
    from virtrig.printing import MediaConfig, PillowZplBackend, compare_png_images

    raw, bpr, rows = _sample_logo_bytes()
    total = len(raw)
    media = MediaConfig.preset("50x70", dpmm=8.0)

    zpl_hex = f"^XA^FO40,40^GFA,{total},{total},{bpr},{raw.hex().upper()}^FS^XZ".encode("ascii")
    zpl_z64 = f"^XA^FO40,40^GFA,{total},{total},{bpr},{encode_zpl_z64(raw)}^FS^XZ".encode("ascii")
    zpl_b64 = f"^XA^FO40,40^GFA,{total},{total},{bpr},{encode_zpl_b64(raw)}^FS^XZ".encode("ascii")
    zpl_dg_xg = (
        f"~DGR:LOGO.GRF,{total},{bpr},{encode_zpl_z64(raw)}\n^XA^FO40,40^XGR:LOGO.GRF,1,1^FS^XZ"
    ).encode("ascii")

    backend = PillowZplBackend()
    p_hex, d_hex, c_hex, _ = backend.render(zpl_hex, media)
    assert c_hex == RenderCompleteness.COMPLETE and d_hex == []

    for candidate in (zpl_z64, zpl_b64, zpl_dg_xg):
        pages, diags, comp, _ = backend.render(candidate, media)
        assert comp == RenderCompleteness.COMPLETE and diags == []
        diff = compare_png_images(
            p_hex[0].png_bytes, pages[0].png_bytes, max_mae=0.0, max_diff_ratio=0.0
        )
        assert diff.matches is True and diff.mean_abs_error == 0.0

    # Magnification mx=3, my=2 must scale element box cleanly to (32*3, 16*2) = (96, 32)
    zpl_scaled = (
        f"~DGR:LOGO.GRF,{total},{bpr},{encode_zpl_z64(raw)}\n^XA^FO20,30^XGR:LOGO.GRF,3,2^FS^XZ"
    ).encode("ascii")
    p_sc, d_sc, c_sc, _ = backend.render(zpl_scaled, media)
    assert c_sc == RenderCompleteness.COMPLETE and d_sc == []
    assert p_sc[0].element_boxes == (("bitmap", (20, 30, 20 + bpr * 8 * 3, 30 + rows * 2)),)

    # Missing graphic & path traversal produce explicit PARTIAL diagnostics
    zpl_bad_xg = b"^XA^FO10,10^XGR:MISSING.GRF,1,1^FS^FO10,40^XG../BAD.GRF,1,1^FS^XZ"
    _, d_bad, c_bad, _ = backend.render(zpl_bad_xg, media)
    assert c_bad == RenderCompleteness.PARTIAL
    codes = {d.code for d in d_bad}
    assert "GRAPHIC_NOT_FOUND" in codes
    assert "INVALID_GRAPHIC_NAME" in codes

    # Magnification raster-bomb guard
    tight = SecurityLimits(max_pixels=10_000)
    big_raw = b"\xff" * 400  # 160 x 20 px = 3,200 px; 10x10 = 320,000 px > 10,000
    zpl_mag_bomb = (
        f"~DGR:WIDE.GRF,400,20,{encode_zpl_z64(big_raw)}\n^XA^FO0,0^XGR:WIDE.GRF,10,10^FS^XZ"
    ).encode("ascii")
    _, d_mb, _, _ = backend.render(zpl_mag_bomb, media, limits=tight)
    assert any(d.code == "RASTER_TOO_LARGE" for d in d_mb)


@requires_printing
async def test_zpl_dg_xg_cross_connection_tcp_persistence_and_cleanup() -> None:
    from virtrig.printing import get_printer_store

    raw, bpr, rows = _sample_logo_bytes()
    total = len(raw)
    dg_cmd = f"~DGR:BADGE.GRF,{total},{bpr},{encode_zpl_z64(raw)}\r\n".encode("ascii")
    xg_job = b"^XA^FO30,30^XGR:BADGE.GRF,2,2^FS^XZ"

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="dg-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0},
            )
        ]
    )

    async with SimulationEngine(cfg) as engine:
        dev = engine.devices.get("dg-zpl")
        assert dev.address is not None
        host, port = dev.address.host, dev.address.port

        # Connection 1: download graphic in 7-byte fragmented chunks and close
        _r1, w1 = await asyncio.open_connection(host, port)
        try:
            for off in range(0, len(dg_cmd), 7):
                w1.write(dg_cmd[off : off + 7])
                await w1.drain()
        finally:
            w1.close()
            await w1.wait_closed()

        # Connection 2: query ~HS (must report 001 graphic stored) and print label recalling BADGE
        r2, w2 = await asyncio.open_connection(host, port)
        try:
            w2.write(b"~HS")
            await w2.drain()
            hs_reply = await asyncio.wait_for(r2.read(256), timeout=3.0)
            lines = hs_reply.decode("ascii").strip().splitlines()
            assert len(lines) == 3
            line2_fields = lines[1].strip("\x02\x03").split(",")
            assert line2_fields[10] == "001"

            w2.write(xg_job)
            await w2.drain()
        finally:
            w2.close()
            await w2.wait_closed()

        store = get_printer_store("dg-zpl")
        assert store is not None
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if len(store.list_jobs()) >= 1:
                break
            await asyncio.sleep(0.02)

        # Standalone ~DG must NOT have produced a spurious failed/interrupted job
        jobs = store.list_jobs()
        assert len(jobs) == 1
        assert jobs[0].completeness == RenderCompleteness.COMPLETE
        assert jobs[0].diagnostics == []
        assert jobs[0].pages[0].element_boxes == (
            ("bitmap", (30, 30, 30 + bpr * 8 * 2, 30 + rows * 2)),
        )

    # Shutdown deterministically clears adapter graphic store and registry
    assert get_printer_store("dg-zpl") is None


def test_zpl_zb64_lowercase_tag_and_truncated_zlib_rejected() -> None:
    raw, bpr, _ = _sample_logo_bytes()
    total = len(raw)
    z64 = encode_zpl_z64(raw)
    # Lowercase :z64: prefix is accepted cleanly
    lower_z64 = ":z64:" + z64[5:]
    parsed_ok = parse_zpl(f"^XA^FO0,0^GFA,{total},{total},{bpr},{lower_z64}^FS^XZ".encode("ascii"))
    assert parsed_ok.diagnostics == []
    bmps = [e for e in parsed_ok.labels[0].elements if isinstance(e, ZplBitmapElement)]
    assert len(bmps) == 1 and bmps[0].bitmap_bytes == raw

    # Truncated zlib stream (missing Adler-32 trailer -> decomp.eof == False) must fail cleanly
    full_comp = zlib.compress(raw)
    trunc_b64 = base64.b64encode(full_comp[:-4])
    trunc_crc = zpl_crc16_ccitt(trunc_b64)
    trunc_zpl = (
        f"^XA^FO0,0^GFA,{total},{total},{bpr},:Z64:{trunc_b64.decode('ascii')}:{trunc_crc:04X}^FS^XZ"
    ).encode("ascii")
    parsed_trunc = parse_zpl(trunc_zpl)
    assert any(d.code == "MALFORMED_GF" for d in parsed_trunc.diagnostics)


@requires_printing
async def test_zpl_multiline_mime_base64_dg_and_concurrent_dg_render_race() -> None:
    from virtrig.printing import get_printer_store

    raw, bpr, rows = _sample_logo_bytes()
    total = len(raw)
    z64 = encode_zpl_z64(raw)
    parts = z64.split(":")
    # Wrap Base64 across multiple CRLF lines (MIME-style)
    b64_wrapped = "\r\n".join(parts[2][i : i + 12] for i in range(0, len(parts[2]), 12))
    dg_multiline = f"~DGR:WRAP.GRF,{total},{bpr},:Z64:{b64_wrapped}:{parts[3]}\r\n".encode("ascii")
    concurrent_label = b"^XA^FO10,10^A0N,20,20^FDCONCURRENT^FS^XZ"

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="race-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0},
            )
        ]
    )
    async with SimulationEngine(cfg) as engine:
        dev = engine.devices.get("race-zpl")
        assert dev.address is not None
        host, port = dev.address.host, dev.address.port

        async def _send_raw(payload: bytes, chunk: int = 16) -> None:
            _r, w = await asyncio.open_connection(host, port)
            try:
                for off in range(0, len(payload), chunk):
                    w.write(payload[off : off + chunk])
                    await w.drain()
                    await asyncio.sleep(0.002)
            finally:
                w.close()
                await w.wait_closed()

        # Run multiple concurrent labels alongside multi-line ~DG download
        await asyncio.gather(
            _send_raw(concurrent_label),
            _send_raw(dg_multiline, chunk=9),
            _send_raw(concurrent_label),
            _send_raw(concurrent_label),
        )

        # Wait for the 3 concurrent labels, then recall WRAP.GRF — must NOT have been wiped!
        store = get_printer_store("race-zpl")
        assert store is not None
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if len(store.list_jobs()) >= 3:
                break
            await asyncio.sleep(0.02)

        await _send_raw(b"^XA^FO15,15^XGR:WRAP.GRF,2,1^FS^XZ")
        deadline2 = time.monotonic() + 5.0
        while time.monotonic() < deadline2:
            if len(store.list_jobs()) >= 4:
                break
            await asyncio.sleep(0.02)

        last_job = store.list_jobs()[-1]
        assert last_job.completeness == RenderCompleteness.COMPLETE, last_job.diagnostics
        assert last_job.diagnostics == []
        assert last_job.pages[0].element_boxes == (
            ("bitmap", (15, 15, 15 + bpr * 8 * 2, 15 + rows)),
        )
