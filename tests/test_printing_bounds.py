"""Independent framing, retention and allocation controls for existing printer dialects."""

from __future__ import annotations

import importlib.util
import socket
import struct
from typing import Any
from unittest.mock import patch

import pytest

from virtrig import DeviceConfig, EngineConfig, TransportConfig
from virtrig.printing import (
    MediaConfig,
    PillowEscPosBackend,
    PillowZplBackend,
    PrintAssertions,
    PrintJobStore,
    SecurityLimits,
    get_printer_store,
    parse_escpos,
    parse_zpl,
)
from virtrig.printing.adapters import EscPosPrinterAdapter
from virtrig.printing.barcodes import (
    RasterLimitError,
    render_1d_barcode,
    render_datamatrix,
    render_qr_code,
)
from virtrig.printing.escpos_parser import next_stream_command
from virtrig.state import DeviceStateStore
from virtrig.testing import SyncSimulationHarness
from virtrig.transport.base import ConnectionContext

PRINTING = pytest.mark.skipif(
    importlib.util.find_spec("PIL") is None, reason="requires printing extra"
)
CUT = b"\x1dV\x00"
QUERY = b"\x10\x04\x01"
BINARY = CUT + QUERY + b"\x1dVA\x17"
RASTER = b"\x1dv0\x00" + struct.pack("<HH", len(BINARY), 1) + BINARY
LIMIT = SecurityLimits(max_elements_per_page=10, max_pixels=10_000)


@pytest.mark.parametrize(
    "command", [b"^GB10,10,1^FS", b"^GC15,2^FS", b"^GFA,1,1,1,FF^FS", b"^FDX^FS", b"^BC^FD123^FS"]
)
def test_zpl_element_budget_per_page(command: bytes) -> None:
    page = b"^XA" + 9 * b"^GB1,1,1^FS" + 4 * command + b"^XZ"
    parsed = parse_zpl(page * 2, limits=LIMIT)
    assert [len(label.elements) for label in parsed.labels] == [10, 10]
    assert [d.code for d in parsed.diagnostics] == ["ELEMENT_LIMIT_EXCEEDED"] * 2


@pytest.mark.parametrize(
    "command",
    [
        b"a\n",
        b"\x1bd\x01",
        b"\x1bJ\x01",
        RASTER,
        b"\x1dkI\x03{BA",
        b"\x1d(k\x04\x001P0A\x1d(k\x03\x001Q0",
    ],
)
def test_receipt_element_and_page_caps(command: bytes) -> None:
    sec = SecurityLimits(max_elements_per_page=10, max_pages_per_job=1)
    raw = 12 * command + CUT
    parsed = parse_escpos(raw, limits=sec)
    assert [len(receipt.items) for receipt in parsed.receipts] == [10]
    assert [d.code for d in parsed.diagnostics] == ["ELEMENT_LIMIT_EXCEEDED"]
    two = parse_escpos(raw * 2, limits=sec)
    assert len(two.receipts) == 1
    assert [d.code for d in two.diagnostics] == ["ELEMENT_LIMIT_EXCEEDED", "PAGE_LIMIT_EXCEEDED"]


@pytest.mark.parametrize(
    "blob",
    [
        RASTER,
        b"\x1d(k" + struct.pack("<H", len(BINARY)) + BINARY,
        b"\x1dkI" + bytes([len(BINARY)]) + BINARY,
        b"\x1dk\x04\x1dVA\x12\x00",
        b"\x1bp" + CUT,
    ],
)
def test_control_bytes_are_data_at_every_fragment_boundary(blob: bytes) -> None:
    real_cut = b"\x1dVA\x01"
    stream = blob + real_cut
    for split in range(len(stream)):
        buf = bytearray(stream[:split])
        cursor, end = next_stream_command(buf, 0)
        assert end is None
        buf.extend(stream[split:])
        assert next_stream_command(buf, cursor) == (len(blob), len(stream))


@PRINTING
async def test_bytewise_raster_and_coalesced_status_controls() -> None:
    state = DeviceStateStore("pos")
    adapter = EscPosPrinterAdapter()
    context = ConnectionContext("client", "pos", "test")
    await adapter.on_connect(state, context)
    for byte in RASTER + CUT:
        reply = await adapter.handle_frame(bytes([byte]), state, context)
        assert reply.payload is None
    reply = await adapter.handle_frame(QUERY * 2 + b"second" + CUT, state, context)
    assert reply.payload == b"\x12\x12"
    await adapter.on_disconnect(state, context)
    jobs = adapter.store.list_jobs()
    assert [j.raw_bytes for j in jobs] == [RASTER + CUT, b"second" + CUT]
    assert not jobs[0].diagnostics
    assert adapter.printer_state.buffer_used_bytes == 0


