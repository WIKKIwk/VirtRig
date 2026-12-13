"""Interruption tests for external clients. Only loopback and owned Python children are used."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from scripts.interop import run_interop
from scripts.interop.socketcan import verify_vcan


@pytest.mark.parametrize("cancel", [False, True])
async def test_interop_client_failure_closes_control_and_reaps_child(cancel: bool) -> None:
    spawned = asyncio.Event()
    children: list[asyncio.subprocess.Process] = []
    ports: dict[str, int] = {}
    launch = asyncio.create_subprocess_exec
    # The child blocks until explicitly released. The deadline is a test guard.
    command = [sys.executable, "-c", "import threading; threading.Event().wait(30)"]

    async def intercept(*args: str) -> asyncio.subprocess.Process:
        ports.update(json.loads(args[-1]))
        if not cancel:
            raise FileNotFoundError("client unavailable")
        child = await launch(*args)
        children.append(child)
        spawned.set()
        return child

    try:
        async with asyncio.timeout(15):
            with (
                patch.object(sys, "argv", ["run_interop.py", *command]),
                patch.object(asyncio, "create_subprocess_exec", intercept),
            ):
                task = asyncio.create_task(run_interop.main())
                if cancel:
                    await spawned.wait()
                    reader, writer = await asyncio.open_connection("127.0.0.1", ports["ctrl_port"])
                    try:
                        writer.write(b'{"cmd":"clear_faults"}\n')
                        await writer.drain()
                        assert json.loads(await reader.readline()) == {"ok": True}
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                        assert children[0].returncode is not None
                        assert await reader.read() == b""
                    finally:
                        writer.close()
                        await writer.wait_closed()
                else:
                    with pytest.raises(FileNotFoundError, match="client unavailable"):
                        await task
                assert len(ports) == 5

                async def assert_closed(port: int) -> None:
                    with pytest.raises(OSError):
                        await asyncio.open_connection("127.0.0.1", port)

                await asyncio.gather(*(assert_closed(port) for port in ports.values()))
    finally:
        for child in children:
            if child.returncode is None:
                child.kill()
                await child.wait()


def test_failed_sender_reaps_capture_and_removes_its_log() -> None:
    """Stand in for candump's post-bind log without requiring a CAN interface."""
    launch = subprocess.Popen
    children: list[subprocess.Popen[str]] = []
    directories: list[Path] = []

    def start_capture(_cmd: list[str], **kwargs: Any) -> subprocess.Popen[str]:
        directories.append(Path(kwargs["cwd"]))
        code = (
            "from pathlib import Path; import threading; "
            "Path('candump-test.log').touch(); threading.Event().wait(30)"
        )
        child = launch([sys.executable, "-c", code], **kwargs)
        children.append(child)
        return child

    error = subprocess.CalledProcessError(7, "sender")
    try:
        with (
            patch.object(subprocess, "Popen", start_capture),
            patch.object(subprocess, "run", side_effect=error),
            pytest.raises(subprocess.CalledProcessError) as caught,
        ):
            verify_vcan._exchange("vcan-test", "capture", "sender")
        assert caught.value is error
        assert children[0].returncode is not None
        assert not directories[0].exists()
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait()
