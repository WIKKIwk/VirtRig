"""Reproducible benchmark measuring VirtRig startup latency, memory, and concurrent device capacity.

Run with:
    uv run python scripts/benchmark.py
"""

from __future__ import annotations

import asyncio
import gc
import platform
import resource
import sys
import time
import tracemalloc
from dataclasses import dataclass

from virtrig.config import EngineConfig
from virtrig.devices import (
    build_generic_tcp_device_config,
    build_modbus_tcp_device_config,
    build_mt_sics_scale_config,
)
from virtrig.engine import SimulationEngine


@dataclass(frozen=True, slots=True)
class BenchmarkRow:
    device_count: int
    startup_ms: float
    roundtrip_all_ms: float
    shutdown_ms: float
    peak_tracemalloc_mib: float
    rss_mib: float


def _rss_mib() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # On macOS ru_maxrss is in bytes; on Linux it is in KiB.
    if sys.platform == "darwin":
        return usage / (1024.0 * 1024.0)
    return usage / 1024.0


def _build_mixed_config(device_count: int) -> EngineConfig:
    devices = []
    for idx in range(device_count):
        mod = idx % 3
        if mod == 0:
            devices.append(
                build_generic_tcp_device_config(
                    f"tcp-{idx}",
                    rules=[{"match": "PING", "response": "PONG"}],
                )
            )
        elif mod == 1:
            devices.append(
                build_modbus_tcp_device_config(
                    f"plc-{idx}",
                    holding_registers={0: idx},
                )
            )
        else:
            devices.append(
                build_mt_sics_scale_config(
                    f"scale-{idx}",
                    initial_gross_weight=float(idx),
                )
            )
    return EngineConfig(seed=1, devices=devices)


async def _probe_device(dev_id: str, host: str, port: int) -> None:
    reader, writer = await asyncio.open_connection(host, port)
    try:
        if dev_id.startswith("tcp-"):
            writer.write(b"PING\n")
            await writer.drain()
            assert await asyncio.wait_for(reader.readline(), timeout=3.0) == b"PONG\n"
        elif dev_id.startswith("plc-"):
            # Raw Modbus TCP FC 0x03 Read Holding Register 0 count 1
            writer.write(b"\x00\x01\x00\x00\x00\x06\x01\x03\x00\x00\x00\x01")
            await writer.drain()
            resp = await asyncio.wait_for(reader.readexactly(11), timeout=3.0)
            assert resp[7] == 0x03
        else:
            writer.write(b"S\r\n")
            await writer.drain()
            line = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=3.0)
            assert line.startswith(b"S S ")
    finally:
        writer.close()
        await writer.wait_closed()


async def benchmark_scale(device_count: int) -> BenchmarkRow:
    gc.collect()
    tracemalloc.start()
    try:
        cfg = _build_mixed_config(device_count)
        t_start = time.perf_counter()
        engine = SimulationEngine(cfg)
        addresses = await engine.start()
        startup_ms = (time.perf_counter() - t_start) * 1000.0

        t_rt = time.perf_counter()
        await asyncio.gather(
            *(_probe_device(dev_id, addr.host, addr.port) for dev_id, addr in addresses.items())
        )
        roundtrip_all_ms = (time.perf_counter() - t_rt) * 1000.0

        t_stop = time.perf_counter()
        await engine.stop()
        shutdown_ms = (time.perf_counter() - t_stop) * 1000.0

        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    return BenchmarkRow(
        device_count=device_count,
        startup_ms=startup_ms,
        roundtrip_all_ms=roundtrip_all_ms,
        shutdown_ms=shutdown_ms,
        peak_tracemalloc_mib=peak_bytes / (1024.0 * 1024.0),
        rss_mib=_rss_mib(),
    )


async def main() -> None:
    print(
        f"Environment: Python {platform.python_version()} | "
        f"OS: {platform.system()} {platform.release()} ({platform.machine()})"
    )
    print("Workload: Equal mix of Generic TCP, Modbus TCP, and MT-SICS devices on 127.0.0.1:0\n")
    print(
        f"{'Devices':>8} | {'Startup (ms)':>12} | {'All-Device RT (ms)':>18} | "
        f"{'Shutdown (ms)':>13} | {'Peak PyAlloc (MiB)':>18} | {'Max RSS (MiB)':>13}"
    )
    print("-" * 96)
    for count in (1, 10, 50, 100):
        row = await benchmark_scale(count)
        print(
            f"{row.device_count:>8} | {row.startup_ms:>12.2f} | {row.roundtrip_all_ms:>18.2f} | "
            f"{row.shutdown_ms:>13.2f} | {row.peak_tracemalloc_mib:>18.2f} | {row.rss_mib:>13.2f}"
        )


if __name__ == "__main__":
    asyncio.run(main())
