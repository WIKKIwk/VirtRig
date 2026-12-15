"""Verify loop ownership, connection accounting and final receipt bounds."""

from __future__ import annotations

import asyncio
import threading
from unittest.mock import DEFAULT, patch

import pytest

from virtrig.printing import MediaConfig, PillowEscPosBackend, RenderCompleteness, SecurityLimits
from virtrig.printing.adapters import EscPosPrinterAdapter, ZplPrinterAdapter
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext

pytest.importorskip("PIL")
pytest.importorskip("zxingcpp")

ZPL = b"^XA^FO10,10^GB20,10,2^FS^XZ"
RECEIPT = b"test\n\x1dV\x00"


@pytest.mark.parametrize(
    ("adapter_type", "frame"),
    [(ZplPrinterAdapter, ZPL), (EscPosPrinterAdapter, RECEIPT)],
)
async def test_cancel_joins_render_and_orders_stock(
    adapter_type: type[ZplPrinterAdapter] | type[EscPosPrinterAdapter], frame: bytes
) -> None:
    loop = asyncio.get_running_loop()
    started = asyncio.Event()
    release = threading.Event()
    owner = threading.get_ident()
    state = DeviceStateStore("unit")
    adapter = adapter_type({"media_remaining_labels": 1})
    render = adapter.backend.render
    store = adapter.store.add

    def wait_for_loop(*args: object, **kwargs: object) -> object:
        assert threading.get_ident() != owner
        loop.call_soon_threadsafe(started.set)
        assert release.wait(5)
        return DEFAULT

    def publish(*args: object, **kwargs: object) -> object:
        assert threading.get_ident() == owner
        return DEFAULT

    with (
        patch.object(adapter.backend, "render", wraps=render) as renderer,
        patch.object(adapter.store, "add", wraps=store) as add,
    ):
        renderer.side_effect = wait_for_loop
        add.side_effect = publish
        first = asyncio.create_task(
            adapter.handle_frame(frame, state, ConnectionContext("first", "unit", "local"))
        )
        try:
            await asyncio.wait_for(started.wait(), 3)
            first.cancel()
            await asyncio.sleep(0)
            second = asyncio.create_task(
                adapter.handle_frame(frame, state, ConnectionContext("second", "unit", "local"))
            )
            await asyncio.sleep(0)
            first.cancel()
            await asyncio.sleep(0)
            assert not first.done() and not second.done()
            assert adapter.store.count() == 0
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await first
        await second
        assert renderer.call_count == 1 and add.call_count == 2
    assert state.get("media_remaining_labels") == 0
    assert state.get("pages_printed") == 1
    assert state.get("jobs_failed") == 1
    last = adapter.store.latest()
    assert last and last.diagnostics[0].code == "PRINTER_BLOCKED"


async def test_disconnect_rechecks_new_fault_before_publishing() -> None:
    adapter = ZplPrinterAdapter({"media_remaining_labels": 3})
    state = DeviceStateStore("unit")
    context = ConnectionContext("first", "unit", "local")
    await adapter.handle_frame(ZPL[:-3], state, context)
    loop = asyncio.get_running_loop()
    original = adapter.backend.render

    def inject_fault() -> None:
        state.set("printer_status", "paused")

    def schedule(*args: object, **kwargs: object) -> object:
        loop.call_soon_threadsafe(inject_fault)
        return DEFAULT

    with patch.object(adapter.backend, "render", wraps=original) as render:
        render.side_effect = schedule
        await adapter.on_disconnect(state, context)
    job = adapter.store.latest()
    assert job and job.interrupted and job.completeness == RenderCompleteness.FAILED
    assert state.get("printer_status") == "paused" and state.get("media_remaining_labels") == 3


async def test_overflow_preserves_other_connection_byte_count() -> None:
    adapter = ZplPrinterAdapter({"limits": {"max_job_bytes": 1024}})
    state = DeviceStateStore("unit")
    await adapter.handle_frame(b"^XA", state, ConnectionContext("a", "unit", "local"))
    await adapter.handle_frame(b"x" * 1025, state, ConnectionContext("b", "unit", "local"))
    assert state.get("buffer_used_bytes") == 3


@pytest.mark.parametrize("height", [16, 17, 80])
def test_final_receipt_image_respects_printable_bottom(height: int) -> None:
    media = MediaConfig.preset("receipt_58mm", dpmm=8)
    # 64 dots of paper, with 16 dots at the top and 32 at the bottom.
    data = b"\x1dv0\x00\x01\x00" + height.to_bytes(2, "little") + b"\xff" * height
    pages, diagnostics, status, _ = PillowEscPosBackend().render(
        data, media, limits=SecurityLimits(max_pixels=64 * media.width_dots)
    )
    assert pages[0].height_px == 64 and pages[0].clipped == (height > 16)
    assert [d.code for d in diagnostics] == (["CONTENT_CLIPPED"] if height > 16 else [])
    # Clipping is a separate flag on otherwise supported receipts.
    assert status == RenderCompleteness.COMPLETE
