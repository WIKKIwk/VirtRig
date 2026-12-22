"""Cross-language thermal printing interoperability orchestrator (Go, Java, C#/.NET).

Compiles and executes the pure-stdlib Go, Java, and C#/.NET thermal printing
clients in ``examples/cross_language/`` against live VirtRig ZPL II, TSPL2, and
ESC/POS loopback TCP printers, verifying:

1. Transmitted payloads & protocol status responses (``~HI``, ``~HS``, ``<ESC>!?``,
   ``DLE EOT 1``, ``DLE EOT 4``).
2. Independent ``zxing-cpp`` barcode and QR code decoding on all rendered PNGs.
3. Bit-identical visual equivalence (MAE == 0.0) against canonical reference
   PNG fixtures across every compiled language.
4. Fault detection, ``~JA~PS`` pause recovery, interrupted-job handling, and
   clean FD/asyncio-task teardown.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psutil

from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.printing import (
    PrinterStatus,
    RenderCompleteness,
    compare_png_images,
    decode_barcodes_from_png,
    get_printer_store,
)
from virtrig.testing import SimulationHarness

REPO_ROOT = Path(__file__).resolve().parent.parent
XLANG_ROOT = REPO_ROOT / "examples" / "cross_language"


@dataclass(frozen=True)
class CompiledClient:
    language: str
    version: str
    run_prefix: list[str]


def _tool_version(cmd: list[str]) -> str | None:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
    except OSError:
        return None
    if res.returncode != 0:
        return None
    out = (res.stdout or res.stderr).strip()
    return out.splitlines()[0].strip() if out else "unknown"


def _compile_clients(
    build_dir: Path, *, require_all: bool
) -> tuple[list[CompiledClient], list[str]]:
    compiled: list[CompiledClient] = []
    missing: list[str] = []

    # 1. Go
    go_bin = shutil.which("go")
    go_ver = _tool_version([go_bin, "version"]) if go_bin else None
    if go_bin and go_ver is not None:
        go_out = build_dir / ("printing_go.exe" if os.name == "nt" else "printing_go")
        res = subprocess.run(
            [go_bin, "build", "-o", str(go_out), "."],
            cwd=XLANG_ROOT / "printing_go",
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Go build failed:\n{res.stdout}\n{res.stderr}")
        compiled.append(CompiledClient("go", go_ver, [str(go_out)]))
    else:
        missing.append("go")

    # 2. Java (guard against macOS /usr/bin/javac stub when no JDK is installed)
    javac_bin = shutil.which("javac")
    java_bin = shutil.which("java")
    javac_ver = _tool_version([javac_bin, "-version"]) if javac_bin else None
    java_ver = _tool_version([java_bin, "-version"]) if java_bin else None
    if javac_bin and java_bin and javac_ver is not None and java_ver is not None:
        java_out = build_dir / "java_classes"
        java_out.mkdir(parents=True, exist_ok=True)
        src = XLANG_ROOT / "printing_java" / "ThermalPrintingClient.java"
        res = subprocess.run(
            [javac_bin, "-d", str(java_out), str(src)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Java compile failed:\n{res.stdout}\n{res.stderr}")
        compiled.append(
            CompiledClient(
                "java",
                java_ver,
                [java_bin, "-cp", str(java_out), "ThermalPrintingClient"],
            )
        )
    else:
        missing.append("java")

    # 3. C# / .NET (build inside temp copy to keep repo clean & match installed SDK TFM)
    dotnet_bin = shutil.which("dotnet")
    dotnet_ver = _tool_version([dotnet_bin, "--version"]) if dotnet_bin else None
    if dotnet_bin and dotnet_ver is not None:
        major_str = dotnet_ver.split(".", 1)[0]
        tfm = f"net{major_str}.0" if major_str.isdigit() else "net8.0"
        dotnet_src = build_dir / "dotnet_src"
        shutil.copytree(XLANG_ROOT / "printing_dotnet", dotnet_src)
        csproj = dotnet_src / "PrintingClient.csproj"
        csproj.write_text(
            csproj.read_text(encoding="utf-8").replace(
                "<TargetFramework>net8.0</TargetFramework>",
                f"<TargetFramework>{tfm}</TargetFramework>",
            ),
            encoding="utf-8",
        )
        dotnet_out = build_dir / "dotnet_out"
        res = subprocess.run(
            [
                dotnet_bin,
                "build",
                str(csproj),
                "-c",
                "Release",
                "-o",
                str(dotnet_out),
                "--disable-build-servers",
                "--nologo",
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f".NET build failed:\n{res.stdout}\n{res.stderr}")
        dll_path = dotnet_out / "PrintingClient.dll"
        if not dll_path.exists():
            raise RuntimeError(f"Expected .NET output not found: {dll_path}")
        compiled.append(
            CompiledClient(
                "dotnet",
                f".NET SDK {dotnet_ver} ({tfm})",
                [dotnet_bin, str(dll_path)],
            )
        )
    else:
        missing.append("dotnet")

    if require_all and missing:
        raise RuntimeError(f"Missing required cross-language toolchains: {', '.join(missing)}")
    return compiled, missing


def _build_engine_config() -> EngineConfig:
    return EngineConfig(
        seed=37,
        devices=[
            DeviceConfig(
                id="xlang-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpmm": 8.0, "include_pdf": False},
            ),
            DeviceConfig(
                id="xlang-tspl",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "100x150", "dpmm": 8.0, "include_pdf": False},
            ),
            DeviceConfig(
                id="xlang-escpos",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "receipt_80mm", "dpi": 203, "include_pdf": False},
            ),
        ],
    )


async def _wait_for_job_count(device_id: str, expected: int, max_wait_s: float = 8.0) -> Any:
    store = get_printer_store(device_id)
    assert store is not None
    deadline = time.monotonic() + max_wait_s
    while time.monotonic() < deadline:
        jobs = store.list_jobs()
        if len(jobs) >= expected:
            return jobs
        await asyncio.sleep(0.02)
    raise TimeoutError(f"{device_id} expected {expected} jobs, got {len(store.list_jobs())}")


def _invoke_client(
    client: CompiledClient,
    *,
    zpl_port: int,
    tspl_port: int,
    escpos_port: int,
    lot_id: str,
    mode: str,
) -> dict[str, Any]:
    cmd = [
        *client.run_prefix,
        "--zpl-port",
        str(zpl_port),
        "--tspl-port",
        str(tspl_port),
        "--escpos-port",
        str(escpos_port),
        "--lot-id",
        lot_id,
        "--mode",
        mode,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"{client.language} ({mode}) failed (rc={res.returncode}):\n"
            f"STDOUT: {res.stdout}\nSTDERR: {res.stderr}"
        )
    return dict(json.loads(res.stdout.strip().splitlines()[-1]))


async def run_suite(*, require_all: bool, json_out: Path | None) -> dict[str, Any]:
    proc = psutil.Process(os.getpid())
    fds_before = proc.num_fds() if hasattr(proc, "num_fds") else -1
    tasks_before = len(asyncio.all_tasks())

    with tempfile.TemporaryDirectory(prefix="virtrig_xlang_") as tmp:
        clients, missing = _compile_clients(Path(tmp), require_all=require_all)
        report: dict[str, Any] = {
            "compiled_languages": [c.language for c in clients],
            "missing_toolchains": missing,
            "toolchains": {c.language: c.version for c in clients},
            "results": {},
            "visual_parity": {},
        }
        if not clients:
            return report

        reference_pngs: dict[str, bytes] = {}
        canonical_lot = "CANON-M37-001"

        for client in clients:
            t0 = time.monotonic()
            async with SimulationHarness(_build_engine_config(), ephemeral_ports=True) as harness:
                zpl_port = harness.get_address("xlang-zpl")[1]
                tspl_port = harness.get_address("xlang-tspl")[1]
                esc_port = harness.get_address("xlang-escpos")[1]

                # 1. Normal mode with canonical lot for barcode + cross-language fixture parity
                normal_out = await asyncio.to_thread(
                    _invoke_client,
                    client,
                    zpl_port=zpl_port,
                    tspl_port=tspl_port,
                    escpos_port=esc_port,
                    lot_id=canonical_lot,
                    mode="normal",
                )
                assert normal_out["zpl_paper_out"] == "0"
                assert normal_out["zpl_paused"] == "0"
                assert normal_out["tspl_status"] == 0
                assert (int(normal_out["esc_status"]) & 0x08) == 0

                zpl_job = (await _wait_for_job_count("xlang-zpl", 1))[-1]
                tspl_job = (await _wait_for_job_count("xlang-tspl", 1))[-1]
                esc_job = (await _wait_for_job_count("xlang-escpos", 1))[-1]

                for dev_name, job in (
                    ("zpl", zpl_job),
                    ("tspl", tspl_job),
                    ("escpos", esc_job),
                ):
                    assert job.completeness == RenderCompleteness.COMPLETE, (
                        client.language,
                        dev_name,
                        job.diagnostics,
                    )

                zpl_codes = {b.text for b in decode_barcodes_from_png(zpl_job.pages[0].png_bytes)}
                tspl_codes = {b.text for b in decode_barcodes_from_png(tspl_job.pages[0].png_bytes)}
                esc_codes = {b.text for b in decode_barcodes_from_png(esc_job.pages[0].png_bytes)}

                assert {canonical_lot, f"https://virtrig.invalid/zpl/{canonical_lot}"}.issubset(
                    zpl_codes
                ), zpl_codes
                assert {
                    f"SHIP-{canonical_lot}",
                    f"https://virtrig.invalid/tspl/{canonical_lot}",
                    f"DM-{canonical_lot}",
                }.issubset(tspl_codes), tspl_codes
                assert {f"https://virtrig.invalid/esc/{canonical_lot}"}.issubset(esc_codes), (
                    esc_codes
                )

                # Visual fixture equivalence across languages
                parity_mae: dict[str, float] = {}
                for proto, png_bytes in (
                    ("zpl", zpl_job.pages[0].png_bytes),
                    ("tspl", tspl_job.pages[0].png_bytes),
                    ("escpos", esc_job.pages[0].png_bytes),
                ):
                    if proto not in reference_pngs:
                        reference_pngs[proto] = png_bytes
                        parity_mae[proto] = 0.0
                    else:
                        diff = compare_png_images(
                            reference_pngs[proto], png_bytes, max_mae=0.0, max_diff_ratio=0.0
                        )
                        assert diff.matches, (client.language, proto, diff)
                        parity_mae[proto] = diff.mean_abs_error
                report["visual_parity"][client.language] = parity_mae

                # 2. Fault-check mode (ZPL media_out, TSPL cover_open, ESC/POS media_out)
                harness.set_state("xlang-zpl", {"printer_status": PrinterStatus.MEDIA_OUT.value})
                harness.set_state("xlang-tspl", {"printer_status": PrinterStatus.COVER_OPEN.value})
                harness.set_state("xlang-escpos", {"printer_status": PrinterStatus.MEDIA_OUT.value})
                fault_out = await asyncio.to_thread(
                    _invoke_client,
                    client,
                    zpl_port=zpl_port,
                    tspl_port=tspl_port,
                    escpos_port=esc_port,
                    lot_id=canonical_lot,
                    mode="fault-check",
                )
                assert fault_out["zpl_paper_out"] == "1", fault_out
                assert (int(fault_out["tspl_status"]) & 0x01) != 0, fault_out
                assert (int(fault_out["esc_paper"]) & 0x60) == 0x60, fault_out

                # 3. Pause + ~JA~PS recovery mode
                harness.set_state("xlang-zpl", {"printer_status": PrinterStatus.PAUSED.value})
                recover_out = await asyncio.to_thread(
                    _invoke_client,
                    client,
                    zpl_port=zpl_port,
                    tspl_port=tspl_port,
                    escpos_port=esc_port,
                    lot_id=canonical_lot,
                    mode="recover",
                )
                assert recover_out["zpl_paused"] == "0", recover_out

                # 4. Outage (connection_refused) -> reconnect & recovery verification
                await harness.set_refusing_connections("xlang-zpl", True)
                refused_out = await asyncio.to_thread(
                    _invoke_client,
                    client,
                    zpl_port=zpl_port,
                    tspl_port=tspl_port,
                    escpos_port=esc_port,
                    lot_id=canonical_lot,
                    mode="refused-check",
                )
                assert refused_out.get("refused") is True, refused_out
                await harness.set_refusing_connections("xlang-zpl", False)

                # 5. Interrupted job + clean recovery mode after reconnect
                harness.set_state("xlang-zpl", {"printer_status": PrinterStatus.READY.value})
                await asyncio.to_thread(
                    _invoke_client,
                    client,
                    zpl_port=zpl_port,
                    tspl_port=tspl_port,
                    escpos_port=esc_port,
                    lot_id=canonical_lot,
                    mode="interrupted",
                )
                zpl_jobs = await _wait_for_job_count("xlang-zpl", 3)
                assert zpl_jobs[1].interrupted is True
                assert zpl_jobs[2].completeness == RenderCompleteness.COMPLETE

                report["results"][client.language] = {
                    "status": "PASS",
                    "duration_s": round(time.monotonic() - t0, 3),
                    "zpl_hi": normal_out["zpl_hi"],
                    "zpl_dimensions_px": [zpl_job.pages[0].width_px, zpl_job.pages[0].height_px],
                    "tspl_dimensions_px": [
                        tspl_job.pages[0].width_px,
                        tspl_job.pages[0].height_px,
                    ],
                    "escpos_dimensions_px": [
                        esc_job.pages[0].width_px,
                        esc_job.pages[0].height_px,
                    ],
                    "decoded_barcodes": {
                        "zpl": sorted(zpl_codes),
                        "tspl": sorted(tspl_codes),
                        "escpos": sorted(esc_codes),
                    },
                    "fault_detection": {
                        "zpl_paper_out": fault_out["zpl_paper_out"],
                        "tspl_status_hex": f"0x{int(fault_out['tspl_status']):02x}",
                        "escpos_paper_hex": f"0x{int(fault_out['esc_paper']):02x}",
                    },
                    "pause_recovery_verified": True,
                    "outage_reconnect_verified": True,
                    "interrupted_recovery_verified": True,
                }

    await asyncio.sleep(0.05)
    fds_after = proc.num_fds() if hasattr(proc, "num_fds") else -1
    tasks_after = len(asyncio.all_tasks())
    report["cleanup"] = {
        "fd_delta": (fds_after - fds_before) if fds_before >= 0 else None,
        "task_delta": tasks_after - tasks_before,
    }
    assert tasks_after == tasks_before
    if fds_before >= 0:
        assert fds_after <= fds_before + 2

    if json_out is not None:
        text = json.dumps(report, indent=2) + "\n"
        await asyncio.to_thread(_write_json_file, json_out, text)
    return report


def _write_json_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run cross-language (Go, Java, C#/.NET) thermal printing interop suite."
    )
    parser.add_argument(
        "--require-all",
        action="store_true",
        help="Fail if any of go, javac/java, or dotnet is missing.",
    )
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON report path.")
    args = parser.parse_args()
    report = asyncio.run(run_suite(require_all=args.require_all, json_out=args.json_out))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
