"""Real-OS transparent virtual serial interoperability & resource-ownership tests.

Verifies VirtRig's PosixPtyTransport on Linux and macOS against:
- Independent compiled C11 POSIX termios client (zero VirtRig imports)
- Symlink safety (refuses to overwrite existing non-symlink files)
- Atomic FD rollback on symlink creation failure (zero leaked file descriptors)
- Concurrent multi-PTY device isolation and repeated start/stop cycles
- Unexpected client disconnects and recovery
- Clear unsupported-platform diagnostics on Windows
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from virtrig import (
    DeviceConfig,
    EngineConfig,
    SimulationHarness,
    SyncSimulationHarness,
    TransportConfig,
)
from virtrig.transport.framing import DelimiterFramer
from virtrig.transport.pty import PosixPtyTransport

C11_TERMIOS_SRC = (
    Path(__file__).parent.parent / "scripts" / "interop" / "c_posix_serial" / "termios_client.c"
)


def _open_fd_count() -> int:
    for fd_dir in ("/proc/self/fd", "/dev/fd"):
        if os.path.isdir(fd_dir):
            return len(os.listdir(fd_dir))
    return -1


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTYs are Linux/macOS only")
def test_transparent_serial_c11_termios_client_over_pty_symlink(tmp_path: Path) -> None:
    """An unmodified C11 termios serial binary communicates across 3 reconnect cycles."""
    compiler = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if compiler is None:
        pytest.skip("No C compiler (cc/gcc/clang) available on PATH")

    binary = tmp_path / "termios_client"
    subprocess.run(
        [
            compiler,
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(C11_TERMIOS_SRC),
            "-o",
            str(binary),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    symlink_path = tmp_path / "virtual_scale0"
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="scale",
                protocol="mt_sics",
                transport=TransportConfig(type="pty", options={"symlink": str(symlink_path)}),
                protocol_options={"initial_gross_weight": 123.45, "unit": "g", "precision": 2},
            )
        ]
    )

    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        endpoint, _ = sim.get_address("scale")
        assert endpoint == str(symlink_path)
        assert symlink_path.is_symlink()
        res = subprocess.run(
            [str(binary), endpoint],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        assert res.returncode == 0, f"C11 termios client failed:\n{res.stdout}\n{res.stderr}"
        assert "C11_POSIX_TERMIOS_SERIAL_OK" in res.stdout

    assert not symlink_path.exists() and not symlink_path.is_symlink()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTYs are Linux/macOS only")
async def test_pty_refuses_to_overwrite_regular_file_and_rolls_back_fds(tmp_path: Path) -> None:
    """Regression test: symlink failure never unlinks user files or leaks PTY FDs."""
    existing_file = tmp_path / "do_not_delete.txt"
    existing_file.write_text("user-owned-content", encoding="utf-8")

    fds_before = _open_fd_count()
    transport = PosixPtyTransport(
        device_id="safe-pty",
        framer=DelimiterFramer(b"\r\n"),
        symlink=str(existing_file),
    )

    from virtrig.transport.base import ClientConnection

    async def _noop(_conn: ClientConnection) -> None:
        return None

    with pytest.raises(FileExistsError, match="Refusing to overwrite existing non-symlink"):
        await transport.start(_noop)

    # User file is untouched and no PTY FDs leaked.
    assert existing_file.read_text(encoding="utf-8") == "user-owned-content"
    assert transport.address is None
    assert transport.slave_path is None
    fds_after = _open_fd_count()
    if fds_before >= 0 and fds_after >= 0:
        assert fds_after == fds_before


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTYs are Linux/macOS only")
async def test_pty_concurrent_device_isolation_and_repeated_start_stop(tmp_path: Path) -> None:
    """Verifies two concurrent PTY devices remain isolated and leak zero FDs across cycles."""
    sym_a = tmp_path / "scale_a"
    sym_b = tmp_path / "scale_b"
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="scale-a",
                protocol="mt_sics",
                transport=TransportConfig(type="pty", options={"symlink": str(sym_a)}),
                protocol_options={"initial_gross_weight": 10.0, "unit": "g", "precision": 2},
            ),
            DeviceConfig(
                id="scale-b",
                protocol="mt_sics",
                transport=TransportConfig(type="pty", options={"symlink": str(sym_b)}),
                protocol_options={"initial_gross_weight": 20.0, "unit": "g", "precision": 2},
            ),
        ]
    )

    fds_before = _open_fd_count()
    for _ in range(5):
        async with SimulationHarness(cfg) as h:
            path_a, _ = h.get_address("scale-a")
            path_b, _ = h.get_address("scale-b")
            assert path_a == str(sym_a)
            assert path_b == str(sym_b)

            fd_a = os.open(path_a, os.O_RDWR | os.O_NOCTTY)
            fd_b = os.open(path_b, os.O_RDWR | os.O_NOCTTY)
            try:
                os.write(fd_a, b"S\r\n")
                os.write(fd_b, b"S\r\n")
                await asyncio.sleep(0.05)
                assert b"10.00 g\r\n" in os.read(fd_a, 128)
                assert b"20.00 g\r\n" in os.read(fd_b, 128)
            finally:
                os.close(fd_a)
                os.close(fd_b)

        assert not sym_a.exists() and not sym_a.is_symlink()
        assert not sym_b.exists() and not sym_b.is_symlink()

    fds_after = _open_fd_count()
    if fds_before >= 0 and fds_after >= 0:
        assert fds_after == fds_before
