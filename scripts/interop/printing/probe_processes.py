"""Measure the audited optional renderer wrapper without installing its .NET graph.

Only the pinned Python module is loaded. The child workload is ours, uses no
network and always has a short independent deadline. A green measurement job
means we collected observations and cleaned up, not that the candidate passed.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import psutil

SHA256 = "4f78c940d06d9d66a1f1bba7cbfcefbfbcf23c2e0b8ac0f6055f62613d177d95"
# The grandchild signals readiness after inheriting both pipe handles.
HELPER = """
from pathlib import Path
import subprocess, sys, time
marker = Path(sys.argv[1])
child = "import os,sys,time,pathlib; " + (
    "pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(9)"
)
subprocess.Popen([sys.executable, '-I', '-c', child, str(marker)],
                 stdout=sys.stdout, stderr=sys.stderr)
if sys.argv[2] != 'early_exit':
    time.sleep(10)
"""
FLOOD = """
import sys, threading
def write(stream, byte):
    for _ in range(64):
        stream.buffer.write(byte * 16384)
t = threading.Thread(target=write, args=(sys.stderr, b'e'))
t.start()
write(sys.stdout, b'o')
t.join()
"""


def load(path: Path) -> ModuleType:
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Unexpected renderer revision")
    spec = importlib.util.spec_from_file_location("reviewed_renderer", path)
    assert spec and spec.loader
    renderer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(renderer)
    return renderer


def alive(p: psutil.Process) -> bool:
    try:
        return p.is_running() and p.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def observe(module: ModuleType, mode: str, root: Path) -> dict[str, object]:
    marker = root / mode
    threads = set(threading.enumerate())
    parent: list[subprocess.Popen[bytes]] = []
    children: list[psutil.Process] = []
    wait: Callable[..., int] = subprocess.Popen.wait

    def barrier(p: subprocess.Popen[bytes], timeout: float | None = None) -> int:
        if not parent:
            parent.append(p)
            deadline = time.monotonic() + 5
            while not marker.exists() or not marker.stat().st_size:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Child did not report ready")
                time.sleep(0.01)
            children.append(psutil.Process(int(marker.read_text())))
            if mode == "cancel":
                raise asyncio.CancelledError
        return wait(p, timeout=timeout)

    then = time.monotonic()
    try:
        with patch.object(subprocess.Popen, "wait", barrier):
            try:
                rc, _, _ = module._run_bounded(
                    [sys.executable, "-I", "-c", HELPER, str(marker), mode],
                    env=module._clean_subprocess_env(),
                    timeout=1.0,
                )
                assert rc == 0 and mode == "early_exit"
            except subprocess.TimeoutExpired:
                assert mode == "timeout"
            except asyncio.CancelledError:
                assert mode == "cancel"
        elapsed = time.monotonic() - then
        assert elapsed < 8
        return {
            "case": mode,
            "seconds": round(elapsed, 3),
            "parent_alive": parent[0].poll() is None,
            "child_alive": alive(children[0]),
            "readers_alive": len(set(threading.enumerate()) - threads),
        }
    finally:
        for p in parent:
            if p.poll() is None:
                p.kill()
            p.wait(timeout=5)
        for child in children:
            if alive(child):
                with contextlib.suppress(psutil.NoSuchProcess):
                    child.kill()
            deadline = time.monotonic() + 5
            while alive(child) and time.monotonic() < deadline:
                time.sleep(0.01)
            assert not alive(child)
        for reader in set(threading.enumerate()) - threads:
            reader.join(timeout=5)
            assert not reader.is_alive()
        for p in parent:
            for pipe in (p.stdout, p.stderr):
                if pipe:
                    pipe.close()


def main() -> None:
    if not __debug__:
        raise RuntimeError("Assertions required")
    module = load(Path(sys.argv[1]))
    rc, out, err = module._run_bounded(
        [sys.executable, "-I", "-c", FLOOD], env=module._clean_subprocess_env(), timeout=10
    )
    assert rc == 0
    for stream, char in ((out, "o"), (err, "e")):
        assert stream == char * 32768 + "\n... [truncated, 1048576 bytes total]"
    print("PIPES_OK simultaneous 1048576 bytes each, retained 32768 bytes per pipe")
    with tempfile.TemporaryDirectory() as tmp:
        for case in ("timeout", "early_exit", "cancel"):
            print("OBSERVED", json.dumps(observe(module, case, Path(tmp))))
    assert not Path(tmp).exists()
    print("PROBE_CLEANUP_OK", sys.platform)


if __name__ == "__main__":
    main()
