"""Separate cold interpreter and hardware discovery costs from simulation ownership.

Run as a fresh process with python -m scripts.runner_resource_check. Use the
same handle counter and event loop entry point as the soak CLI. Never subtract
a guessed Windows offset or reset an increasing baseline between trials.
"""

from __future__ import annotations

import asyncio
import json
import platform
import tempfile
import threading
from pathlib import Path

from scripts import soak_benchmark as bench


def count() -> int:
    current = bench._open_fd_count()
    if current <= 0:
        raise RuntimeError("Process resource counter is unavailable")
    return current


async def control() -> dict[str, int]:
    """Measure metadata reads before any simulated endpoint has existed."""
    opened = count()
    platform.platform()
    discovered = count()
    bench._collect_hardware_specs()
    return {"loop_open": opened, "platform": discovered, "hardware": count()}


def main() -> None:
    if not __debug__:
        raise RuntimeError("Resource checks require assertions (omit -O)")
    before = count()
    controls = []
    for _ in range(2):
        sample = asyncio.run(control())
        controls.append({**sample, "loop_closed": count()})

    # Import the independent observer only after measuring the cold path.
    import psutil

    process = psutil.Process()
    threads = set(threading.enumerate())
    assert not process.net_connections(kind="tcp") and not process.children()
    trials = []
    with tempfile.TemporaryDirectory(prefix="virtrig_runner_") as directory:
        output = Path(directory) / "sample.json"
        for _ in range(5):
            start = count()
            ramp = asyncio.run(bench._run_concurrency_level(50, connect_window=10))
            assert ramp["ok_ops"] == 250 and not ramp["error_count"], ramp
            after_ramp = count()
            soak = asyncio.run(
                bench.run_continuous_soak(
                    duration_seconds=1,
                    interval_seconds=1,
                    output_path=output,
                    enable_tracemalloc=False,
                )
            )
            after_soak = count()
            assert soak["status"] == "completed" and not soak["lingering_tasks"], soak
            assert json.loads(output.read_bytes()) == soak
            output.unlink()
            assert not process.net_connections(kind="tcp") and not process.children(recursive=True)
            assert set(threading.enumerate()) == threads and not list(Path(directory).iterdir())
            trials.append({"before": start, "ramp": after_ramp, "soak": after_soak})

    result = {"cold": before, "controls": controls, "trials": trials, "end": count()}
    print("RUNNER_RESOURCES", json.dumps(result), flush=True)
    # The first complete pair exercises the executor used for JSON output.
    # Keep its cold totals and check for net growth over the four repetitions.
    assert trials[-1]["soak"] <= trials[0]["soak"], trials


if __name__ == "__main__":
    main()
