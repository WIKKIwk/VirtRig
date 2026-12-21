"""Live independent printing client interoperability runner (ZPL II, ESC/POS, TSPL/TSPL2).

Executes unmodified, MIT-licensed third-party printing clients in isolated temporary
environments over real loopback TCP sockets against live VirtRig virtual printers:

- ZPL II: ``simple-zpl2==0.3.0`` (PyPI, MIT) via ``NetworkPrinter``
- Epson ESC/POS: ``python-escpos==3.1`` (PyPI, MIT) via ``escpos.printer.Network``
- TSC TSPL/TSPL2: ``tspl2==0.3.0`` (crates.io, MIT, Rust) via ``TcpStream``

All results validate VirtRig's simulated virtual printers and offline rendering pipeline;
they do not claim physical printer hardware or manufacturer firmware equivalence.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.engine import SimulationEngine
from virtrig.printing import (
    PrintJobInspectorServer,
    RenderCompleteness,
    decode_barcodes_from_png,
    get_printer_store,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
RUST_MANIFEST = Path(__file__).resolve().parent / "tspl2_rust_client" / "Cargo.toml"

PYTHON_CLIENTS_SCRIPT = r"""
import sys
from PIL import Image, ImageDraw
from escpos.printer import Network as EscPosNetwork
from simple_zpl2 import Code128_Barcode, NetworkPrinter, QR_Barcode, ZPLDocument

zpl_host = sys.argv[1]
zpl_port = int(sys.argv[2])
esc_host = sys.argv[3]
esc_port = int(sys.argv[4])

# 1) Live simple-zpl2==0.3.0 NetworkPrinter over real loopback TCP
doc = ZPLDocument()
doc.add_zpl_raw("^PW400^LL560")
doc.add_field_origin(20, 20)
doc.add_graphic_box(360, 520, 3)
doc.add_field_origin(36, 40)
doc.add_font("0", doc._ORIENTATION_NORMAL, 32, 32)
doc.add_field_data("SIMPLE-ZPL2 LIVE")
doc.add_field_origin(36, 120)
doc.add_barcode(Code128_Barcode("SZPL2-LIVE-OK", "N", 70, "Y"))
doc.add_field_origin(120, 260)
doc.add_barcode(QR_Barcode("https://virtrig.invalid/live/zpl", 2, 5))
printer = NetworkPrinter(zpl_host, zpl_port)
printer.print_zpl(doc)

# 2) Live python-escpos==3.1 Network printer over real loopback TCP
ep = EscPosNetwork(esc_host, port=esc_port, timeout=5)
try:
    ep.set(align="center", bold=True)
    ep.text("PYTHON-ESCPOS LIVE\n")
    ep.set(align="left", bold=False)
    ep.text("Widget A          10.00\n")
    ep.text("Total             10.00\n\n")
    ep.set(align="center")
    ep.barcode("{BESC-LIVE-OK", "CODE128", height=70, width=2, pos="BELOW", function_type="B")
    ep.qr("https://virtrig.invalid/live/escpos", size=5, native=True)
    logo = Image.new("1", (32, 16), 1)
    draw = ImageDraw.Draw(logo)
    draw.rectangle([2, 2, 29, 13], outline=0, width=2)
    ep.image(logo, impl="bitImageRaster")
    ep.cut()
finally:
    ep.close()
