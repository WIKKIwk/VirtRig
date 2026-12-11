"""Shared helpers for reproducible VirtRig application compatibility suites.

All suites run inside an isolated virtual environment that installs the published
PyPI ``virtrig==0.6.0`` package (never the editable repository working tree),
launch unmodified third-party applications against real local TCP and POSIX PTY
endpoints, use deterministic readiness/state polling (no blind fixed sleeps),
and guarantee bounded timeouts plus clean process and filesystem teardown.
"""

from __future__ import annotations

import contextlib
import importlib.metadata
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

T = TypeVar("T")

EXPECTED_VIRTRIG_VERSION = os.environ.get("VIRTRIG_APP_COMPAT_EXPECTED_VERSION", "0.6.0")

# Proxy-free HTTP opener for local loopback communication (127.0.0.1).
# Prevents host/CI HTTP_PROXY or HTTPS_PROXY env vars from hijacking localhost tests.
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

_SANITIZE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"/Users/[A-Za-z0-9._-]+/"), "<HOME>/"),
    (re.compile(r"/home/[A-Za-z0-9._-]+/"), "<HOME>/"),
    (re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\"), "<HOME>/"),
)


def assert_published_virtrig() -> str:
    """Assert that tests are executing against the published PyPI ``virtrig==0.6.0`` package."""
    import virtrig

    installed_version = importlib.metadata.version("virtrig")
    assert installed_version == EXPECTED_VIRTRIG_VERSION, (
        f"Expected published virtrig=={EXPECTED_VIRTRIG_VERSION}, got {installed_version!r}"
    )
    pkg_file = Path(virtrig.__file__ or "").resolve()
    repo_src = (Path(__file__).resolve().parents[2] / "src" / "virtrig").resolve()
    assert not str(pkg_file).startswith(str(repo_src)), (
        f"virtrig imported from local repository source ({pkg_file}); "
        f"expected isolated site-packages install of virtrig=={EXPECTED_VIRTRIG_VERSION}"
    )
    return installed_version


def get_cache_root() -> Path:
    """Return the isolated application compatibility cache root directory."""
    env_dir = os.environ.get("VIRTRIG_APP_COMPAT_CACHE")
    if env_dir:
        return Path(env_dir).resolve()
    return (Path(__file__).resolve().parents[2] / ".cache" / "app_compat").resolve()


def get_artifact_dir() -> Path | None:
    """Return optional directory where sanitized test logs/reports should be written."""
    env_dir = os.environ.get("VIRTRIG_APP_COMPAT_ARTIFACTS")
    if not env_dir:
        return None
    path = Path(env_dir).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def sanitize_text(text: str) -> str:
    """Redact local home directory paths from captured logs before persisting artifacts."""
    cleaned = text
    for pattern, replacement in _SANITIZE_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def write_sanitized_artifact(filename: str, content: str) -> None:
    """Write a sanitized text artifact if ``VIRTRIG_APP_COMPAT_ARTIFACTS`` is set."""
    art_dir = get_artifact_dir()
    if art_dir is None:
        return
    (art_dir / filename).write_text(sanitize_text(content), encoding="utf-8")


