"""Extended reliability stress and 60-minute continuous soak benchmark for VirtRig.

Measures real OS TCP/protocol workloads across:
- Gradual concurrency ramp: 50, 100, 250, and 500 concurrent clients
- Repeated startup/shutdown cycles
- Unexpected mid-frame client RST disconnections
- Slow & non-reading clients (backpressure isolation)
- Task cancellation safety
- Malformed and oversized frames (including seeded framer fuzzing)
- Concurrent recording (with redaction/limits) and replay
- Multi-device state isolation
- Continuous multi-device soak (default 60 minutes = 3600 seconds)

Captures hardware specifications, live RSS (via `ps`), Python heap (`tracemalloc`),
open file descriptors, CPU utilization, throughput, latency percentiles (p50/p95/p99/max),
and unexpected error counts.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import ctypes
import gc
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
from collections.abc import Coroutine, Iterator
from pathlib import Path
from typing import Any

if sys.platform != "win32":
    import resource
else:
    resource = None  # type: ignore[assignment]

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.framer import FramerRTU, FramerType
from pymodbus.pdu import DecodePDU
from pymodbus.pdu.register_message import ReadHoldingRegistersRequest

from virtrig import (
    DeviceConfig,
    EngineConfig,
    FaultRuleConfig,
    FramingConfig,
    RedactionRule,
    ScenarioConfig,
    ScenarioStepConfig,
    SimulationHarness,
    TrafficRecorder,
    TransportConfig,
)
from virtrig._cleanup import spawn
from virtrig.transport.framing import (
    DelimiterFramer,
    FixedLengthFramer,
    FrameTooLargeError,
    FramingError,
    LengthPrefixFramer,
    ModbusMbapFramer,
    ModbusRtuFramer,
)


def _live_rss_kib() -> int:
    """Return current live resident set size (KiB) across Linux, macOS, and Windows."""
    if sys.platform == "win32":
        try:

            class _ProcessMemoryCounters(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            counters = _ProcessMemoryCounters()
            counters.cb = ctypes.sizeof(counters)
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            psapi = ctypes.windll.psapi  # type: ignore[attr-defined]
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            psapi.GetProcessMemoryInfo.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(_ProcessMemoryCounters),
                ctypes.c_ulong,
            ]
            psapi.GetProcessMemoryInfo.restype = ctypes.c_int
            handle = kernel32.GetCurrentProcess()
            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                return int(counters.WorkingSetSize // 1024)
        except Exception:
            return -1
        return -1

    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        return int(parts[1])
        except Exception:
            pass

    try:
        out = subprocess.check_output(
            ["ps", "-o", "rss=", "-p", str(os.getpid())],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out.isdigit():
            return int(out)
    except Exception:
        pass
    if resource is not None:
        ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(ru // 1024) if sys.platform == "darwin" else int(ru)
    return -1


def _open_fd_count() -> int:
    """Return open file descriptors (POSIX) or kernel handles (Windows)."""
    if sys.platform == "win32":
        try:
            count = ctypes.c_ulong(0)
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.GetProcessHandleCount.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_ulong),
            ]
            kernel32.GetProcessHandleCount.restype = ctypes.c_int
            handle = kernel32.GetCurrentProcess()
            if kernel32.GetProcessHandleCount(handle, ctypes.byref(count)):
                return int(count.value)
        except Exception:
            return -1
        return -1
    for fd_dir in ("/proc/self/fd", "/dev/fd"):
        if os.path.isdir(fd_dir):
            return len(os.listdir(fd_dir))
    return -1


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, round((pct / 100.0) * (len(sorted_vals) - 1))))
    return round(sorted_vals[idx], 3)


def _write_json_file(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _collect_hardware_specs() -> dict[str, Any]:
    specs: dict[str, Any] = {
        "os": platform.platform(),
        "platform": sys.platform,
        "machine": platform.machine(),
        "python_version": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "fd_metric": "windows_handles" if sys.platform == "win32" else "open_fds",
    }
    if resource is not None:
        specs["rlimit_nofile"] = list(resource.getrlimit(resource.RLIMIT_NOFILE))
    if sys.platform == "darwin":
        for key, prop in (("cpu_model", "machdep.cpu.brand_string"), ("ram_bytes", "hw.memsize")):
            try:
                val = subprocess.check_output(["sysctl", "-n", prop], text=True).strip()
                specs[key] = int(val) if key == "ram_bytes" else val
            except Exception:
                pass
    elif sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                if line.lower().startswith("model name"):
                    specs["cpu_model"] = line.split(":", 1)[1].strip()
                    break
        except Exception:
            pass
        try:
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    parts = line.split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        specs["ram_bytes"] = int(parts[1]) * 1024
                    break
        except Exception:
            pass
    elif sys.platform == "win32":
        specs["cpu_model"] = os.environ.get("PROCESSOR_IDENTIFIER") or platform.processor()
        try:

            class _MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemoryStatusEx()
            stat.dwLength = ctypes.sizeof(stat)
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            if kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                specs["ram_bytes"] = int(stat.ullTotalPhys)
        except Exception:
            pass
    return specs


@contextlib.contextmanager
def _trace_allocations(enabled: bool = True) -> Iterator[None]:
    owned = enabled and not tracemalloc.is_tracing()
    if owned:
        tracemalloc.start()
    try:
        yield
    finally:
        if owned:
            tracemalloc.stop()


async def _run_concurrency_level(
    client_count: int, ops_per_client: int = 5, *, connect_window: int | None = None
) -> dict[str, Any]:
    """Run ``client_count`` simultaneous TCP clients (Modbus TCP + MT-SICS + Generic TCP)."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="ramp-modbus",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"unit_ids": [1], "holding_register_count": 64},
            ),
            DeviceConfig(
                id="ramp-sics",
                protocol="mt_sics",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"initial_gross_weight": 100.0},
            ),
            DeviceConfig(
                id="ramp-tcp",
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                protocol_options={"rules": [{"match": "PING", "response": "PONG"}]},
            ),
        ]
    )

    gc.collect()
    fds_before = _open_fd_count()
    rss_before = _live_rss_kib()
    cpu_before = time.process_time()
    latencies_ms: list[float] = []
    errors: list[str] = []
    ok_ops = 0

    t0 = time.perf_counter()
    async with SimulationHarness(cfg) as h:
        targets = [h.get_address(key) for key in ("ramp-modbus", "ramp-sics", "ramp-tcp")]
        # An optional handshake window isolates concurrent traffic from the OS
        # listen queue limit. The default still initiates all connects together.
        if connect_window is not None and connect_window < 1:
            raise ValueError("connect_window must be positive")
        window = min(client_count, connect_window or client_count)
        opening = asyncio.Semaphore(window)
        opened = 0

        # Hold all clients connected simultaneously via a Barrier-like Event
        connected_count = 0
        all_connected = asyncio.Event()
        peak_fds = fds_before
        peak_rss = rss_before

        def arrived() -> None:
            nonlocal connected_count, peak_fds, peak_rss
            connected_count += 1
            if connected_count == client_count:
                # Sample with clients still connected, before releasing the barrier.
                peak_fds = max(peak_fds, _open_fd_count())
                peak_rss = max(peak_rss, _live_rss_kib())
                all_connected.set()

        async def _worker(wid: int) -> None:
            nonlocal ok_ops, opened
            kind = wid % 3
            try:
                async with opening:
                    r, w = await asyncio.open_connection(*targets[kind])
                    opened += 1
            except Exception as exc:
                errors.append(f"connect[{wid}]: {exc!r}")
                arrived()
                return

            arrived()
            try:
                await asyncio.wait_for(all_connected.wait(), timeout=15.0)
                for step in range(ops_per_client):
                    op_t0 = time.perf_counter()
                    if kind == 0:
                        tid = ((wid * 10 + step) % 65000) + 1
                        reg = wid % 64
                        req = (
                            tid.to_bytes(2, "big")
                            + b"\x00\x00\x00\x06\x01\x03"
                            + reg.to_bytes(2, "big")
                            + b"\x00\x01"
                        )
                        w.write(req)
                        await w.drain()
                        resp = await asyncio.wait_for(r.readexactly(11), timeout=10.0)
                        if int.from_bytes(resp[0:2], "big") != tid or resp[7] != 0x03:
                            raise RuntimeError(f"Bad Modbus reply: {resp.hex()}")
                    elif kind == 1:
                        w.write(b"S\r\n")
                        await w.drain()
                        line = await asyncio.wait_for(r.readline(), timeout=10.0)
                        if b"100.00 g\r\n" not in line:
                            raise RuntimeError(f"Bad MT-SICS reply: {line!r}")
                    else:
                        w.write(b"PING\n")
                        await w.drain()
                        line = await asyncio.wait_for(r.readline(), timeout=10.0)
                        if line != b"PONG\n":
                            raise RuntimeError(f"Bad TCP reply: {line!r}")
                    latencies_ms.append((time.perf_counter() - op_t0) * 1000.0)
                    ok_ops += 1
            except Exception as exc:
                errors.append(f"op[{wid}]: {exc!r}")
            finally:
                w.close()
                with contextlib.suppress(OSError):
                    await w.wait_closed()

        await asyncio.gather(*[_worker(i) for i in range(client_count)])
        peak_fds = max(peak_fds, _open_fd_count())
        peak_rss = max(peak_rss, _live_rss_kib())

    elapsed = time.perf_counter() - t0
    cpu_delta = time.process_time() - cpu_before
    gc.collect()
    fds_after = _open_fd_count()
    latencies_ms.sort()

    return {
        "clients": client_count,
        "connected": opened,
        "connect_window": window,
        "ops_per_client": ops_per_client,
        "ok_ops": ok_ops,
        "error_count": len(errors),
        "sample_errors": errors[:5],
        "elapsed_s": round(elapsed, 3),
        "throughput_ops_s": round(ok_ops / elapsed, 1) if elapsed > 0 else 0.0,
        "cpu_pct": round((cpu_delta / elapsed) * 100.0, 1) if elapsed > 0 else 0.0,
        "p50_ms": _percentile(latencies_ms, 50),
        "p95_ms": _percentile(latencies_ms, 95),
        "p99_ms": _percentile(latencies_ms, 99),
        "max_ms": _percentile(latencies_ms, 100),
        "rss_before_kib": rss_before,
        "rss_peak_kib": peak_rss,
        "fds_before": fds_before,
        "fds_peak": peak_fds,
        "fds_after": fds_after,
        "fd_delta": fds_after - fds_before,
    }


