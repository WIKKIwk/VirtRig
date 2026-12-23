"""Controlled multi-revision alternating performance benchmark with host telemetry.

Compares exact Git revisions in isolated detached worktrees under identical Python
dependencies, concurrency, seed, warm-up, cooldown, and mixed-protocol workloads
(``scripts/mixed_protocol_soak.py``). Records host CPU model, frequency, thermal
sensors, load averages, per-trial CPU time/op, latency percentiles, peak/end RSS,
file-descriptor delta, residual asyncio tasks, paired differences, and 95% CIs.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import psutil

REPO = Path(__file__).resolve().parents[1]

DEFAULT_REVISIONS: tuple[tuple[str, str], ...] = (
    ("M38", "5135056e89dc583ed072b288e8b56254ca2c7f49"),
    ("M39", "2e9c1f6722bdda7eb1382f285f397df2941ac407"),
    ("M40", "HEAD"),
)

# Two-sided 95% Student-t critical values by degrees of freedom (df = n - 1)
_T_CRIT_95: dict[int, float] = {
    1: 12.706204736432095,
    2: 4.302652729911275,
    3: 3.182446305284263,
    4: 2.7764451051977987,
    5: 2.5705818366147395,
    6: 2.4469118487916806,
    7: 2.3646242510102993,
    8: 2.3060041350333704,
    9: 2.2621571627409915,
    10: 2.2281388519649385,
    11: 2.200985160082949,
    14: 2.1447866879169273,
    19: 2.093024054408263,
}


def _t_crit(n: int) -> float:
    df = max(1, n - 1)
    return _T_CRIT_95.get(df, 1.959963984540054)


def _stats(values: list[float]) -> dict[str, float]:
    n = len(values)
    mean = statistics.mean(values)
    med = statistics.median(values)
    sd = statistics.stdev(values) if n > 1 else 0.0
    half_ci = _t_crit(n) * sd / math.sqrt(n) if n > 1 else 0.0
    return {
        "n": float(n),
        "median": round(med, 3),
        "mean": round(mean, 3),
        "stdev": round(sd, 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "ci95_low": round(mean - half_ci, 3),
        "ci95_high": round(mean + half_ci, 3),
    }


def _paired_stats(a_vals: list[float], b_vals: list[float]) -> dict[str, Any]:
    diffs = [b - a for a, b in zip(a_vals, b_vals, strict=True)]
    pct_diffs = [((b - a) / a * 100.0) if a else 0.0 for a, b in zip(a_vals, b_vals, strict=True)]
    return {
        "abs_diff": _stats(diffs),
        "pct_diff": _stats(pct_diffs),
        "positive_pairs": sum(1 for d in diffs if d > 0),
        "negative_pairs": sum(1 for d in diffs if d < 0),
        "equal_pairs": sum(1 for d in diffs if d == 0),
        "raw_diffs": [round(d, 3) for d in diffs],
    }


def _read_cpu_model() -> str:
    if sys.platform == "linux":
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.exists():
            for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    elif sys.platform == "darwin":
        res = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    return platform.processor() or platform.machine()


def _read_cpu_freq_mhz() -> float | None:
    try:
        freq = psutil.cpu_freq()
        if freq is not None and freq.current > 0:
            return round(float(freq.current), 1)
    except Exception:
        pass
    if sys.platform == "linux":
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.exists():
            mhz_vals: list[float] = []
            for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.lower().startswith("cpu mhz"):
                    try:
                        mhz_vals.append(float(line.split(":", 1)[1].strip()))
                    except ValueError:
                        continue
            if mhz_vals:
                return round(statistics.mean(mhz_vals), 1)
    return None


def _read_thermal_status() -> dict[str, Any]:
    out: dict[str, Any] = {}
    if sys.platform == "linux":
        thermal_dir = Path("/sys/class/thermal")
        if thermal_dir.exists():
            zones: dict[str, float] = {}
            for zone in sorted(thermal_dir.glob("thermal_zone*")):
                tfile = zone / "temp"
                if tfile.exists():
                    try:
                        val = int(tfile.read_text(encoding="utf-8").strip()) / 1000.0
                        zones[zone.name] = round(val, 1)
                    except (OSError, ValueError):
                        continue
            if zones:
                out["linux_thermal_c"] = zones
        gov_file = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
        if gov_file.exists():
            with contextlib.suppress(OSError):
                out["scaling_governor"] = gov_file.read_text(encoding="utf-8").strip()
    elif sys.platform == "darwin":
        res = subprocess.run(["pmset", "-g", "therm"], capture_output=True, text=True, check=False)
        if res.returncode == 0:
            out["macos_pmset_therm"] = " | ".join(
                ln.strip() for ln in res.stdout.splitlines() if ln.strip()
            )
    return out


def collect_host_snapshot() -> dict[str, Any]:
    load_avg: tuple[float, float, float] | None = None
    if hasattr(os, "getloadavg"):
        try:
            la = os.getloadavg()
            load_avg = (round(la[0], 2), round(la[1], 2), round(la[2], 2))
        except OSError:
            load_avg = None
    vm = psutil.virtual_memory()
    return {
        "os": platform.platform(),
        "machine": platform.machine(),
        "python_version": platform.python_version(),
        "cpu_model": _read_cpu_model(),
        "cpu_count_logical": os.cpu_count(),
        "cpu_freq_mhz": _read_cpu_freq_mhz(),
        "system_cpu_pct": round(psutil.cpu_percent(interval=0.1), 1),
        "memory_total_gb": round(vm.total / (1024**3), 2),
        "load_avg": list(load_avg) if load_avg is not None else None,
        "thermal": _read_thermal_status(),
    }


def _resolve_sha(ref: str) -> str:
    return subprocess.check_output(["git", "rev-parse", ref], cwd=REPO, text=True).strip()


def _run_one(worktree: Path, duration: int, warmup: float, out_path: Path) -> dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{worktree / 'src'}{os.pathsep}{REPO}"
    code = f"""
