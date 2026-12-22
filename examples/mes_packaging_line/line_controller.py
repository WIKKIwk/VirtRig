"""Runnable multi-device ERP/MES packaging & dispatch line controller.

Demonstrates an unmodified client orchestrating 7 real loopback industrial
devices simultaneously (MT-SICS scale, Modbus TCP PLC & energy meter, Modbus
RTU-over-TCP temperature controller, and ZPL II / TSPL2 / ESC/POS printers)
with status polling, retries, and independent rendered output verification.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import binascii
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.framer import FramerType

PROFILE_PATH = Path(__file__).resolve().parent / "profile.yaml"


@dataclass(frozen=True)
class LineEndpoints:
    weigh_scale: tuple[str, int]
    conveyor_plc: tuple[str, int]
    energy_meter: tuple[str, int]
    temp_controller: tuple[str, int]
    product_labeler: tuple[str, int]
    shipping_labeler: tuple[str, int]
    packing_receipt: tuple[str, int]


@dataclass(frozen=True)
class PackagingCycleResult:
    lot_id: str
    weight_kg: float
    power_w: float
    sealer_temp_c: float
    plc_batch_count: int
    zpl_hs_ready: bool
    tspl_status_byte: int
    escpos_status_byte: int


def _encode_z64(raw: bytes) -> str:
    comp = zlib.compress(raw)
    b64 = base64.b64encode(comp)
    crc = binascii.crc_hqx(b64, 0) & 0xFFFF
    return f":Z64:{b64.decode('ascii')}:{crc:04X}"


async def _query_line_with_retry(host: str, port: int, cmd: bytes, *, retries: int = 3) -> bytes:
    last_exc: Exception | None = None
    for _ in range(retries):
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port), timeout=2.0
            )
            try:
                writer.write(cmd)
                await writer.drain()
                line = await asyncio.wait_for(reader.readline(), timeout=2.0)
                if line:
                    return line
            finally:
                writer.close()
                await writer.wait_closed()
        except (OSError, TimeoutError) as exc:
            last_exc = exc
            await asyncio.sleep(0.03)
    raise RuntimeError(f"Failed to query {host}:{port}: {last_exc}")


async def _tcp_send_and_optional_recv(
    host: str, port: int, payload: bytes, *, expect_bytes: int = 0
) -> bytes:
    reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=2.0)
    try:
        writer.write(payload)
        await writer.drain()
        if expect_bytes <= 0:
            return b""
        buf = bytearray()
        while len(buf) < expect_bytes:
            chunk = await asyncio.wait_for(reader.read(512), timeout=2.0)
            if not chunk:
                break
            buf.extend(chunk)
        return bytes(buf)
    finally:
        writer.close()
        await writer.wait_closed()


async def run_packaging_cycle(
    endpoints: LineEndpoints,
    *,
    lot_id: str = "LOT-2026-3601",
    copies: int = 1,
) -> PackagingCycleResult:
    """Execute one full ERP/MES packaging lot cycle using pure protocol clients."""
    # 1. Weigh package on MT-SICS scale
    scale_reply = await _query_line_with_retry(*endpoints.weigh_scale, b"S\r\n")
    tokens = scale_reply.decode("ascii").strip().split()
    if len(tokens) < 4 or tokens[0] != "S" or tokens[1] != "S":
        raise RuntimeError(f"Unexpected MT-SICS weight response: {scale_reply!r}")
    weight_kg = float(tokens[2])

    # 2. Read power telemetry from Modbus TCP energy meter (CDAB float32 at holding 10..11)
    meter = AsyncModbusTcpClient(
        host=endpoints.energy_meter[0], port=endpoints.energy_meter[1], timeout=2.0, retries=0
    )
    assert await meter.connect()
    try:
        p_res = await meter.read_holding_registers(10, count=2, device_id=1)
        assert not p_res.isError()
        power_w = float(
            struct.unpack(">f", struct.pack(">HH", p_res.registers[1], p_res.registers[0]))[0]
        )
    finally:
        meter.close()

    # 3. Read heat-sealer temperature from Modbus RTU-over-TCP controller (CDAB float32)
    rtu = AsyncModbusTcpClient(
        host=endpoints.temp_controller[0],
        port=endpoints.temp_controller[1],
        framer=FramerType.RTU,
        timeout=2.0,
        retries=0,
    )
    assert await rtu.connect()
    try:
        t_res = await rtu.read_holding_registers(10, count=2, device_id=1)
        assert not t_res.isError()
        sealer_temp_c = float(
            struct.unpack(">f", struct.pack(">HH", t_res.registers[1], t_res.registers[0]))[0]
        )
    finally:
        rtu.close()

    # 4. Run conveyor PLC coil & increment batch counter
    plc = AsyncModbusTcpClient(
        host=endpoints.conveyor_plc[0], port=endpoints.conveyor_plc[1], timeout=2.0, retries=0
    )
    assert await plc.connect()
    try:
        assert not (await plc.write_coil(0, True, device_id=1)).isError()
        cur = await plc.read_holding_registers(0, count=1, device_id=1)
        assert not cur.isError()
        next_batch = cur.registers[0] + 1
        assert not (await plc.write_register(0, next_batch, device_id=1)).isError()
        plc_batch_count = next_batch
    finally:
        plc.close()

    # 5. Poll ZPL product labeler (~HS), download :Z64: emblem (~DG), print product label (^XG)
    hs_raw = await _tcp_send_and_optional_recv(*endpoints.product_labeler, b"~HS", expect_bytes=60)
    hs_lines = hs_raw.decode("ascii").strip().splitlines()
    l1 = hs_lines[0].strip("\x02\x03").split(",")
    l2 = hs_lines[1].strip("\x02\x03").split(",")
    zpl_ready = l1[1] == "0" and l1[2] == "0" and l1[5] == "0" and l2[2] == "0"
    if not zpl_ready:
        raise RuntimeError(f"ZPL product labeler not ready: {hs_raw!r}")

    logo = b"\xff\xff\x81\x81\xbd\xbd\x81\x81\xff\xff" * 2
    zpl_job = (
        f"~DGR:MES.GRF,20,2,{_encode_z64(logo)}\r\n"
        f"^XA^PW400^LL560\r\n"
        f"^FO16,16^GB368,528,2^FS\r\n"
        f"^FO28,28^XGR:MES.GRF,2,2^FS\r\n"
        f"^FO76,30^A0N,24,24^FD{lot_id}^FS\r\n"
        f"^FO28,80^A0N,20,20^FDWT: {weight_kg:.3f} kg  T: {sealer_temp_c:.1f}C^FS\r\n"
        f"^FO28,125^BY2,2,80^BCN,80,Y,N,N^FD{lot_id}^FS\r\n"
        f"^FO120,260^BQN,2,5^FDQA,https://virtrig.invalid/mes/{lot_id}^FS\r\n"
        f"^PQ{max(1, copies)}\r\n"
        f"^XZ\r\n"
    ).encode("ascii")
    await _tcp_send_and_optional_recv(*endpoints.product_labeler, zpl_job)

    # 6. Poll TSPL2 shipping labeler (<ESC>!?) and print 100x150 mm shipping label
    tspl_st_raw = await _tcp_send_and_optional_recv(
        *endpoints.shipping_labeler, b"\x1b!?", expect_bytes=1
    )
    tspl_status_byte = tspl_st_raw[0]
    if tspl_status_byte != 0x00:
        raise RuntimeError(f"TSPL shipping labeler not ready: 0x{tspl_status_byte:02x}")
    ship_code = f"SHIP-{lot_id}"
    tspl_job = (
        f"SIZE 100 mm,150 mm\r\n"
        f"GAP 3 mm,0 mm\r\n"
        f"DIRECTION 1,0\r\n"
        f"CLS\r\n"
        f"BOX 20,20,780,1180,4\r\n"
        f'TEXT 40,40,"4",0,1,1,"MES DISPATCH {lot_id}"\r\n'
        f'TEXT 40,110,"3",0,1,1,"WT {weight_kg:.3f} KG | PWR {power_w:.0f} W"\r\n'
        f'BARCODE 60,220,"128",120,1,0,3,3,"{ship_code}"\r\n'
        f'QRCODE 260,460,M,6,A,0,"https://virtrig.invalid/ship/{lot_id}"\r\n'
        f"PRINT 1,{max(1, copies)}\r\n"
    ).encode("ascii")
    await _tcp_send_and_optional_recv(*endpoints.shipping_labeler, tspl_job)

    # 7. Poll ESC/POS receipt printer (DLE EOT 1) and print batch dispatch slip
    esc_st_raw = await _tcp_send_and_optional_recv(
        *endpoints.packing_receipt, b"\x10\x04\x01", expect_bytes=1
    )
    escpos_status_byte = esc_st_raw[0]
    if escpos_status_byte & 0x08:
        raise RuntimeError(f"ESC/POS receipt printer offline: 0x{escpos_status_byte:02x}")
    qr_url = f"https://virtrig.invalid/slip/{lot_id}".encode("ascii")
    qr_len = len(qr_url) + 3
    receipt_job = (
        b"\x1b@"
        b"\x1ba\x01\x1bE\x01MES BATCH DISPATCH SLIP\n\x1bE\x00"
        + f"\x1ba\x00Lot:    {lot_id}\nWeight: {weight_kg:.3f} kg\n"
        f"Sealer: {sealer_temp_c:.1f} C\nPower:  {power_w:.0f} W\n"
        f"Batch#: {plc_batch_count}\n".encode("ascii")
        + b"\x1ba\x01\x1d(k\x03\x001C\x05"
        + b"\x1d(k"
        + bytes([qr_len & 0xFF, (qr_len >> 8) & 0xFF])
        + b"1P0"
        + qr_url
        + b"\x1d(k\x03\x001Q0\n\n\x1dV\x00"
    )
    await _tcp_send_and_optional_recv(*endpoints.packing_receipt, receipt_job)

    return PackagingCycleResult(
        lot_id=lot_id,
        weight_kg=weight_kg,
        power_w=power_w,
        sealer_temp_c=sealer_temp_c,
        plc_batch_count=plc_batch_count,
        zpl_hs_ready=zpl_ready,
        tspl_status_byte=tspl_status_byte,
        escpos_status_byte=escpos_status_byte,
    )


async def _run_demo(output_dir: Path | None) -> int:
    from virtrig.config import EngineConfig
    from virtrig.printing import decode_barcodes_from_png, get_printer_store
    from virtrig.testing import SimulationHarness

    cfg = EngineConfig.from_file(PROFILE_PATH)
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
        res = await run_packaging_cycle(endpoints)
        print(f"MES cycle complete: {res}")

        for dev_id in ("product-labeler", "shipping-labeler", "packing-receipt"):
            store = get_printer_store(dev_id)
            assert store is not None
            for _ in range(100):
                if store.list_jobs():
                    break
                await asyncio.sleep(0.02)
            job = store.list_jobs()[-1]
            decoded = [b.text for b in decode_barcodes_from_png(job.pages[0].png_bytes)]
            print(f"  {dev_id}: {job.completeness.value} | barcodes={decoded}")
            if output_dir is not None:
                store.export_job(job.job_id, output_dir / dev_id, formats=("png", "pdf"))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run VirtRig 7-device MES packaging line demo")
    parser.add_argument("--out", type=Path, default=None, help="Optional PNG/PDF export directory")
    args = parser.parse_args()
    return asyncio.run(_run_demo(args.out))


if __name__ == "__main__":
    raise SystemExit(main())