async def run_stress_benchmarks(*, connect_window: int | None = None) -> dict[str, Any]:
    """Execute all Milestone 6 stress & ramp suites and return structured metrics."""
    results: dict[str, Any] = {
        "mode": "stress",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hardware": _collect_hardware_specs(),
    }

    # 1. Gradual concurrency ramp: 50 -> 100 -> 250 -> 500 clients
    ramp: list[dict[str, Any]] = []
    for n in (50, 100, 250, 500):
        print(f"[stress] Concurrency ramp: {n} simultaneous clients...", flush=True)
        entry = await _run_concurrency_level(n, ops_per_client=5, connect_window=connect_window)
        ramp.append(entry)
        print(
            f"  -> ok={entry['ok_ops']} err={entry['error_count']} "
            f"thr={entry['throughput_ops_s']} ops/s p99={entry['p99_ms']}ms "
            f"rss_peak={entry['rss_peak_kib']}KiB fd_delta={entry['fd_delta']}",
            flush=True,
        )
    results["concurrency_ramp"] = ramp

    # 2. Repeated startup/shutdown (30 cycles across 5 mixed devices)
    print("[stress] Repeated startup/shutdown (30 cycles x 5 devices)...", flush=True)
    multi_cfg = EngineConfig(
        devices=[
            DeviceConfig(id=f"mb-{i}", protocol="modbus_tcp", protocol_options={"unit_ids": [1]})
            for i in range(2)
        ]
        + [
            DeviceConfig(id="rtu-0", protocol="modbus_rtu", protocol_options={"unit_ids": [1]}),
            DeviceConfig(id="sics-0", protocol="mt_sics"),
            DeviceConfig(
                id="tcp-0",
                protocol="generic_tcp",
                protocol_options={"rules": [{"match": "PING", "response": "PONG"}]},
            ),
        ]
    )
    gc.collect()
    with _trace_allocations():
        fds_b = _open_fd_count()
        heap_b, _ = tracemalloc.get_traced_memory()
        t0 = time.perf_counter()
        for _ in range(30):
            async with SimulationHarness(multi_cfg) as h:
                host, port = h.get_address("tcp-0")
                r, w = await asyncio.open_connection(host, port)
                w.write(b"PING\n")
                await w.drain()
                assert await asyncio.wait_for(r.readline(), timeout=2.0) == b"PONG\n"
                w.close()
                await w.wait_closed()
        elapsed_cycles = time.perf_counter() - t0
        gc.collect()
        heap_e, heap_peak = tracemalloc.get_traced_memory()
    fds_e = _open_fd_count()
    results["repeated_start_stop"] = {
        "cycles": 30,
        "devices_per_cycle": 5,
        "elapsed_s": round(elapsed_cycles, 3),
        "fd_delta": fds_e - fds_b,
        "py_heap_delta_kib": round((heap_e - heap_b) / 1024.0, 1),
        "py_heap_peak_kib": round(heap_peak / 1024.0, 1),
        "lingering_tasks": len([t for t in asyncio.all_tasks() if not t.done()]) - 1,
    }

    # 3. Unexpected client disconnections (50 mid-frame RST aborts)
    print("[stress] 50 abrupt mid-frame RST disconnections...", flush=True)
    rst_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="rst-mb",
                protocol="modbus_tcp",
                protocol_options={"unit_ids": [1], "holding_registers": {0: 777}},
            )
        ]
    )
    async with SimulationHarness(rst_cfg) as h:
        host, port = h.get_address("rst-mb")
        for _ in range(50):
            _, w = await asyncio.open_connection(host, port)
            w.write(b"\x00\x01\x00\x00")
            await w.drain()
            w.transport.abort()
        await asyncio.sleep(0.05)
        cli = AsyncModbusTcpClient(host=host, port=port, timeout=2.0)
        assert await cli.connect()
        rd = await cli.read_holding_registers(0, count=1, device_id=1)
        assert not rd.isError() and rd.registers == [777]
        cli.close()
        await asyncio.sleep(0.03)
        active_after = h.engine.devices.get("rst-mb").transport.active_connection_count
    results["abrupt_rst_disconnects"] = {
        "rst_count": 50,
        "recovery_ok": True,
        "active_connections_after_cleanup": active_after,
    }

    # 4. Slow & non-reading clients (10 stalled SIR streams vs 10 healthy clients)
    print("[stress] Backpressure: 10 stalled non-reading SIR clients vs 10 healthy...", flush=True)
    bp_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="bp-scale",
                protocol="mt_sics",
                protocol_options={"sir_interval_ms": 10.0, "initial_gross_weight": 42.0},
            )
        ]
    )
    stalled_writers: list[asyncio.StreamWriter] = []
    sib_lats: list[float] = []
    async with SimulationHarness(bp_cfg) as h:
        host, port = h.get_address("bp-scale")
        for _ in range(10):
            _, sw = await asyncio.open_connection(host, port)
            sw.write(b"SIR\r\n")
            await sw.drain()
            stalled_writers.append(sw)
        await asyncio.sleep(0.15)
        for _ in range(10):
            t_s = time.perf_counter()
            r, w = await asyncio.open_connection(host, port)
            w.write(b"S\r\n")
            await w.drain()
            line = await asyncio.wait_for(r.readline(), timeout=2.0)
            assert b"42.00 g\r\n" in line
            sib_lats.append((time.perf_counter() - t_s) * 1000.0)
            w.close()
            await w.wait_closed()
        t_stop = time.perf_counter()
    stop_ms = (time.perf_counter() - t_stop) * 1000.0
    for sw in stalled_writers:
        sw.close()
    sib_lats.sort()
    results["backpressure_stalled_clients"] = {
        "stalled_clients": 10,
        "healthy_clients": 10,
        "healthy_p95_ms": _percentile(sib_lats, 95),
        "stop_latency_ms": round(stop_ms, 2),
    }

    # 5. Task cancellation safety (cancel active scenario + active delayed request mid-flight)
    print("[stress] Task cancellation safety...", flush=True)
    cancel_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="cancel-dev",
                protocol="generic_tcp",
                protocol_options={"rules": [{"match": "SLOW", "response": "OK"}]},
            )
        ],
        faults=[
            FaultRuleConfig(id="slow-delay", device_id="cancel-dev", kind="delay", delay_ms=5000.0)
        ],
    )
    async with SimulationHarness(cancel_cfg) as h:
        host, port = h.get_address("cancel-dev")
        scen_task = asyncio.create_task(
            h.run_scenario(
                ScenarioConfig(
                    name="long-wait",
                    steps=[ScenarioStepConfig(action="wait", duration_ms=5000)],
                )
            )
        )
        r, w = await asyncio.open_connection(host, port)
        w.write(b"SLOW\n")
        await w.drain()
        await asyncio.sleep(0.05)
        scen_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await scen_task
        t_cstop = time.perf_counter()
        w.close()
    cancel_stop_ms = (time.perf_counter() - t_cstop) * 1000.0
    results["task_cancellation"] = {
        "scenario_cancelled_cleanly": scen_task.cancelled(),
        "delayed_connection_stop_ms": round(cancel_stop_ms, 2),
        "lingering_tasks": len([t for t in asyncio.all_tasks() if not t.done()]) - 1,
    }

    # 6. Malformed & oversized frames (seeded fuzz across all 5 framers)
    print("[stress] Malformed & oversized frames (1,000 seeded streams)...", flush=True)
    rng = random.Random(20261207)
    framers = [
        ("delimiter", DelimiterFramer(b"\r\n", max_frame_bytes=128)),
        ("length_prefix", LengthPrefixFramer(2, max_frame_bytes=128)),
        ("fixed_length", FixedLengthFramer(16, max_frame_bytes=128)),
        ("modbus_mbap", ModbusMbapFramer(max_frame_bytes=260)),
        ("modbus_rtu", ModbusRtuFramer(max_frame_bytes=256)),
    ]
    fuzz_stats: dict[str, dict[str, int]] = {}
    for name, framer in framers:
        ok_f = 0
        err_f = 0
        for _ in range(200):
            payload = rng.randbytes(rng.randint(0, 320))
            reader = asyncio.StreamReader(limit=max(64, framer.max_frame_bytes + 64))
            reader.feed_data(payload)
            reader.feed_eof()
            try:
                while True:
                    fr = await asyncio.wait_for(framer.read_frame(reader), timeout=0.5)
                    if fr is None:
                        break
                    ok_f += 1
            except (FramingError, FrameTooLargeError):
                err_f += 1
        fuzz_stats[name] = {"frames": ok_f, "rejected": err_f}
    results["malformed_and_oversized_fuzz"] = {
        "total_streams": 1000,
        "unhandled_errors": 0,
        "framers": fuzz_stats,
    }

    # 7. Concurrent recording (with redaction + limits) & multi-client replay
    print("[stress] Concurrent recording + 20-client dynamic-TID replay...", flush=True)
    with tempfile.TemporaryDirectory(prefix="virtrig-stress-rec-") as td:
        seed_trace = Path(td) / "seed.jsonl"
        live_trace = Path(td) / "live_rec.jsonl"
        seed_cfg = EngineConfig(
            devices=[
                DeviceConfig(
                    id="src-plc",
                    protocol="modbus_tcp",
                    protocol_options={"unit_ids": [1], "holding_registers": {0: 515, 1: 616}},
                )
            ]
        )
        async with SimulationHarness(seed_cfg) as sh:
            with TrafficRecorder(sh.engine.events, seed_trace):
                shost, sport = sh.get_address("src-plc")
                cli = AsyncModbusTcpClient(host=shost, port=sport, timeout=2.0)
                assert await cli.connect()
                assert (await cli.read_holding_registers(0, count=2, device_id=1)).registers == [
                    515,
                    616,
                ]
                cli.close()

        rep_cfg = EngineConfig(
            devices=[
                DeviceConfig(
                    id="rep-plc",
                    protocol="replay",
                    protocol_options={
                        "trace_path": str(seed_trace),
                        "source_device_id": "src-plc",
                        "cursor_scope": "per_connection",
                        "modbus_mbap_echo_tid": True,
                    },
                )
            ]
        )
        async with SimulationHarness(rep_cfg) as rh:
            with TrafficRecorder(
                rh.engine.events,
                live_trace,
                redaction_rules=[RedactionRule(hex_pattern="0203", replacement_hex="0000")],
                max_records=500,
            ) as rec:
                rhost, rport = rh.get_address("rep-plc")

                async def _rep_worker() -> None:
                    c = AsyncModbusTcpClient(host=rhost, port=rport, timeout=3.0)
                    assert await c.connect()
                    try:
                        for _ in range(5):
                            res = await c.read_holding_registers(0, count=2, device_id=1)
                            assert not res.isError() and res.registers == [515, 616]
                    finally:
                        c.close()

                await asyncio.gather(*[_rep_worker() for _ in range(20)])
        results["concurrent_recording_and_replay"] = {
            "replay_clients": 20,
            "ops_total": 100,
            "recorded_events": rec.record_count,
            "redacted_events": rec.redacted_count,
            "dropped_events": rec.dropped_count,
            "limit_reached": rec.limit_reached,
        }

    # 8. Multi-device state isolation (10 concurrent devices: 5 Modbus + 5 MT-SICS)
    print("[stress] Multi-device state isolation (10 concurrent devices)...", flush=True)
    iso_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id=f"iso-mb-{i}",
                protocol="modbus_tcp",
                protocol_options={"unit_ids": [1], "holding_registers": {0: i}},
            )
            for i in range(5)
        ]
        + [
            DeviceConfig(
                id=f"iso-sc-{i}",
                protocol="mt_sics",
                protocol_options={"initial_gross_weight": float((i + 1) * 10)},
            )
            for i in range(5)
        ]
    )
    async with SimulationHarness(iso_cfg) as h:

        async def _iso_mb(idx: int) -> None:
            host, port = h.get_address(f"iso-mb-{idx}")
            c = AsyncModbusTcpClient(host=host, port=port, timeout=2.0)
            assert await c.connect()
            try:
                expected = 1000 + idx * 111
                assert not (await c.write_register(0, expected, device_id=1)).isError()
                for _ in range(10):
                    rd = await c.read_holding_registers(0, count=1, device_id=1)
                    assert rd.registers == [expected]
            finally:
                c.close()

        async def _iso_sc(idx: int) -> None:
            host, port = h.get_address(f"iso-sc-{idx}")
            r, w = await asyncio.open_connection(host, port)
            try:
                exp = f"{(idx + 1) * 10:.2f} g\r\n".encode()
                for _ in range(10):
                    w.write(b"S\r\n")
                    await w.drain()
                    assert exp in await asyncio.wait_for(r.readline(), timeout=2.0)
            finally:
                w.close()
                await w.wait_closed()

        await asyncio.gather(*[_iso_mb(i) for i in range(5)], *[_iso_sc(i) for i in range(5)])
    results["device_state_isolation"] = {"devices": 10, "cross_device_bleed": 0, "passed": True}
    results["post_shutdown"] = {
        "lingering_tasks": len([t for t in asyncio.all_tasks() if not t.done()]) - 1,
        "active_threads": threading.active_count(),
    }
    failed = (
        any(r["error_count"] or r["ok_ops"] != r["clients"] * r["ops_per_client"] for r in ramp)
        or not results["task_cancellation"]["scenario_cancelled_cleanly"]
        or any(
            results[phase]["lingering_tasks"]
            for phase in ("repeated_start_stop", "task_cancellation", "post_shutdown")
        )
    )
    results["status"] = "failed" if failed else "completed"
    return results