import asyncio, json, os
from pathlib import Path
import psutil
import virtrig
from scripts.mixed_protocol_soak import run_mixed_soak

async def _main():
    if {warmup} > 0:
        await run_mixed_soak(
            mode="compare", duration_s={warmup}, sample_interval_s=9999.0, output_path=None
        )
        await asyncio.sleep(0.5)
    proc = psutil.Process(os.getpid())
    ct0 = proc.cpu_times()
    res = await run_mixed_soak(
        mode="compare", duration_s={duration}, sample_interval_s=5.0, output_path=None
    )
    ct1 = proc.cpu_times()
    cpu_s = (ct1.user - ct0.user) + (ct1.system - ct0.system)
    res["virtrig_file"] = str(Path(virtrig.__file__).resolve())
    res["cpu_time_s"] = round(cpu_s, 4)
    res["cpu_ms_per_op"] = round(cpu_s * 1000.0 / max(1, res["total_ops"]), 4)
    try:
        res["resources"]["uss_end_mb"] = round(proc.memory_full_info().uss / (1024 * 1024), 2)
    except Exception:
        res["resources"]["uss_end_mb"] = None
    res.pop("samples", None)
    Path({str(out_path)!r}).write_text(json.dumps(res), encoding="utf-8")

asyncio.run(_main())
"""
    host_before = {
        "cpu_freq_mhz": _read_cpu_freq_mhz(),
        "system_cpu_pct": round(psutil.cpu_percent(interval=0.05), 1),
    }
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        timeout=duration + 90,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Trial failed for {worktree}:\n{proc.stdout}\n{proc.stderr}")
    data = dict(json.loads(out_path.read_text(encoding="utf-8")))
    expected_prefix = str((worktree / "src").resolve())
    actual_file = str(Path(data["virtrig_file"]).resolve())
    if not actual_file.startswith(expected_prefix):
        raise RuntimeError(f"Wrong virtrig imported: {actual_file} != {expected_prefix}")
    data["host_telemetry"] = {
        "before": host_before,
        "after_cpu_freq_mhz": _read_cpu_freq_mhz(),
    }
    return data


def _build_balanced_orders(labels: list[str], blocks: int) -> list[list[str]]:
    k = len(labels)
    return [[labels[(b + i) % k] for i in range(k)] for b in range(blocks)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Controlled multi-revision VirtRig benchmark")
    parser.add_argument(
        "--revision",
        action="append",
        default=[],
        help="Revision pair LABEL=GIT_REF (repeatable; defaults to M36, M37, M38, M39=HEAD)",
    )
    parser.add_argument("--blocks", type=int, default=10, help="Balanced blocks (default: 10)")
    parser.add_argument(
        "--trial-duration", type=int, default=10, help="Per-trial seconds (default: 10)"
    )
    parser.add_argument("--warmup", type=float, default=2.0, help="Warmup seconds (default: 2.0)")
    parser.add_argument(
        "--cooldown", type=float, default=1.5, help="Cooldown seconds (default: 1.5)"
    )
    parser.add_argument(
        "--sustained-duration", type=int, default=60, help="Sustained run seconds (default: 60)"
    )
    parser.add_argument("--json-out", required=True, help="Output JSON report path")
    args = parser.parse_args(argv)

    pairs: list[tuple[str, str]] = []
    if args.revision:
        for raw in args.revision:
            lbl, ref = raw.split("=", 1)
            pairs.append((lbl.strip(), _resolve_sha(ref.strip())))
    else:
        for lbl, ref in DEFAULT_REVISIONS:
            pairs.append((lbl, _resolve_sha(ref)))

    revisions = dict(pairs)
    labels = [lbl for lbl, _ in pairs]
    host_start = collect_host_snapshot()
    print("Host snapshot:", json.dumps(host_start), flush=True)

    wt_root = Path(tempfile.mkdtemp(prefix="virtrig_perf_"))
    worktrees: dict[str, Path] = {}
    try:
        for label, sha in revisions.items():
            wt = wt_root / f"wt-{label.lower()}"
            subprocess.run(
                ["git", "worktree", "add", "--detach", str(wt), sha],
                cwd=REPO,
                check=True,
                capture_output=True,
                text=True,
            )
            worktrees[label] = wt

        orders = _build_balanced_orders(labels, args.blocks)
        raw_trials: list[dict[str, Any]] = []
        by_rev: dict[str, list[dict[str, Any]]] = {lbl: [] for lbl in labels}

        for block_idx, order in enumerate(orders, start=1):
            for rev in order:
                out_p = wt_root / f"trial_b{block_idx}_{rev}.json"
                trial = _run_one(
                    worktrees[rev],
                    duration=args.trial_duration,
                    warmup=args.warmup,
                    out_path=out_p,
                )
                trial["revision"] = rev
                trial["block"] = block_idx
                raw_trials.append(trial)
                by_rev[rev].append(trial)
                print(
                    f"[Block {block_idx:2d}/{args.blocks}] {rev}: "
                    f"{trial['aggregate_ops_per_s']:7.2f} ops/s | "
                    f"cpu={trial['cpu_ms_per_op']:.3f} ms/op | "
                    f"rss={trial['resources']['rss_peak_mb']:.2f} MB | "
                    f"err={trial['error_count']}",
                    flush=True,
                )
                if args.cooldown > 0:
                    time.sleep(args.cooldown)

        sustained: dict[str, dict[str, Any]] = {}
        if args.sustained_duration > 0:
            for rev in labels:
                out_p = wt_root / f"sustained_{rev}.json"
                sres = _run_one(
                    worktrees[rev],
                    duration=args.sustained_duration,
                    warmup=min(5.0, max(1.0, args.warmup)),
                    out_path=out_p,
                )
                sres["revision"] = rev
                sustained[rev] = sres
                print(
                    f"[Sustained {args.sustained_duration}s] {rev}: "
                    f"{sres['aggregate_ops_per_s']:7.2f} ops/s | "
                    f"cpu={sres['cpu_ms_per_op']:.3f} ms/op | "
                    f"rss={sres['resources']['rss_peak_mb']:.2f} MB",
                    flush=True,
                )
                time.sleep(3.0)

        def _rev_summary(trials: list[dict[str, Any]]) -> dict[str, Any]:
            return {
                "aggregate_ops_per_s": _stats([t["aggregate_ops_per_s"] for t in trials]),
                "zpl_ops_per_s": _stats(
                    [t["per_protocol_throughput_per_s"]["zpl"] for t in trials]
                ),
                "tspl_ops_per_s": _stats(
                    [t["per_protocol_throughput_per_s"]["tspl"] for t in trials]
                ),
                "escpos_ops_per_s": _stats(
                    [t["per_protocol_throughput_per_s"]["escpos"] for t in trials]
                ),
                "modbus_tcp_ops_per_s": _stats(
                    [t["per_protocol_throughput_per_s"]["modbus_tcp"] for t in trials]
                ),
                "modbus_rtu_ops_per_s": _stats(
                    [t["per_protocol_throughput_per_s"]["modbus_rtu"] for t in trials]
                ),
                "zpl_p50_ms": _stats([t["latencies_ms"]["zpl"]["p50_ms"] for t in trials]),
                "zpl_p95_ms": _stats([t["latencies_ms"]["zpl"]["p95_ms"] for t in trials]),
                "zpl_p99_ms": _stats([t["latencies_ms"]["zpl"]["p99_ms"] for t in trials]),
                "cpu_ms_per_op": _stats([t["cpu_ms_per_op"] for t in trials]),
                "rss_peak_mb": _stats([t["resources"]["rss_peak_mb"] for t in trials]),
                "rss_end_mb": _stats([t["resources"]["rss_end_mb"] for t in trials]),
                "total_errors": sum(t["error_count"] for t in trials),
                "max_fd_delta": max(t["resources"]["fd_delta"] for t in trials),
                "max_task_delta": max(t["resources"]["task_delta"] for t in trials),
            }

        def _paired_pair(ra: str, rb: str) -> dict[str, Any]:
            return {
                "aggregate_ops_per_s": _paired_stats(
                    [t["aggregate_ops_per_s"] for t in by_rev[ra]],
                    [t["aggregate_ops_per_s"] for t in by_rev[rb]],
                ),
                "cpu_ms_per_op": _paired_stats(
                    [t["cpu_ms_per_op"] for t in by_rev[ra]],
                    [t["cpu_ms_per_op"] for t in by_rev[rb]],
                ),
                "rss_peak_mb": _paired_stats(
                    [t["resources"]["rss_peak_mb"] for t in by_rev[ra]],
                    [t["resources"]["rss_peak_mb"] for t in by_rev[rb]],
                ),
                "rss_end_mb": _paired_stats(
                    [t["resources"]["rss_end_mb"] for t in by_rev[ra]],
                    [t["resources"]["rss_end_mb"] for t in by_rev[rb]],
                ),
            }

        paired: dict[str, Any] = {}
        for idx_a, ra in enumerate(labels):
            for rb in labels[idx_a + 1 :]:
                paired[f"{rb}_minus_{ra}"] = _paired_pair(ra, rb)

        report = {
            "host_start": host_start,
            "host_end": collect_host_snapshot(),
            "config": {
                "blocks": args.blocks,
                "trial_duration_s": args.trial_duration,
                "warmup_s": args.warmup,
                "cooldown_s": args.cooldown,
                "sustained_duration_s": args.sustained_duration,
            },
            "revisions": revisions,
            "summary_blocks": {rev: _rev_summary(by_rev[rev]) for rev in labels},
            "paired_differences": paired,
            "sustained": sustained,
            "raw_trials": raw_trials,
        }
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"WROTE: {out_path}", flush=True)
        return 0
    finally:
        for wt in worktrees.values():
            subprocess.run(
                ["git", "worktree", "remove", "--force", str(wt)],
                cwd=REPO,
                capture_output=True,
                check=False,
            )
        shutil.rmtree(wt_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