@PRINTING
def test_tcp_raster_status_and_cut() -> None:
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="receipt",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", port=0),
            )
        ]
    )
    with SyncSimulationHarness(cfg) as sim:
        store = get_printer_store("receipt")
        assert isinstance(store, PrintJobStore)
        with socket.create_connection(sim.get_address("receipt"), timeout=3) as client:
            for byte in RASTER + CUT + QUERY:
                client.sendall(bytes([byte]))
            assert client.recv(1) == b"\x12"
            PrintAssertions(store).wait_for_jobs(1)
    assert [(j.raw_bytes, j.diagnostics) for j in store.list_jobs()] == [(RASTER + CUT, [])]


@PRINTING
@pytest.mark.parametrize(
    "cmd",
    [
        b"^GB120,120,2",
        b"^GC120,2",
        b"^GFA,1500,1500,15,FF",
        b"^A0N,20,20^FB600,1^FDX^FS",
        b"^A0N,20,80^FB600,1^FDX^FS",
        b"^BY3^BCN,200,N^FD123456^FS",
        b"^BQN,2,8^FDQA,QC-24^FS",
    ],
)
def test_zpl_intermediates_are_checked_before_allocation(cmd: bytes) -> None:
    from PIL import Image

    with patch.object(Image, "new", wraps=Image.new) as create:
        _, diags, _, _ = PillowZplBackend().render(
            b"^XA^PW80^LL80" + cmd + b"^XZ", MediaConfig.preset("50x70"), limits=LIMIT
        )
    assert any(d.code == "RASTER_TOO_LARGE" for d in diags)
    assert create.called
    assert all(c.args[1][0] * c.args[1][1] <= LIMIT.max_pixels for c in create.call_args_list)


@PRINTING
def test_native_barcode_rasters_are_preflighted() -> None:
    import zxingcpp
    from PIL import Image

    with (
        patch.object(zxingcpp, "write_barcode_to_image") as write,
        patch.object(Image, "new") as new,
    ):
        with pytest.raises(RasterLimitError):
            render_datamatrix("QC-24", scale=16, max_pixels=10_000)
        with pytest.raises(RasterLimitError):
            render_1d_barcode("code128", "123456", height_px=200, max_pixels=10_000)
        write.assert_not_called()
        new.assert_not_called()


@PRINTING
def test_receipt_scratch_bitmap_scaling_and_cumulative_caps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PIL import Image

    create = Image.new
    sizes: list[tuple[int, int]] = []

    def tracked(mode: str, size: tuple[int, int], *args: Any, **kw: Any) -> Any:
        sizes.append(size)
        return create(mode, size, *args, **kw)

    monkeypatch.setattr(Image, "new", tracked)
    renderer = PillowEscPosBackend()
    media = MediaConfig(name="small", width_mm=10, height_mm=10, dpmm=8)
    for raw in (
        b"\x1dv0\x00" + struct.pack("<HH", 15, 120) + bytes(15 * 120),
        b"\x1d!3" + b"X" * 20 + b"\n",
    ):
        _, diagnostics, _, _ = renderer.render(raw + CUT, media, limits=LIMIT)
        assert any(d.code == "RASTER_TOO_LARGE" for d in diagnostics)
    pages, diagnostics, _, _ = renderer.render(
        CUT * 2, media, limits=SecurityLimits(max_total_pixels_per_job=10000)
    )
    assert len(pages) == 1 and diagnostics[-1].code == "MAX_TOTAL_PIXELS_EXCEEDED"
    pages, _, _, _ = renderer.render(CUT, MediaConfig.preset("receipt_80mm"), limits=LIMIT)
    assert not pages
    assert sizes and all(w * h <= 10_000 for w, h in sizes)


@PRINTING
def test_short_payload_is_standard_qr_with_four_clear_modules() -> None:
    import zxingcpp
    from PIL import ImageOps

    image = render_qr_code("QC-24", scale=4)
    dark_bounds = ImageOps.invert(image).getbbox()
    assert dark_bounds == (16, 16, image.width - 16, image.height - 16)
    found = zxingcpp.read_barcodes(image)
    assert [(code.format.name, code.text) for code in found] == [("QRCode", "QC-24")]