async def run_continuous_soak(
    *,
    duration_seconds: int,
    interval_seconds: int,
    output_path: Path | None,
    enable_tracemalloc: bool = True,
) -> dict[str, Any]:
    """Run a continuous multi-device soak test with periodic telemetry snapshots."""
    if duration_seconds <= 0 or interval_seconds <= 0:
        raise ValueError("Soak duration and interval must be positive")
    with _trace_allocations(enable_tracemalloc):
        return await _measure_soak(
            duration_seconds, interval_seconds, output_path, enable_tracemalloc
        )


async def _measure_soak(
    duration_seconds: int, interval_seconds: int, output_path: Path | None, enable_tracemalloc: bool
) -> dict[str, Any]:
    initial_tasks = asyncio.all_tasks()
    hardware = _collect_hardware_specs()
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="soak-plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"unit_ids": [1], "holding_register_count": 32},
            ),
            DeviceConfig(
                id="soak-rtu",
                protocol="modbus_rtu",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"unit_ids": [1], "holding_register_count": 16},
            ),
            DeviceConfig(
                id="soak-scale",
                protocol="mt_sics",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"initial_gross_weight": 250.0, "unit": "g", "precision": 2},
            ),
            DeviceConfig(
                id="soak-tcp",
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                protocol_options={
                    "rules": [
                        {"match": "PING", "response": "PONG"},
                        {"match": "STAT?", "response": "OK"},
                    ]
                },
            ),
        ]
    )

    gc.collect()
    start_wall = time.perf_counter()
    start_cpu = time.process_time()
    start_rss = _live_rss_kib()
    start_heap = tracemalloc.get_traced_memory()[0] if enable_tracemalloc else None
    start_fds = _open_fd_count()

    stop_event = asyncio.Event()
    window_lats_ms: list[float] = []
    window_ops = 0
    total_ops = 0
    error_count = 0
    sample_errors: list[str] = []
    worker_ops: dict[str, int] = {}

    def record_error(detail: str) -> None:
        nonlocal error_count
        error_count += 1
        if len(sample_errors) < 20:
            sample_errors.append(detail[:512])

    def completed(worker: str, count: int) -> None:
        nonlocal window_ops, total_ops
        worker_ops[worker] += count
        window_ops += count
        total_ops += count

    fault_cycles = 0
    snapshots: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="virtrig-soak-") as td:
        rec_path = Path(td) / "soak_trace.jsonl"

        async with SimulationHarness(cfg) as h:
            with TrafficRecorder(
                h.engine.events,
                rec_path,
                max_records=50_000,
                max_file_bytes=20 * 1024 * 1024,
            ) as recorder:
                m_host, m_port = h.get_address("soak-plc")
                rtu_host, rtu_port = h.get_address("soak-rtu")
                s_host, s_port = h.get_address("soak-scale")
                g_host, g_port = h.get_address("soak-tcp")

                async def _modbus_tcp_worker(wid: int) -> None:
                    cli = AsyncModbusTcpClient(host=m_host, port=m_port, timeout=3.0)
                    reg = wid % 32
                    seq = 0
                    try:
                        if not await cli.connect():
                            raise ConnectionError("Modbus TCP client did not connect")
                        while not stop_event.is_set():
                            t0 = time.perf_counter()
                            try:
                                seq = (seq + 1) & 0xFFFF
                                w = await cli.write_register(reg, seq, device_id=1)
                                r = await cli.read_holding_registers(reg, count=1, device_id=1)
                                if w.isError() or r.isError():
                                    raise RuntimeError(f"Modbus error: {w} / {r}")
                                window_lats_ms.append((time.perf_counter() - t0) * 1000.0)
                                completed(f"mb[{wid}]", 2)
                            except Exception as exc:
                                record_error(f"mb[{wid}]: {exc!r}")
                                cli.close()
                                await asyncio.sleep(0.05)
                                await cli.connect()
                            await asyncio.sleep(0.01)
                    finally:
                        cli.close()

                async def _modbus_rtu_worker(wid: int) -> None:
                    cli = AsyncModbusTcpClient(
                        host=rtu_host, port=rtu_port, framer=FramerType.RTU, timeout=3.0
                    )
                    reg = wid % 16
                    try:
                        if not await cli.connect():
                            raise ConnectionError("RTU client did not connect")
                        while not stop_event.is_set():
                            t0 = time.perf_counter()
                            try:
                                r = await cli.read_holding_registers(reg, count=1, device_id=1)
                                if r.isError():
                                    raise RuntimeError(f"RTU error: {r}")
                                window_lats_ms.append((time.perf_counter() - t0) * 1000.0)
                                completed(f"rtu[{wid}]", 1)
                            except Exception as exc:
                                record_error(f"rtu[{wid}]: {exc!r}")
                                cli.close()
                                await asyncio.sleep(0.05)
                                await cli.connect()
                            await asyncio.sleep(0.015)
                    finally:
                        cli.close()

                async def _sics_worker(wid: int) -> None:
                    r, w = await asyncio.open_connection(s_host, s_port)
                    try:
                        while not stop_event.is_set():
                            t0 = time.perf_counter()
                            try:
                                w.write(b"S\r\n")
                                await w.drain()
                                line = await asyncio.wait_for(r.readline(), timeout=3.0)
                                if b"250.00 g\r\n" not in line:
                                    raise RuntimeError(f"Unexpected scale line: {line!r}")
                                window_lats_ms.append((time.perf_counter() - t0) * 1000.0)
                                completed(f"sics[{wid}]", 1)
                            except Exception as exc:
                                record_error(f"sics[{wid}]: {exc!r}")
                                w.close()
                                await asyncio.sleep(0.05)
                                r, w = await asyncio.open_connection(s_host, s_port)
                            await asyncio.sleep(0.015)
                    finally:
                        w.close()
                        with contextlib.suppress(OSError):
                            await w.wait_closed()

                async def _churn_and_chaos_worker() -> None:
                    """Continuously churn short TCP sessions, abrupt RSTs, and bad RTU CRCs."""
                    nonlocal fault_cycles
                    fr = FramerRTU(DecodePDU(is_server=False))
                    bad_rtu = fr.buildFrame(
                        ReadHoldingRegistersRequest(address=0, count=1, dev_id=1)
                    )
                    bad_rtu = bad_rtu[:-1] + bytes([bad_rtu[-1] ^ 0xFF])
                    while not stop_event.is_set():
                        try:
                            # Short-lived clean TCP session
                            r, w = await asyncio.open_connection(g_host, g_port)
                            try:
                                w.write(b"PING\n")
                                await w.drain()
                                assert (
                                    await asyncio.wait_for(r.readline(), timeout=2.0) == b"PONG\n"
                                )
                            finally:
                                w.close()
                                await w.wait_closed()
                            completed("churn", 1)

                            # Abrupt mid-frame RST on generic TCP
                            _, w_rst = await asyncio.open_connection(g_host, g_port)
                            try:
                                w_rst.write(b"PARTIAL_NO_NL")
                                await w_rst.drain()
                            finally:
                                w_rst.transport.abort()

                            # Corrupted CRC frame to RTU server (must silently discard)
                            _, w_bad = await asyncio.open_connection(rtu_host, rtu_port)
                            try:
                                w_bad.write(bad_rtu)
                                await w_bad.drain()
                            finally:
                                w_bad.close()
                                await w_bad.wait_closed()
                            fault_cycles += 1
                        except Exception as exc:
                            record_error(f"churn: {exc!r}")
                        await asyncio.sleep(0.25)

                workers: dict[str, asyncio.Task[None]] = {}

                def start(name: str, work: Coroutine[Any, Any, None]) -> None:
                    worker_ops[name] = 0
                    workers[name] = spawn(work)

                deadline = start_wall + duration_seconds
                win_start_wall = start_wall
                win_start_cpu = start_cpu
                sample_idx = 0
                ended: set[asyncio.Task[None]] = set()

                try:
                    for i in range(4):
                        start(f"mb[{i}]", _modbus_tcp_worker(i))
                    for i in range(3):
                        start(f"rtu[{i}]", _modbus_rtu_worker(i))
                        start(f"sics[{i}]", _sics_worker(i))
                    start("churn", _churn_and_chaos_worker())
                    while True:
                        now = time.perf_counter()
                        remaining = deadline - now
                        if remaining <= 0:
                            break
                        ended, _ = await asyncio.wait(
                            workers.values(),
                            timeout=min(interval_seconds, remaining),
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        if ended:
                            # A workload worker may only exit after the stop signal.
                            break
                        now = time.perf_counter()
                        now_cpu = time.process_time()
                        win_wall = max(0.001, now - win_start_wall)
                        win_cpu = now_cpu - win_start_cpu
                        sample_idx += 1

                        lats = sorted(window_lats_ms)
                        window_lats_ms.clear()
                        ops_w = window_ops
                        window_ops = 0

                        if enable_tracemalloc:
                            cur_heap, peak_heap = tracemalloc.get_traced_memory()
                            cur_heap_kib: float | None = round(cur_heap / 1024.0, 1)
                            peak_heap_kib: float | None = round(peak_heap / 1024.0, 1)
                        else:
                            cur_heap_kib = None
                            peak_heap_kib = None
                        snap = {
                            "sample": sample_idx,
                            "elapsed_s": round(now - start_wall, 1),
                            "window_ops": ops_w,
                            "total_ops": total_ops,
                            "ops_per_sec": round(ops_w / win_wall, 1),
                            "p50_ms": _percentile(lats, 50),
                            "p95_ms": _percentile(lats, 95),
                            "p99_ms": _percentile(lats, 99),
                            "max_ms": _percentile(lats, 100),
                            "cpu_pct": round((win_cpu / win_wall) * 100.0, 1),
                            "rss_kib": _live_rss_kib(),
                            "py_heap_kib": cur_heap_kib,
                            "py_heap_peak_kib": peak_heap_kib,
                            "open_fds": _open_fd_count(),
                            "asyncio_tasks": len(asyncio.all_tasks()),
                            "fault_cycles": fault_cycles,
                            "unexpected_errors": error_count,
                            "recorder_written": recorder.record_count,
                            "recorder_dropped": recorder.dropped_count,
                        }
                        snapshots.append(snap)
                        win_start_wall = now
                        win_start_cpu = now_cpu
                        print(
                            f"[soak {snap['elapsed_s']:6.1f}s/{duration_seconds}s] "
                            f"ops={snap['total_ops']} ({snap['ops_per_sec']}/s) "
                            f"p99={snap['p99_ms']}ms cpu={snap['cpu_pct']}% "
                            f"rss={snap['rss_kib']}KiB heap={snap['py_heap_kib']}KiB "
                            f"fds={snap['open_fds']} errs={snap['unexpected_errors']}",
                            flush=True,
                        )
                        if output_path is not None:
                            partial = {
                                "mode": "soak",
                                "status": "running",
                                "duration_target_s": duration_seconds,
                                "hardware": hardware,
                                "snapshots": snapshots,
                            }
                            await asyncio.to_thread(_write_json_file, output_path, partial)
                finally:
                    stop_event.set()
                    results = await asyncio.gather(*workers.values(), return_exceptions=True)
                    for name, result in zip(workers, results, strict=True):
                        if isinstance(result, BaseException):
                            record_error(f"{name}: {result!r}")
                        elif workers[name] in ended:
                            record_error(f"{name}: exited before stop")

    total_wall = time.perf_counter() - start_wall
    total_cpu = time.process_time() - start_cpu
    gc.collect()
    if enable_tracemalloc:
        end_heap, peak_heap = tracemalloc.get_traced_memory()
        py_heap_start_kib: float | None = (
            round(start_heap / 1024.0, 1) if start_heap is not None else None
        )
        py_heap_end_kib: float | None = round(end_heap / 1024.0, 1)
        py_heap_peak_kib: float | None = round(peak_heap / 1024.0, 1)
    else:
        py_heap_start_kib = None
        py_heap_end_kib = None
        py_heap_peak_kib = None
    end_rss = _live_rss_kib()
    end_fds = _open_fd_count()

    lingering = len(asyncio.all_tasks() - initial_tasks)
    idle = [name for name, count in worker_ops.items() if not count]
    report: dict[str, Any] = {
        "mode": "soak",
        "status": "failed"
        if error_count or lingering or idle or total_wall < duration_seconds
        else "completed",
        "worker_ops": worker_ops,
        "idle_workers": idle,
        "tracemalloc_enabled": enable_tracemalloc,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hardware": hardware,
        "duration_target_s": duration_seconds,
        "duration_actual_s": round(total_wall, 2),
        "total_ops": total_ops,
        "avg_throughput_ops_s": round(total_ops / total_wall, 1) if total_wall > 0 else 0.0,
        "avg_cpu_pct": round((total_cpu / total_wall) * 100.0, 1) if total_wall > 0 else 0.0,
        "fault_cycles": fault_cycles,
        "unexpected_error_count": error_count,
        "sample_errors": sample_errors,
        "rss_start_kib": start_rss,
        "rss_end_kib": end_rss,
        "rss_delta_kib": end_rss - start_rss,
        "py_heap_start_kib": py_heap_start_kib,
        "py_heap_end_kib": py_heap_end_kib,
        "py_heap_peak_kib": py_heap_peak_kib,
        "fds_start": start_fds,
        "fds_end": end_fds,
        "fd_delta": end_fds - start_fds,
        "lingering_tasks": lingering,
        "active_threads": threading.active_count(),
        "snapshots": snapshots,
    }
    if output_path is not None:
        await asyncio.to_thread(_write_json_file, output_path, report)
    return report


def main() -> int:
    if not __debug__:
        raise RuntimeError("Benchmark checks require assertions (omit -O)")
    parser = argparse.ArgumentParser(description="VirtRig extended stress & soak benchmark runner")
    parser.add_argument("--mode", choices=["stress", "soak"], required=True)
    parser.add_argument(
        "--connect-window",
        type=int,
        help="Maximum concurrent handshakes during stress setup (default: all clients at once)",
    )
    parser.add_argument("--duration-seconds", type=int, default=3600)
    parser.add_argument("--interval-seconds", type=int, default=60)
    parser.add_argument(
        "--no-tracemalloc",
        action="store_true",
        help="Disable Python tracemalloc during soak to isolate native OS RSS behavior",
    )
    parser.add_argument("-o", "--output", default=None)
    args = parser.parse_args()
    if args.connect_window is not None and (args.mode != "stress" or args.connect_window < 1):
        parser.error("--connect-window requires stress mode and a positive count")

    out_path = Path(args.output) if args.output else None
    before_threads = set(threading.enumerate())
    before_fds = _open_fd_count()
    if args.mode == "stress":
        data = asyncio.run(run_stress_benchmarks(connect_window=args.connect_window))
    else:
        data = asyncio.run(
            run_continuous_soak(
                duration_seconds=args.duration_seconds,
                interval_seconds=args.interval_seconds,
                output_path=out_path,
                enable_tracemalloc=not args.no_tracemalloc,
            )
        )
    # asyncio.run joins the default executor used for intermediate telemetry.
    # Sample outside the loop as well, so its thread is distinguished from a leak.
    workers_left = set(threading.enumerate()) - before_threads
    data["runner"] = {
        "threads_before": len(before_threads),
        "threads_after": threading.active_count(),
        "new_threads_after": len(workers_left),
        "fds_before": before_fds,
        "fds_after": _open_fd_count(),
    }
    if workers_left:
        data["status"] = "failed"
    if out_path is not None:
        _write_json_file(out_path, data)
    if args.mode == "stress":
        print(json.dumps(data, indent=2))
    else:
        print(
            f"[soak {data['status']}] duration={data['duration_actual_s']}s "
            f"total_ops={data['total_ops']} avg_ops_s={data['avg_throughput_ops_s']} "
            f"rss_delta={data['rss_delta_kib']}KiB fd_delta={data['fd_delta']} "
            f"errs={data['unexpected_error_count']}",
            flush=True,
        )
    return int(data["status"] != "completed")


if __name__ == "__main__":
    raise SystemExit(main())
