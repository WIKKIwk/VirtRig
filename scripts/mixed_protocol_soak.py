"""Reproducible mixed-protocol industrial reliability benchmark & 1-hour soak harness.

Exercises concurrent virtual printers (ZPL II, TSC TSPL/TSPL2, Epson ESC/POS) alongside
Modbus TCP and Modbus RTU-over-TCP devices over real loopback TCP sockets, measuring:
- Per-protocol throughput (ops/s or jobs/s) and p50/p95/p99 latency (ms)
- Periodic fault/recovery cycles (media_out, cover_open, paused, buffer_full)
- Cross-device isolation while one device is in a simulated fault state
- Process CPU%, RSS (start/peak/end), open file descriptors, and residual asyncio tasks

Modes:
- ``--mode compare``: Apples-to-apples RC4 vs RC5 workload (uses features present in both
  ``0.7.0rc4`` and ``0.7.0rc5`` so identical code paths are compared fairly).
- ``--mode soak``: Full RC5 industrial soak including ZPL ``:Z64:``/``~DG``/``^XG``,
  protocol status queries (``~HS``, ``<ESC>!?``, ``DLE EOT``/``DLE ENQ``), periodic fault
  injection & recovery, and cross-device isolation assertions.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.framer import FramerType
from pymodbus.pdu import ExceptionResponse

from virtrig import __version__ as VIRTRIG_VERSION
from virtrig.config import DeviceConfig, EngineConfig, TransportConfig
from virtrig.engine import SimulationEngine
from virtrig.printing import get_printer_store

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "printing_interop"


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int((pct / 100.0) * len(ordered))))
    return ordered[idx]


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _summarize_latencies(values: list[float]) -> dict[str, float | int]:
    if not values:
        return {"count": 0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "max_ms": 0.0}
    ordered = sorted(values)
    return {
        "count": len(ordered),
        "p50_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(_percentile(ordered, 95.0), 3),
        "p99_ms": round(_percentile(ordered, 99.0), 3),
        "max_ms": round(ordered[-1], 3),
    }


def _build_engine_config() -> EngineConfig:
    return EngineConfig(
        seed=42,
        devices=[
            DeviceConfig(
                id="soak-zpl",
                protocol="zpl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpmm": 8.0,
                    "limits": {"max_stored_jobs": 20, "max_job_bytes": 65536},
                },
            ),
            DeviceConfig(
                id="soak-tspl",
                protocol="tspl_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "50x70",
                    "dpmm": 8.0,
                    "limits": {"max_stored_jobs": 20, "max_job_bytes": 65536},
                },
            ),
            DeviceConfig(
                id="soak-escpos",
                protocol="escpos_printer",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "media_preset": "receipt_80mm",
                    "dpi": 203,
                    "limits": {"max_stored_jobs": 20, "max_job_bytes": 65536},
                },
            ),
            DeviceConfig(
                id="soak-modbus-tcp",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "typed_input_registers": [
                        {"address": 0, "data_type": "float32", "value": 230.0, "order": "ABCD"},
                        {"address": 2, "data_type": "float32", "value": 5.0, "order": "CDAB"},
                        {"address": 4, "data_type": "float32", "value": 50.0, "order": "ABCD"},
                    ],
                    "typed_holding_registers": [
                        {
                            "address": 10,
                            "data_type": "float32",
                            "value": 920.0,
                            "order": "CDAB",
                            "read_only": True,
                        },
                        {"address": 100, "data_type": "float32", "value": 1.0, "order": "ABCD"},
                    ],
                    "read_only_holding_registers": [100, 101],
                },
            ),
            DeviceConfig(
                id="soak-modbus-rtu",
                protocol="modbus_rtu",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "typed_holding_registers": [
                        {
                            "address": 10,
                            "data_type": "float32",
                            "value": 23.4,
                            "order": "CDAB",
                            "read_only": True,
                        }
                    ],
                },
            ),
        ],
    )


async def _send_tcp(host: str, port: int, payload: bytes) -> float:
    t0 = time.perf_counter()
    _reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(payload)
        await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()
    return (time.perf_counter() - t0) * 1000.0


async def _query_tcp(host: str, port: int, payload: bytes, min_bytes: int) -> tuple[bytes, float]:
    t0 = time.perf_counter()
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(payload)
        await writer.drain()
        buf = bytearray()
        deadline = time.monotonic() + 3.0
        while len(buf) < min_bytes and time.monotonic() < deadline:
            chunk = await asyncio.wait_for(reader.read(512), timeout=2.0)
            if not chunk:
                break
            buf.extend(chunk)
        return bytes(buf), (time.perf_counter() - t0) * 1000.0
    finally:
        writer.close()
        await writer.wait_closed()


async def run_mixed_soak(
    *,
    mode: str,
    duration_s: float,
    sample_interval_s: float,
    output_path: Path | None,
) -> dict[str, Any]:
    proc = psutil.Process(os.getpid())
    proc.cpu_percent(interval=None)

    zpl_payload = (FIXTURES_DIR / "simple_zpl2_0_3_0_50x70.zpl").read_bytes()
    tspl_payload = (FIXTURES_DIR / "rust_tspl2_0_3_0_50x70.tspl").read_bytes()
    esc_payload = (FIXTURES_DIR / "python_escpos_3_1_80mm.bin").read_bytes()

    zpl_dg_payload: bytes | None = None
    zpl_xg_payload: bytes | None = None
    if mode == "soak":
        from virtrig.printing.zpl_parser import encode_zpl_z64

        logo = b"\xff\xff\x81\x81\xbd\xbd\x81\x81\xff\xff" * 2
        zpl_dg_payload = f"~DGR:SOAK.GRF,20,2,{encode_zpl_z64(logo)}\r\n".encode("ascii")
        zpl_xg_payload = (
            b"^XA^PW400^LL560^FO20,20^XGR:SOAK.GRF,2,2^FS^FO20,60^A0N,24,24^FDSOAK-OK^FS^XZ"
        )

    rss_start_mb = proc.memory_info().rss / (1024 * 1024)
    fds_before = proc.num_fds() if hasattr(proc, "num_fds") else -1
    tasks_before = len(asyncio.all_tasks())

    # Bounded reservoir of latency samples per protocol so 1h soak memory stays flat!
    max_lat_samples = 20_000
    latencies: dict[str, list[float]] = {
        "zpl": [],
        "tspl": [],
        "escpos": [],
        "modbus_tcp": [],
        "modbus_rtu": [],
        "status_queries": [],
    }
    counts: dict[str, int] = {k: 0 for k in latencies}
    errors: list[str] = []
    fault_cycles_verified = 0
    isolation_checks_passed = 0
    samples: list[dict[str, Any]] = []
    peak_rss_mb = rss_start_mb
    peak_fds = fds_before
    cpu_samples: list[float] = []

    def _record(bucket: str, lat_ms: float) -> None:
        counts[bucket] += 1
        arr = latencies[bucket]
        if len(arr) < max_lat_samples:
            arr.append(lat_ms)
        else:
            # Deterministic stride replacement keeps bounded memory with recent coverage
            arr[counts[bucket] % max_lat_samples] = lat_ms

    cfg = _build_engine_config()
    stop_event = asyncio.Event()
    zpl_fault_lock = asyncio.Lock()

    t_start = time.perf_counter()
    started_at = datetime.now(UTC).isoformat()

    async with SimulationEngine(cfg) as engine:
        d_zpl = engine.devices.get("soak-zpl")
        d_tspl = engine.devices.get("soak-tspl")
        d_esc = engine.devices.get("soak-escpos")
        d_mtcp = engine.devices.get("soak-modbus-tcp")
        d_mrtu = engine.devices.get("soak-modbus-rtu")
        assert d_zpl.address and d_tspl.address and d_esc.address
        assert d_mtcp.address and d_mrtu.address

        if mode == "soak" and zpl_dg_payload is not None:
            await _send_tcp(d_zpl.address.host, d_zpl.address.port, zpl_dg_payload)

        async def _zpl_worker() -> None:
            idx = 0
            assert d_zpl.address is not None
            while not stop_event.is_set():
                try:
                    async with zpl_fault_lock:
                        payload = (
                            zpl_xg_payload
                            if (mode == "soak" and zpl_xg_payload is not None and idx % 3 == 0)
                            else zpl_payload
                        )
                        lat = await _send_tcp(d_zpl.address.host, d_zpl.address.port, payload)
                        _record("zpl", lat)
                    idx += 1
                    await asyncio.sleep(0.03 if mode == "soak" else 0.002)
                except Exception as exc:
                    errors.append(f"zpl_worker: {exc}")
                    await asyncio.sleep(0.05)

        async def _tspl_worker() -> None:
            assert d_tspl.address is not None
            while not stop_event.is_set():
                try:
                    lat = await _send_tcp(d_tspl.address.host, d_tspl.address.port, tspl_payload)
                    _record("tspl", lat)
                    if mode == "soak" and counts["tspl"] % 10 == 0:
                        reply, q_lat = await _query_tcp(
                            d_tspl.address.host, d_tspl.address.port, b"\x1b!?", 1
                        )
                        if reply != b"\x00":
                            errors.append(f"tspl_status_unexpected: {reply!r}")
                        _record("status_queries", q_lat)
                    await asyncio.sleep(0.03 if mode == "soak" else 0.002)
                except Exception as exc:
                    errors.append(f"tspl_worker: {exc}")
                    await asyncio.sleep(0.05)

        async def _escpos_worker() -> None:
            assert d_esc.address is not None
            while not stop_event.is_set():
                try:
                    lat = await _send_tcp(d_esc.address.host, d_esc.address.port, esc_payload)
                    _record("escpos", lat)
                    if mode == "soak" and counts["escpos"] % 10 == 0:
                        reply, q_lat = await _query_tcp(
                            d_esc.address.host, d_esc.address.port, b"\x10\x04\x01", 1
                        )
                        if not reply or (reply[0] & 0x08):
                            errors.append(f"escpos_status_unexpected: {reply!r}")
                        _record("status_queries", q_lat)
                    await asyncio.sleep(0.03 if mode == "soak" else 0.002)
                except Exception as exc:
                    errors.append(f"escpos_worker: {exc}")
                    await asyncio.sleep(0.05)

        async def _modbus_tcp_worker() -> None:
            assert d_mtcp.address is not None
            client = AsyncModbusTcpClient(
                host=d_mtcp.address.host, port=d_mtcp.address.port, timeout=2.0, retries=0
            )
            assert await client.connect()
            try:
                i = 0
                while not stop_event.is_set():
                    try:
                        t0 = time.perf_counter()
                        res = await client.read_input_registers(0, count=6, device_id=1)
                        if res.isError() or len(res.registers) != 6:
                            errors.append(f"modbus_tcp_read: {res}")
                        if i % 25 == 0:
                            ro = await client.write_register(100, 0x1234, device_id=1)
                            if not isinstance(ro, ExceptionResponse) or ro.exception_code != 0x02:
                                errors.append(f"modbus_tcp_ro: {ro}")
                        _record("modbus_tcp", (time.perf_counter() - t0) * 1000.0)
                        i += 1
                        await asyncio.sleep(0.005 if mode == "soak" else 0.001)
                    except Exception as exc:
                        errors.append(f"modbus_tcp_worker: {exc}")
                        await asyncio.sleep(0.05)
            finally:
                client.close()

        async def _modbus_rtu_worker() -> None:
            assert d_mrtu.address is not None
            client = AsyncModbusTcpClient(
                host=d_mrtu.address.host,
                port=d_mrtu.address.port,
                framer=FramerType.RTU,
                timeout=2.0,
                retries=0,
            )
            assert await client.connect()
            try:
                while not stop_event.is_set():
                    try:
                        t0 = time.perf_counter()
                        res = await client.read_holding_registers(10, count=2, device_id=1)
                        if res.isError() or list(res.registers) != [0x3333, 0x41BB]:
                            errors.append(f"modbus_rtu_read: {res}")
                        _record("modbus_rtu", (time.perf_counter() - t0) * 1000.0)
                        await asyncio.sleep(0.005 if mode == "soak" else 0.001)
                    except Exception as exc:
                        errors.append(f"modbus_rtu_worker: {exc}")
                        await asyncio.sleep(0.05)
            finally:
                client.close()

        async def _fault_and_isolation_worker() -> None:
            nonlocal fault_cycles_verified, isolation_checks_passed
            assert d_zpl.address and d_tspl.address and d_esc.address
            cycle_interval = max(15.0, min(150.0, duration_s / 24.0))
            fault_seq = [
                ("media_out", 1, 1, "1"),
                ("cover_open", 2, 2, "1"),
                ("paused", 1, 2, "1"),
                ("buffer_full", 1, 5, "1"),
            ]
            step = 0
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=cycle_interval)
                    break
                except TimeoutError:
                    pass
                fault_name, line_no, field_idx, expected_val = fault_seq[step % len(fault_seq)]
                step += 1
                async with zpl_fault_lock:
                    try:
                        if fault_name == "paused":
                            await _send_tcp(d_zpl.address.host, d_zpl.address.port, b"~PP")
                        elif fault_name == "buffer_full":
                            d_zpl.state.set("printer_status", "buffer_full")
                        else:
                            d_zpl.state.set("printer_status", fault_name)

                        raw_hs, q_lat = await _query_tcp(
                            d_zpl.address.host, d_zpl.address.port, b"~HS", 60
                        )
                        _record("status_queries", q_lat)
                        lines = raw_hs.decode("ascii", errors="replace").strip().splitlines()
                        if len(lines) != 3:
                            errors.append(f"fault_hs_lines({fault_name}): {raw_hs!r}")
                        else:
                            fields = lines[line_no - 1].strip("\x02\x03").split(",")
                            if fields[field_idx] != expected_val:
                                errors.append(
                                    f"fault_hs_flag({fault_name}): got {fields[field_idx]!r}"
                                )

                        # Isolation check: while ZPL is faulted, TSPL and ESC/POS stay READY
                        tspl_st, _ = await _query_tcp(
                            d_tspl.address.host, d_tspl.address.port, b"\x1b!?", 1
                        )
                        esc_st, _ = await _query_tcp(
                            d_esc.address.host, d_esc.address.port, b"\x10\x04\x01", 1
                        )
                        if tspl_st == b"\x00" and esc_st and (esc_st[0] & 0x08) == 0:
                            isolation_checks_passed += 1
                        else:
                            errors.append(f"isolation_breach: tspl={tspl_st!r}, esc={esc_st!r}")

                        # Recover ZPL via protocol command where supported or state reset
                        if fault_name == "paused":
                            await _send_tcp(d_zpl.address.host, d_zpl.address.port, b"~PS")
                        elif fault_name == "buffer_full":
                            await _send_tcp(d_zpl.address.host, d_zpl.address.port, b"~JA")
                        else:
                            d_zpl.state.set("printer_status", "ready")

                        raw_rec, q_lat2 = await _query_tcp(
                            d_zpl.address.host, d_zpl.address.port, b"~HS", 60
                        )
                        _record("status_queries", q_lat2)
                        rec_lines = raw_rec.decode("ascii", errors="replace").strip().splitlines()
                        if len(rec_lines) == 3:
                            r1 = rec_lines[0].strip("\x02\x03").split(",")
                            r2 = rec_lines[1].strip("\x02\x03").split(",")
                            if r1[1] == "0" and r1[2] == "0" and r1[5] == "0" and r2[2] == "0":
                                fault_cycles_verified += 1
                            else:
                                errors.append(f"fault_recovery_incomplete: {r1}, {r2}")
                    except Exception as exc:
                        errors.append(f"fault_worker({fault_name}): {exc}")
                        d_zpl.state.set("printer_status", "ready")

        async def _sampler_worker() -> None:
            nonlocal peak_rss_mb, peak_fds
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=sample_interval_s)
                    break
                except TimeoutError:
                    pass
                rss = proc.memory_info().rss / (1024 * 1024)
                cpu = proc.cpu_percent(interval=None)
                fds = proc.num_fds() if hasattr(proc, "num_fds") else -1
                peak_rss_mb = max(peak_rss_mb, rss)
                peak_fds = max(peak_fds, fds)
                cpu_samples.append(cpu)
                sample = {
                    "elapsed_s": round(time.perf_counter() - t_start, 1),
                    "rss_mb": round(rss, 2),
                    "cpu_pct": round(cpu, 2),
                    "fds": fds,
                    "tasks": len(asyncio.all_tasks()),
                    "counts": dict(counts),
                    "errors": len(errors),
                }
                samples.append(sample)
                if output_path is not None:
                    await asyncio.to_thread(
                        _write_json,
                        output_path,
                        {"in_progress": True, "samples": samples},
                    )

        workers = [
            asyncio.create_task(_zpl_worker(), name="soak-zpl"),
            asyncio.create_task(_tspl_worker(), name="soak-tspl"),
            asyncio.create_task(_escpos_worker(), name="soak-escpos"),
            asyncio.create_task(_modbus_tcp_worker(), name="soak-modbus-tcp"),
            asyncio.create_task(_modbus_rtu_worker(), name="soak-modbus-rtu"),
            asyncio.create_task(_sampler_worker(), name="soak-sampler"),
        ]
        if mode == "soak":
            workers.append(asyncio.create_task(_fault_and_isolation_worker(), name="soak-faults"))

        await asyncio.sleep(duration_s)
        stop_event.set()
        await asyncio.gather(*workers, return_exceptions=True)

        # Wait briefly for in-flight background thermal jobs to settle before shutdown
        await asyncio.sleep(0.5)
        rendered_summary = {
            "zpl_jobs_rendered": int(d_zpl.state.get("jobs_rendered") or 0),
            "tspl_jobs_rendered": int(d_tspl.state.get("jobs_rendered") or 0),
            "escpos_jobs_rendered": int(d_esc.state.get("jobs_rendered") or 0),
        }

    await asyncio.sleep(0.1)
    for dev_id in ("soak-zpl", "soak-tspl", "soak-escpos"):
        if get_printer_store(dev_id) is not None:
            errors.append(f"store_not_cleaned: {dev_id}")

    elapsed_s = time.perf_counter() - t_start
    rss_end_mb = proc.memory_info().rss / (1024 * 1024)
    peak_rss_mb = max(peak_rss_mb, rss_end_mb)
    fds_after = proc.num_fds() if hasattr(proc, "num_fds") else -1
    tasks_after = len(asyncio.all_tasks())
    avg_cpu = (
        round(statistics.mean(cpu_samples), 2) if cpu_samples else round(proc.cpu_percent(), 2)
    )

    total_ops = sum(counts.values())
    report: dict[str, Any] = {
        "virtrig_version": VIRTRIG_VERSION,
        "mode": mode,
        "started_at": started_at,
        "finished_at": datetime.now(UTC).isoformat(),
        "duration_s": round(elapsed_s, 3),
        "total_ops": total_ops,
        "aggregate_ops_per_s": round(total_ops / elapsed_s, 2) if elapsed_s > 0 else 0.0,
        "per_protocol_throughput_per_s": {
            k: round(v / elapsed_s, 2) if elapsed_s > 0 else 0.0 for k, v in counts.items()
        },
        "counts": counts,
        "rendered_summary": rendered_summary,
        "latencies_ms": {k: _summarize_latencies(v) for k, v in latencies.items()},
        "fault_cycles_verified": fault_cycles_verified,
        "isolation_checks_passed": isolation_checks_passed,
        "resources": {
            "rss_start_mb": round(rss_start_mb, 2),
            "rss_peak_mb": round(peak_rss_mb, 2),
            "rss_end_mb": round(rss_end_mb, 2),
            "avg_cpu_pct": avg_cpu,
            "fds_before": fds_before,
            "fds_peak": peak_fds,
            "fds_after": fds_after,
            "fd_delta": (fds_after - fds_before) if fds_before >= 0 else 0,
            "tasks_before": tasks_before,
            "tasks_after": tasks_after,
            "task_delta": tasks_after - tasks_before,
        },
        "error_count": len(errors),
        "errors_sample": errors[:20],
        "samples": samples,
    }
    if output_path is not None:
        await asyncio.to_thread(_write_json, output_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="VirtRig mixed-protocol benchmark & soak harness")
    parser.add_argument("--mode", choices=("compare", "soak"), default="compare")
    parser.add_argument("--duration", type=float, default=20.0)
    parser.add_argument("--sample-interval", type=float, default=60.0)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    report = asyncio.run(
        run_mixed_soak(
            mode=args.mode,
            duration_s=args.duration,
            sample_interval_s=args.sample_interval,
            output_path=args.output,
        )
    )
    print(json.dumps({k: v for k, v in report.items() if k != "samples"}, indent=2))
    return 0 if report["error_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
