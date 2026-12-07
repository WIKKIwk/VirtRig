"""Tests for SerialPortTransport (external OS serial port attachment)."""

from __future__ import annotations

import asyncio
import contextlib
import os
import sys

import pytest

from virtrig import DeviceConfig, EngineConfig, SimulationHarness, TransportConfig
from virtrig.transport.framing import DelimiterFramer
from virtrig.transport.serial_port import SerialPortTransport, normalize_windows_com_port


def _open_fd_count() -> int:
    for fd_dir in ("/proc/self/fd", "/dev/fd"):
        if os.path.isdir(fd_dir):
            return len(os.listdir(fd_dir))
    return -1


def test_windows_com_port_normalization_and_option_validation() -> None:
    """COM10+ paths normalize to \\\\.\\COM10 and invalid options fail early."""
    assert normalize_windows_com_port("COM3") == r"\\.\COM3"
    assert normalize_windows_com_port("com20") == r"\\.\COM20"
    assert normalize_windows_com_port(r"\\.\COM21") == r"\\.\COM21"
    assert normalize_windows_com_port("/dev/ttyGS0") == "/dev/ttyGS0"

    framer = DelimiterFramer(b"\r\n")
    with pytest.raises(ValueError, match="port"):
        SerialPortTransport(device_id="s", port="", framer=framer)
    with pytest.raises(ValueError, match="baudrate"):
        SerialPortTransport(device_id="s", port="COM20", framer=framer, baudrate=0)
    with pytest.raises(ValueError, match="parity"):
        SerialPortTransport(device_id="s", port="COM20", framer=framer, parity="X")
    with pytest.raises(ValueError, match="bytesize"):
        SerialPortTransport(device_id="s", port="COM20", framer=framer, bytesize=9)
    with pytest.raises(ValueError, match="stopbits"):
        SerialPortTransport(device_id="s", port="COM20", framer=framer, stopbits=3)


@pytest.mark.skipif(sys.platform == "win32", reason="Uses POSIX PTY pair as external serial port")
async def test_serial_port_transport_attaches_to_external_posix_device_and_preserves_node() -> None:
    """SerialPortTransport attaches to an external OS serial node without unlinking or FD leaks."""
    import pty
    import tty

    master_fd, slave_fd = pty.openpty()
    try:
        tty.setraw(slave_fd)
        slave_path = os.ttyname(slave_fd)

        cfg = EngineConfig(
            devices=[
                DeviceConfig(
                    id="ext-scale",
                    protocol="mt_sics",
                    transport=TransportConfig(
                        type="serial",
                        options={"port": slave_path, "baudrate": 115200},
                    ),
                    protocol_options={"initial_gross_weight": 42.50, "unit": "g", "precision": 2},
                )
            ]
        )

        fds_before = _open_fd_count()
        async with SimulationHarness(cfg) as harness:
            addr, port = harness.get_address("ext-scale")
            assert addr == slave_path
            assert port == 0

            # External peer writes on the opposite end of the OS serial pair (master_fd)
            os.write(master_fd, b"S\r\n")
            await asyncio.sleep(0.05)
            reply = os.read(master_fd, 128)
            assert b"S S" in reply
            assert b"42.50 g\r\n" in reply

            # State change reflected immediately
            harness.set_state("ext-scale", {"gross_weight": 88.25})
            os.write(master_fd, b"S\r\n")
            await asyncio.sleep(0.05)
            reply2 = os.read(master_fd, 128)
            assert b"88.25 g\r\n" in reply2

        # External device node still exists (VirtRig never unlinks external devices) & 0 FD leaks.
        assert await asyncio.to_thread(os.path.exists, slave_path)
        fds_after = _open_fd_count()
        if fds_before >= 0 and fds_after >= 0:
            assert fds_after == fds_before
    finally:
        with contextlib.suppress(OSError):
            os.close(master_fd)
        with contextlib.suppress(OSError):
            os.close(slave_fd)