def pick_free_port(host: str = "127.0.0.1") -> int:
    """Reserve and return an available ephemeral localhost TCP port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def clean_subprocess_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build a subprocess environment with proxy variables stripped for loopback reliability."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
    }
    env["NO_PROXY"] = "127.0.0.1,localhost"
    if extra:
        env.update(extra)
    return env


def poll_until(
    predicate: Callable[[], T | None],
    *,
    timeout: float,
    interval: float = 0.1,
    description: str,
) -> T:
    """Poll ``predicate`` until it returns a truthy/non-None value or raise ``TimeoutError``."""
    deadline = time.monotonic() + timeout
    last_error: BaseException | None = None
    while True:
        try:
            result = predicate()
            if result is not None and result is not False:
                return result
        except Exception as exc:
            last_error = exc
        if time.monotonic() >= deadline:
            detail = f" (last error: {last_error!r})" if last_error is not None else ""
            raise TimeoutError(f"Timed out after {timeout:.1f}s waiting for: {description}{detail}")
        time.sleep(min(interval, max(0.01, deadline - time.monotonic())))


def http_json(
    method: str,
    url: str,
    payload: Any | None = None,
    *,
    timeout: float = 5.0,
) -> tuple[int, Any]:
    """Perform a loopback HTTP request returning ``(status_code, parsed_json_or_text)``."""
    data: bytes | None = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            return resp.status, json.loads(raw) if raw else None
        except json.JSONDecodeError:
            return resp.status, raw


def get_modbus_hr(sim: Any, device_id: str, address: int) -> int | None:
    """Read a Modbus holding register from VirtRig's public ``get_state`` snapshot."""
    snap = sim.get_state(device_id)
    override_key = f"holding_register.{address}"
    if override_key in snap:
        return int(snap[override_key])
    table = snap.get("holding_registers")
    if isinstance(table, dict):
        val = table.get(address, table.get(str(address)))
        if val is not None:
            return int(val)
    return None


def get_modbus_coil(sim: Any, device_id: str, address: int) -> bool | None:
    """Read a Modbus coil from VirtRig's public ``get_state`` snapshot."""
    snap = sim.get_state(device_id)
    override_key = f"coil.{address}"
    if override_key in snap:
        return bool(snap[override_key])
    table = snap.get("coils")
    if isinstance(table, dict):
        val = table.get(address, table.get(str(address)))
        if val is not None:
            return bool(val)
    return None


class ManagedProcess:
    """Subprocess wrapper with background output draining and guaranteed process-group cleanup."""

    def __init__(
        self,
        cmd: list[str],
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        name: str = "app",
    ) -> None:
        self.cmd = cmd
        self.cwd = cwd
        self.env = env
        self.name = name
        self._proc: subprocess.Popen[str] | None = None
        self._lines: list[str] = []
        self._lock = threading.Lock()
        self._reader_thread: threading.Thread | None = None

    def start(self) -> ManagedProcess:
        popen_kwargs: dict[str, Any] = {
            "cwd": str(self.cwd) if self.cwd else None,
            "env": self.env,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "bufsize": 1,
        }
        if sys.platform != "win32":
            popen_kwargs["start_new_session"] = True
        self._proc = subprocess.Popen(self.cmd, **popen_kwargs)
        self._reader_thread = threading.Thread(
            target=self._drain_output,
            name=f"drain-{self.name}",
            daemon=True,
        )
        self._reader_thread.start()
        return self

    def _drain_output(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        for line in self._proc.stdout:
            with self._lock:
                self._lines.append(line.rstrip("\r\n"))

    @property
    def returncode(self) -> int | None:
        return None if self._proc is None else self._proc.poll()

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def logs(self) -> str:
        with self._lock:
            return "\n".join(self._lines)

    def log_lines(self) -> list[str]:
        with self._lock:
            return list(self._lines)

    def has_log_matching(self, pattern: str | re.Pattern[str]) -> bool:
        rx = re.compile(pattern) if isinstance(pattern, str) else pattern
        with self._lock:
            return any(rx.search(line) for line in self._lines)

    def stop(self, *, timeout: float = 10.0) -> int | None:
        """Gracefully terminate the process group, falling back to SIGKILL on timeout."""
        proc = self._proc
        if proc is None:
            return None
        try:
            if proc.poll() is None:
                if sys.platform != "win32":
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(proc.pid, signal.SIGTERM)
                else:
                    proc.terminate()
                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    if sys.platform != "win32":
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(proc.pid, signal.SIGKILL)
                    else:
                        proc.kill()
                    proc.wait(timeout=5.0)
        finally:
            if self._reader_thread is not None:
                self._reader_thread.join(timeout=2.0)
        return proc.returncode

    def __enter__(self) -> ManagedProcess:
        return self.start()

    def __exit__(self, *_exc: object) -> None:
        self.stop()