"""


def _http_get(url: str) -> tuple[int, bytes]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=5.0) as resp:
        return int(resp.status), resp.read()


def _run_cmd(
    args: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout_s: float = 120.0,
) -> None:
    subprocess.run(args, check=True, capture_output=True, text=True, env=env, timeout=timeout_s)


async def _wait_for_jobs(device_id: str, expected: int, *, wait_s: float = 10.0) -> list[Any]:
    store = get_printer_store(device_id)
    assert store is not None
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        jobs = store.list_jobs()
        if len(jobs) >= expected:
            return jobs
        await asyncio.sleep(0.05)
    raise TimeoutError(f"Timed out waiting for {expected} job(s) on {device_id}")


async def run_live_interop() -> dict[str, Any]:
    uv_bin = shutil.which("uv")
    cargo_bin = shutil.which("cargo")
    if not uv_bin:
        raise RuntimeError("`uv` is required to create an isolated third-party client venv.")

    results: dict[str, Any] = {"scope": "simulated_virtual_printers_not_physical_hardware"}

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="interop-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpmm": 8.0,
                    "include_pdf": True,
                    "include_svg": True,
                },
            ),
            DeviceConfig(
                id="interop-escpos",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "receipt_80mm",
                    "dpi": 203,
                    "include_pdf": True,
                },
            ),
            DeviceConfig(
                id="interop-tspl",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpi": 203,
                    "include_pdf": True,
                    "include_svg": True,
                },
            ),
        ]
    )

    with tempfile.TemporaryDirectory(prefix="virtrig-print-interop-") as tmp:
        tmp_path = Path(tmp)
        venv_dir = tmp_path / "clients-venv"
        await asyncio.to_thread(_run_cmd, [uv_bin, "venv", str(venv_dir)], timeout_s=60.0)
        venv_py = venv_dir / "bin" / "python"
        if not venv_py.exists():
            venv_py = venv_dir / "Scripts" / "python.exe"
        await asyncio.to_thread(
            _run_cmd,
            [
                uv_bin,
                "pip",
                "install",
                "--python",
                str(venv_py),
                "simple-zpl2==0.3.0",
                "python-escpos==3.1",
            ],
            timeout_s=90.0,
        )

        async with SimulationEngine(cfg) as engine:
            d_zpl = engine.devices.get("interop-zpl")
            d_esc = engine.devices.get("interop-escpos")
            d_tspl = engine.devices.get("interop-tspl")
            assert d_zpl.address is not None
            assert d_esc.address is not None
            assert d_tspl.address is not None
            s_tspl = get_printer_store("interop-tspl")
            assert s_tspl is not None

            with PrintJobInspectorServer(s_tspl, host="127.0.0.1", port=0) as inspector:
                # 1) Run live simple-zpl2==0.3.0 & python-escpos==3.1 over TCP
                t0 = time.perf_counter()
                await asyncio.to_thread(
                    _run_cmd,
                    [
                        str(venv_py),
                        "-c",
                        PYTHON_CLIENTS_SCRIPT,
                        d_zpl.address.host,
                        str(d_zpl.address.port),
                        d_esc.address.host,
                        str(d_esc.address.port),
                    ],
                    timeout_s=30.0,
                )
                py_elapsed = round(time.perf_counter() - t0, 3)

                zpl_jobs = await _wait_for_jobs("interop-zpl", 1)
                esc_jobs = await _wait_for_jobs("interop-escpos", 1)

                zpl_job = zpl_jobs[0]
                zpl_page = zpl_job.pages[0]
                zpl_bcs = sorted(b.text for b in decode_barcodes_from_png(zpl_page.png_bytes))
                assert zpl_job.completeness == RenderCompleteness.COMPLETE
                assert {"SZPL2-LIVE-OK", "https://virtrig.invalid/live/zpl"}.issubset(set(zpl_bcs))
                assert zpl_page.pdf_bytes and zpl_page.pdf_bytes.startswith(b"%PDF-")
                assert zpl_page.svg_text and "<svg" in zpl_page.svg_text
                results["simple_zpl2_0_3_0"] = {
                    "status": "PASS",
                    "license": "MIT",
                    "completeness": zpl_job.completeness.value,
                    "size_px": [zpl_page.width_px, zpl_page.height_px],
                    "barcodes": zpl_bcs,
                    "diagnostics": [d.code for d in zpl_job.diagnostics],
                    "elapsed_s": py_elapsed,
                }

                esc_job = esc_jobs[0]
                esc_page = esc_job.pages[0]
                esc_bcs = sorted(b.text for b in decode_barcodes_from_png(esc_page.png_bytes))
                assert esc_job.completeness == RenderCompleteness.COMPLETE
                assert {"ESC-LIVE-OK", "https://virtrig.invalid/live/escpos"}.issubset(set(esc_bcs))
                assert esc_page.pdf_bytes and esc_page.pdf_bytes.startswith(b"%PDF-")
                results["python_escpos_3_1"] = {
                    "status": "PASS",
                    "license": "MIT",
                    "completeness": esc_job.completeness.value,
                    "size_px": [esc_page.width_px, esc_page.height_px],
                    "barcodes": esc_bcs,
                    "diagnostics": [d.code for d in esc_job.diagnostics],
                }

                # 2) Run live Rust tspl2==0.3.0 client over real TCP (both complete & gap-omitted)
                if cargo_bin:
                    t1 = time.perf_counter()
                    target_dir = tmp_path / "cargo-target"
                    env_cargo = dict(os.environ)
                    env_cargo["CARGO_TARGET_DIR"] = str(target_dir)
                    endpoint = f"{d_tspl.address.host}:{d_tspl.address.port}"
                    await asyncio.to_thread(
                        _run_cmd,
                        [
                            cargo_bin,
                            "run",
                            "--quiet",
                            "--manifest-path",
                            str(RUST_MANIFEST),
                            "--",
                            "tcp",
                            endpoint,
                        ],
                        env=env_cargo,
                        timeout_s=120.0,
                    )
                    await asyncio.to_thread(
                        _run_cmd,
                        [
                            cargo_bin,
                            "run",
                            "--quiet",
                            "--manifest-path",
                            str(RUST_MANIFEST),
                            "--",
                            "tcp",
                            endpoint,
                            "--omit-gap-offset",
                        ],
                        env=env_cargo,
                        timeout_s=60.0,
                    )
                    tspl_jobs = await _wait_for_jobs("interop-tspl", 2)
                    rs_elapsed = round(time.perf_counter() - t1, 3)

                    j_complete, j_partial = tspl_jobs[0], tspl_jobs[1]
                    bcs_c = sorted(
                        b.text for b in decode_barcodes_from_png(j_complete.pages[0].png_bytes)
                    )
                    bcs_p = sorted(
                        b.text for b in decode_barcodes_from_png(j_partial.pages[0].png_bytes)
                    )
                    assert j_complete.completeness == RenderCompleteness.COMPLETE
                    assert {"RUST-TSPL2-OK", "https://virtrig.invalid/rust-tspl2"}.issubset(
                        set(bcs_c)
                    )
                    assert j_partial.completeness == RenderCompleteness.PARTIAL
                    assert any(d.code == "UNSUPPORTED_COMMAND" for d in j_partial.diagnostics)

                    st_code, raw_json = _http_get(f"{inspector.url}/jobs.json")
                    assert st_code == 200
                    assert len(json.loads(raw_json.decode())["jobs"]) == 2

                    results["rust_tspl2_0_3_0"] = {
                        "status": "PASS",
                        "license": "MIT",
                        "complete_job": {
                            "completeness": j_complete.completeness.value,
                            "size_px": [
                                j_complete.pages[0].width_px,
                                j_complete.pages[0].height_px,
                            ],
                            "barcodes": bcs_c,
                            "has_pdf": bool(j_complete.pages[0].pdf_bytes),
                            "has_svg": bool(j_complete.pages[0].svg_text),
                        },
                        "gap_omitted_job": {
                            "completeness": j_partial.completeness.value,
                            "diagnostics": [d.code for d in j_partial.diagnostics],
                            "barcodes": bcs_p,
                        },
                        "inspector_verified": True,
                        "elapsed_s": rs_elapsed,
                    }
                else:
                    results["rust_tspl2_0_3_0"] = {
                        "status": "SKIPPED",
                        "reason": "cargo not available on PATH",
                    }

    assert get_printer_store("interop-zpl") is None
    assert get_printer_store("interop-escpos") is None
    assert get_printer_store("interop-tspl") is None
    results["lifecycle_cleanup_verified"] = True
    return results


if __name__ == "__main__":
    report = asyncio.run(run_live_interop())
    print(json.dumps(report, indent=2))
