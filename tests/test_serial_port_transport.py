"""Tests for SerialPortTransport (external OS serial port attachment)."""

from __future__ import annotations

import asyncio
import contextlib
import os
import sys
from pathlib import Path
from typing import Any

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


async def test_windows_serial_handle_prototype_and_cancel_io_ex_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify 64-bit Win32 CreateFileW failure detection and CancelIoEx -> join -> CloseHandle."""
    import ctypes
    import threading
    from types import SimpleNamespace

    calls: list[str] = []

    class _FakeFunc:
        def __init__(self, name: str, impl: Any) -> None:
            self.name = name
            self.impl = impl
            self.argtypes: Any = None
            self.restype: Any = None

        def __call__(self, *args: Any) -> Any:
            calls.append(self.name)
            return self.impl(*args)

    invalid_handle = ctypes.c_void_p(-1).value
    fake_kernel32 = SimpleNamespace(
        CreateFileW=_FakeFunc("CreateFileW", lambda *a: invalid_handle),
        GetCommState=_FakeFunc("GetCommState", lambda *a: 1),
        SetCommState=_FakeFunc("SetCommState", lambda *a: 1),
        SetCommTimeouts=_FakeFunc("SetCommTimeouts", lambda *a: 1),
        ReadFile=_FakeFunc("ReadFile", lambda *a: 0),
        WriteFile=_FakeFunc("WriteFile", lambda *a: 1),
        CancelIoEx=_FakeFunc("CancelIoEx", lambda *a: 1),
        CloseHandle=_FakeFunc("CloseHandle", lambda *a: 1),
        GetLastError=_FakeFunc("GetLastError", lambda *a: 2),
    )
    fake_windll = SimpleNamespace(kernel32=fake_kernel32)
    monkeypatch.setattr(ctypes, "windll", fake_windll, raising=False)

    framer = DelimiterFramer(b"\r\n")
    transport = SerialPortTransport(device_id="win-s", port="COM20", framer=framer)

    # 1. INVALID_HANDLE_VALUE (64-bit) raises OSError immediately without touching GetCommState
    with pytest.raises(OSError, match="Win32 error=2"):
        transport._start_windows()
    assert fake_kernel32.CreateFileW.restype is ctypes.c_void_p
    assert "GetCommState" not in calls

    # 2. stop() invokes CancelIoEx before joining the reader thread and before CloseHandle
    calls.clear()
    stop_event = threading.Event()
    transport._win_handle = 0x12345678
    transport._win_stop_event = stop_event

    def _fake_reader() -> None:
        stop_event.wait(1.0)
        calls.append("thread_exit")

    thread = threading.Thread(target=_fake_reader)
    thread.start()
    transport._win_thread = thread

    await transport.stop()
    assert transport._win_handle is None
    assert calls.index("CancelIoEx") < calls.index("CloseHandle")
    assert calls.index("thread_exit") < calls.index("CloseHandle")

    # If the setup error and CloseHandle both fail, retain the handle for retry.
    calls.clear()
    fake_kernel32.CreateFileW.impl = lambda *a: 0x12345678
    fake_kernel32.GetCommState.impl = lambda *a: 0
    fake_kernel32.CloseHandle.impl = lambda *a: 0
    with pytest.raises(OSError, match="GetCommState") as error:
        transport._start_windows()
    assert "CloseHandle" in str(error.value.__notes__)
    assert transport._win_handle == 0x12345678
    fake_kernel32.CloseHandle.impl = lambda *a: 1
    await transport.stop()
    assert transport._win_handle is None and calls.count("CloseHandle") == 2


@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows native handles")
async def test_windows_cancel_releases_exclusive_file_handle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Use a private file for actual Windows handle ownership, without a COM driver."""
    import ctypes

    from virtrig.transport.serial_port import _configure_kernel32_prototypes

    windll = getattr(ctypes, "windll", None)
    assert windll is not None
    kernel = windll.kernel32
    _configure_kernel32_prototypes(kernel)
    path = tmp_path / "exclusive.tmp"
    path.write_bytes(b"retained")
    transport = SerialPortTransport(device_id="win-s", port="COM20", framer=DelimiterFramer(b"\n"))

    def acquire() -> None:
        # GENERIC_READ, no sharing, OPEN_EXISTING.
        handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)
        assert handle not in (None, 0, ctypes.c_void_p(-1).value)
        transport._win_handle = int(handle)

    def interrupt() -> None:
        with pytest.raises(PermissionError):
            path.read_bytes()
        raise asyncio.CancelledError

    async def unexpected(_conn: object) -> None:
        raise AssertionError("Session must not run")

    monkeypatch.setattr(transport, "_start_windows", acquire)
    monkeypatch.setattr(transport, "_spawn_session", interrupt)
    try:
        with pytest.raises(asyncio.CancelledError):
            await transport.start(unexpected)
        assert transport._win_handle is None
        assert path.read_bytes() == b"retained"
    finally:
        await transport.stop()
