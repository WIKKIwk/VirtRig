#!/usr/bin/env python3
"""Reproducible full-scale Virtual Printing Lab reliability & stress qualification script.

Executes Milestone 18/20 qualification workloads and outputs measured telemetry JSON:
    - 1,000 sequential ZPL II print jobs over real loopback TCP
    - 1,000 sequential Epson ESC/POS print jobs over real loopback TCP
    - 100 multi-page IPP PDF document jobs over live CUPS ippeveprinter (when available)
    - Concurrent independent virtual printers & mixed thermal + IPP workload
    - Repeated startup / shutdown / recovery cycles with FD, RSS, heap, and orphan checks

Run with:
    uv run --extra printing --extra printing-ipp python scripts/printing_stress_qualification.py
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import platform
import socket
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from typing import Any

from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, TransportConfig
from virtrig.printing import (
    IppPrinterConfig,
    PrintAssertions,
    PrintJobStore,
    SecurityLimits,
    SyntheticPdfPage,
    VirtualIppPrinter,
    build_synthetic_pdf,
    detect_ippeveprinter,
)

_NO_PROXY_ENV = {
    k: v
    for k, v in os.environ.items()
    if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
}


def _current_rss_mib() -> float:
    if sys.platform != "win32":
        import resource

        usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS reports bytes, Linux reports KiB
        return round(usage / (1024 * 1024) if sys.platform == "darwin" else usage / 1024, 2)
    return 0.0


def _open_fd_count() -> int:
    if sys.platform == "darwin":
        return len(os.listdir("/dev/fd"))
    if sys.platform.startswith("linux"):
        return len(os.listdir("/proc/self/fd"))
    return -1


def _percentile(samples: list[float], pct: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    idx = min(len(ordered) - 1, max(0, round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[idx], 3)


def _count_ippeveprinter_procs() -> int:
    if sys.platform == "win32":
        return 0
    res = subprocess.run(["pgrep", "-x", "ippeveprinter"], capture_output=True, text=True)
    if res.returncode != 0 or not res.stdout.strip():
        return 0
    return len(res.stdout.strip().splitlines())


def run_zpl_sequential(count: int) -> dict[str, Any]:
    limits = SecurityLimits(max_stored_jobs=50, max_store_bytes=16 * 1024 * 1024)
    store = PrintJobStore(limits=limits)
    cfg = EngineConfig(
        seed=100,
        devices=[
            DeviceConfig(
                id="stress-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpi": 203, "store": store},
            )
        ],
    )
    latencies_ms: list[float] = []
    fd_before = _open_fd_count()
    tracemalloc.start()
    t_all = time.perf_counter()

    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("stress-zpl")
        with socket.create_connection((host, port), timeout=5.0) as sock:
            for i in range(1, count + 1):
                payload = (
                    f"^XA^FO20,20^A0N,24,24^FDLOT-{i:05d}^FS"
                    f"^BY1,2,50^FO20,60^BCN,50,N,N,N^FDL{i:05d}^FS^XZ"
                ).encode()
                t0 = time.perf_counter()
                sock.sendall(payload)
                # Poll until store has processed this job (count + evicted == i)
                deadline = time.monotonic() + 5.0
                while (store.count() + store.evicted_count) < i:
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"ZPL job {i} timed out")
                    time.sleep(0.001)
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    elapsed_s = time.perf_counter() - t_all
    _, peak_py = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    fd_after = _open_fd_count()
    return {
        "jobs": count,
        "elapsed_s": round(elapsed_s, 3),
        "throughput_jobs_per_s": round(count / elapsed_s, 2),
        "p50_ms": _percentile(latencies_ms, 50),
        "p95_ms": _percentile(latencies_ms, 95),
        "p99_ms": _percentile(latencies_ms, 99),
        "stored_jobs": store.count(),
        "evicted_jobs": store.evicted_count,
        "store_bytes": store.total_bytes,
        "peak_py_heap_mib": round(peak_py / (1024 * 1024), 2),
        "max_rss_mib": _current_rss_mib(),
        "fd_delta": fd_after - fd_before if fd_before >= 0 else None,
    }


def run_escpos_sequential(count: int) -> dict[str, Any]:
    limits = SecurityLimits(max_stored_jobs=50, max_store_bytes=16 * 1024 * 1024)
    store = PrintJobStore(limits=limits)
    cfg = EngineConfig(
        seed=200,
        devices=[
            DeviceConfig(
                id="stress-escpos",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "receipt_80mm", "dpi": 203, "store": store},
            )
        ],
    )
    latencies_ms: list[float] = []
    fd_before = _open_fd_count()
    tracemalloc.start()
    t_all = time.perf_counter()

    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("stress-escpos")
        with socket.create_connection((host, port), timeout=5.0) as sock:
            for i in range(1, count + 1):
                payload = (
                    b"\x1b@\x1ba\x01\x1bE\x01VIRTRIG POS\n\x1bE\x00\x1ba\x00"
                    + f"Receipt #{i:05d}\nItem A  $12.00\nTOTAL   $12.00\n\n\x1dV\x00".encode()
                )
                t0 = time.perf_counter()
                sock.sendall(payload)
                deadline = time.monotonic() + 5.0
                while (store.count() + store.evicted_count) < i:
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"ESC/POS job {i} timed out")
                    time.sleep(0.001)
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    elapsed_s = time.perf_counter() - t_all
    _, peak_py = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    fd_after = _open_fd_count()
    return {
        "jobs": count,
        "elapsed_s": round(elapsed_s, 3),
        "throughput_jobs_per_s": round(count / elapsed_s, 2),
        "p50_ms": _percentile(latencies_ms, 50),
        "p95_ms": _percentile(latencies_ms, 95),
        "p99_ms": _percentile(latencies_ms, 99),
        "stored_jobs": store.count(),
        "evicted_jobs": store.evicted_count,
        "store_bytes": store.total_bytes,
        "peak_py_heap_mib": round(peak_py / (1024 * 1024), 2),
        "max_rss_mib": _current_rss_mib(),
        "fd_delta": fd_after - fd_before if fd_before >= 0 else None,
    }


def run_ipp_multipage(count: int) -> dict[str, Any]:
    prov = detect_ippeveprinter()
    if not prov.available or not prov.ipptool_path:
        return {"skipped": True, "reason": prov.reason}

    limits = SecurityLimits(max_stored_jobs=20, max_store_bytes=32 * 1024 * 1024)
    store = PrintJobStore(limits=limits)
    cfg = IppPrinterConfig(
        printer_name="VirtRig Stress IPP",
        device_id="stress-ipp",
        default_media="a4",
        render_dpi=150,
        isolate_render_process=True,
        limits=limits,
    )
    pdf_bytes = build_synthetic_pdf(
        [
            SyntheticPdfPage(210.0, 297.0, "STRESS PAGE 1", ("Batch qualification",)),
            SyntheticPdfPage(210.0, 297.0, "STRESS PAGE 2", ("Multi-page IPP reliability",)),
        ]
    )

    latencies_ms: list[float] = []
    fd_before = _open_fd_count()
    spool_leftovers = -1
    t_all = time.perf_counter()

    with tempfile.TemporaryDirectory(prefix="virtrig_ipp_stress_") as td:
        tmp = Path(td)
        pdf_path = tmp / "doc_2page.pdf"
        pdf_path.write_bytes(pdf_bytes)
        test_path = tmp / "print.test"
        test_path.write_text(
            """{
    NAME "Stress Print-Job"
    OPERATION Print-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name stress-bot
    ATTR mimeMediaType document-format application/pdf
    FILE $filename
    STATUS successful-ok
}
""",
            encoding="utf-8",
        )
        with VirtualIppPrinter(cfg, store=store) as printer:
            for i in range(1, count + 1):
                t0 = time.perf_counter()
                res = subprocess.run(
                    [prov.ipptool_path, "-4", "-f", str(pdf_path), printer.uri, str(test_path)],
                    capture_output=True,
                    text=True,
                    env=_NO_PROXY_ENV,
                    timeout=15.0,
                    check=False,
                )
                if res.returncode != 0:
                    raise RuntimeError(f"IPP job {i} failed: {res.stdout}\n{res.stderr}")
                deadline = time.monotonic() + 15.0
                while (store.count() + store.evicted_count) < i:
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"IPP ingest timed out at job {i}")
                    time.sleep(0.01)
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            assert printer._spool_dir is not None
            spool_leftovers = len(list(printer._spool_dir.glob("*.pdf")))

    elapsed_s = time.perf_counter() - t_all
    fd_after = _open_fd_count()
    return {
        "jobs": count,
        "pages_per_job": 2,
        "total_pages": count * 2,
        "elapsed_s": round(elapsed_s, 3),
        "throughput_jobs_per_s": round(count / elapsed_s, 2),
        "p50_ms": _percentile(latencies_ms, 50),
        "p95_ms": _percentile(latencies_ms, 95),
        "p99_ms": _percentile(latencies_ms, 99),
        "stored_jobs": store.count(),
        "evicted_jobs": store.evicted_count,
        "store_bytes": store.total_bytes,
        "spool_pdf_leftovers": spool_leftovers,
        "max_rss_mib": _current_rss_mib(),
        "fd_delta": fd_after - fd_before if fd_before >= 0 else None,
        "orphan_ippeveprinter": _count_ippeveprinter_procs(),
    }


def run_mixed_concurrent_and_cycles() -> dict[str, Any]:
    prov = detect_ippeveprinter()
    z1_store = PrintJobStore()
    z2_store = PrintJobStore()
    e1_store = PrintJobStore()
    ipp_store = PrintJobStore()

    cfg = EngineConfig(
        seed=300,
        devices=[
            DeviceConfig(
                id="conc-zpl-1",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "50x70", "dpi": 203, "store": z1_store},
            ),
            DeviceConfig(
                id="conc-zpl-2",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "40x30", "dpi": 300, "store": z2_store},
            ),
            DeviceConfig(
                id="conc-esc-1",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"media_preset": "receipt_80mm", "dpi": 203, "store": e1_store},
            ),
        ],
    )

    t0 = time.perf_counter()
    ipp_done = 0
    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        z1_addr = sim.get_address("conc-zpl-1")
        z2_addr = sim.get_address("conc-zpl-2")
        e1_addr = sim.get_address("conc-esc-1")

        def _blast_zpl(addr: tuple[str, int], tag: str, n: int) -> None:
            with socket.create_connection(addr, timeout=5.0) as s:
                for i in range(n):
                    s.sendall(f"^XA^FO10,10^A0N,20,20^FD{tag}-{i}^FS^XZ".encode())

        def _blast_esc(addr: tuple[str, int], n: int) -> None:
            with socket.create_connection(addr, timeout=5.0) as s:
                for i in range(n):
                    s.sendall(f"\x1b@CONC {i}\n\x1dV\x00".encode())

        if prov.available and prov.ipptool_path:
            pdf_bytes = build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, "Mixed IPP")])
            with tempfile.TemporaryDirectory(prefix="virtrig_mixed_") as td:
                tmp = Path(td)
                pdf_p = tmp / "m.pdf"
                pdf_p.write_bytes(pdf_bytes)
                tst_p = tmp / "p.test"
                tst_p.write_text(
                    '{\nNAME "M"\nOPERATION Print-Job\nGROUP operation-attributes-tag\n'
                    "ATTR charset attributes-charset utf-8\n"
                    "ATTR naturalLanguage attributes-natural-language en\n"
                    "ATTR uri printer-uri $uri\nATTR name requesting-user-name mix\n"
                    "ATTR mimeMediaType document-format application/pdf\n"
                    "FILE $filename\nSTATUS successful-ok\n}\n",
                    encoding="utf-8",
                )
                with VirtualIppPrinter(
                    IppPrinterConfig(device_id="conc-ipp"), store=ipp_store
                ) as ip:

                    def _blast_ipp(n: int) -> None:
                        for j in range(1, n + 1):
                            for _attempt in range(10):
                                r = subprocess.run(
                                    [
                                        prov.ipptool_path or "ipptool",
                                        "-4",
                                        "-f",
                                        str(pdf_p),
                                        ip.uri,
                                        str(tst_p),
                                    ],
                                    capture_output=True,
                                    text=True,
                                    env=_NO_PROXY_ENV,
                                    timeout=15.0,
                                    check=False,
                                )
                                if r.returncode == 0:
                                    break
                                if "Currently printing another job" in (r.stdout + r.stderr):
                                    time.sleep(0.05)
                                    continue
                                raise RuntimeError(r.stdout + r.stderr)
                            else:
                                raise RuntimeError(f"IPP job {j} remained busy after retries")
                            PrintAssertions(ipp_store).wait_for_jobs(j, timeout=15.0)

                    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                        futs = [
                            pool.submit(_blast_zpl, z1_addr, "Z1", 25),
                            pool.submit(_blast_zpl, z2_addr, "Z2", 25),
                            pool.submit(_blast_esc, e1_addr, 25),
                            pool.submit(_blast_ipp, 5),
                        ]
                        for f in futs:
                            f.result()
                    PrintAssertions(ipp_store).wait_for_jobs(5, timeout=15.0)
                    ipp_done = ipp_store.count()
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                futs = [
                    pool.submit(_blast_zpl, z1_addr, "Z1", 25),
                    pool.submit(_blast_zpl, z2_addr, "Z2", 25),
                    pool.submit(_blast_esc, e1_addr, 25),
                ]
                for f in futs:
                    f.result()

        PrintAssertions(z1_store).wait_for_jobs(25, timeout=10.0)
        PrintAssertions(z2_store).wait_for_jobs(25, timeout=10.0)
        PrintAssertions(e1_store).wait_for_jobs(25, timeout=10.0)

    # Repeated startup / shutdown / recovery cycles
    fd_before = _open_fd_count()
    for _ in range(10):
        with SyncSimulationHarness(cfg, ephemeral_ports=False):
            pass
    ipp_cycles = 0
    if prov.available:
        for _ in range(5):
            with VirtualIppPrinter(IppPrinterConfig(device_id="cycle-ipp")) as ip_c:
                ip_c.set_unavailable(True)
                ip_c.set_unavailable(False)
            ipp_cycles += 1
    fd_after = _open_fd_count()

    return {
        "mixed_elapsed_s": round(time.perf_counter() - t0, 3),
        "zpl1_jobs": z1_store.count(),
        "zpl2_jobs": z2_store.count(),
        "escpos_jobs": e1_store.count(),
        "ipp_jobs": ipp_done,
        "thermal_start_stop_cycles": 10,
        "ipp_start_stop_recovery_cycles": ipp_cycles,
        "cycle_fd_delta": fd_after - fd_before if fd_before >= 0 else None,
        "orphan_ippeveprinter": _count_ippeveprinter_procs(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="VirtRig Printing Stress & Reliability Qualification"
    )
    parser.add_argument("--zpl-jobs", type=int, default=1000)
    parser.add_argument("--escpos-jobs", type=int, default=1000)
    parser.add_argument("--ipp-jobs", type=int, default=100)
    args = parser.parse_args()

    report: dict[str, Any] = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "zpl_sequential": run_zpl_sequential(args.zpl_jobs),
        "escpos_sequential": run_escpos_sequential(args.escpos_jobs),
        "ipp_multipage": run_ipp_multipage(args.ipp_jobs),
        "mixed_concurrent_and_cycles": run_mixed_concurrent_and_cycles(),
        "final_orphan_ippeveprinter": _count_ippeveprinter_procs(),
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
