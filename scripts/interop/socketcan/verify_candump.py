"""Qualify the reviewed candump importer on an isolated, pre-created Linux vcan25.

Uses can-utils for acquisition and a separate raw SocketCAN client for replay.
Run only in the disposable namespace prepared by the maintainer workflow.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

from virtrig import DeviceConfig, EngineConfig, SimulationEngine, TransportConfig, recording

INTERFACE = "vcan25"
# Independent Linux ABI fixtures. The high ID bit is EFF, FD flags are FDF and BRS.
FRAMES = (
    ("123#11223344", struct.pack("=IB3x8s", 0x123, 4, bytes.fromhex("11223344"))),
    ("18DAF110#AABB", struct.pack("=IB3x8s", 0x98DAF110, 2, b"\xaa\xbb")),
    (
        "18DA10F1##1" + bytes(range(12)).hex(),
        struct.pack("=IBB2x64s", 0x98DA10F1, 12, 5, bytes(range(12))),
    ),
    ("456##0" + bytes(range(64)).hex(), struct.pack("=IBB2x64s", 0x456, 64, 4, bytes(range(64)))),
)


def capture(directory: Path) -> Path:
    """can-utils 2023.03 opens its log after binding the capture socket."""
    assert not any(directory.glob("candump-*.log"))
    with subprocess.Popen(
        ["candump", "-l", "-n", str(len(FRAMES)), INTERFACE], cwd=directory
    ) as child:
        try:
            deadline = time.monotonic() + 5
            while not any(directory.glob("candump-*.log")):
                if child.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("candump did not open its capture log")
                time.sleep(0.01)
            for spec, _ in FRAMES:
                subprocess.run(["cansend", INTERFACE, spec], check=True, timeout=3)
            assert child.wait(timeout=5) == 0
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    (log,) = directory.glob("candump-*.log")
    return log


def convert(log: Path, trace: Path) -> None:
    importer = getattr(recording, "import_candump_log", None)
    if importer is None:
        raise RuntimeError("Run this qualification against the reviewed importer revision")
    result = importer(
        log,
        trace,
        request_ids={0x123, 0x18DA10F1},
        response_ids={0x18DAF110, 0x456},
        max_input_bytes=1024,
        max_output_bytes=4096,
        max_records=4,
        max_frame_bytes=72,
    )
    assert result.records_written == 4 and trace.stat().st_size <= 4096
    records = [json.loads(line) for line in trace.read_text().splitlines()]
    for (_, expected), row in zip(FRAMES, records, strict=True):
        assert row["schema_version"] == "1.0"
        assert bytes.fromhex(row["hex"]) == expected
    pairs = recording.load_replay_pairs(trace, max_trace_bytes=4096, max_pairs=2)
    assert pairs == [(FRAMES[0][1], FRAMES[1][1]), (FRAMES[2][1], FRAMES[3][1])]
    print(f"IMPORT_OK records=4 pairs=2 bytes={trace.stat().st_size}")


async def cancel_bound_socket(engine: SimulationEngine) -> None:
    """Interrupt after bind and add_reader, before the session task exists."""
    transport = engine.devices.get("replay").transport
    captured: list[socket.socket] = []

    def interrupt() -> None:
        sock = vars(transport)["_sock"]
        assert sock.getsockname()[0] == INTERFACE
        captured.append(sock)
        raise asyncio.CancelledError

    baseline = asyncio.all_tasks()
    with patch.object(transport, "_spawn_session", interrupt):
        for _ in range(25):
            try:
                await engine.start()
            except asyncio.CancelledError:
                assert not engine.is_running and transport.address is None
                assert captured[-1].fileno() == -1
                assert asyncio.all_tasks() == baseline
            else:
                raise AssertionError("SocketCAN startup cancellation was lost")
    print(f"ROLLBACK_OK cancelled={len(captured)} closed={sum(s.fileno() == -1 for s in captured)}")


async def replay(trace: Path) -> None:
    device = DeviceConfig(
        id="replay",
        protocol="replay",
        protocol_options={"trace_path": str(trace), "loop": False, "max_pairs": 2},
        transport=TransportConfig(
            type="socketcan",
            options={"interface": INTERFACE, "can_fd": True},
        ),
    )
    engine = SimulationEngine(EngineConfig(devices=[device]))
    if os.environ.get("VIRTRIG_INTEGRATION") == "true":
        await cancel_bound_socket(engine)
    tasks = asyncio.all_tasks()
    loop = asyncio.get_running_loop()
    with socket.socket(getattr(socket, "AF_CAN", 29), socket.SOCK_RAW, 1) as client:
        client.setsockopt(101, 5, 1)  # SOL_CAN_RAW, CAN_RAW_FD_FRAMES
        client.bind((INTERFACE,))
        client.setblocking(False)
        async with engine:
            for index in (0, 2):
                spec, request = FRAMES[index]
                reply, expected = FRAMES[index + 1]
                await loop.sock_sendall(client, request)
                observed = await asyncio.wait_for(loop.sock_recv(client, 72), timeout=3)
                assert observed == expected, (observed.hex(), expected.hex())
                print(f"REPLAY_OK request={spec} reply={reply} bytes={len(observed)}")
    assert not engine.is_running and asyncio.all_tasks() == tasks


def main() -> None:
    if os.geteuid() == 0 or not __debug__:
        raise RuntimeError("Requires unprivileged Python with assertions enabled")
    links = json.loads(subprocess.check_output(["ip", "-j", "-d", "link", "show"], timeout=3))
    assert {link["ifname"] for link in links} == {"lo", INTERFACE}
    link = next(link for link in links if link["ifname"] == INTERFACE)
    assert link["linkinfo"]["info_kind"] == "vcan" and link["mtu"] == 72
    before = len(os.listdir("/proc/self/fd")), threading.active_count()
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        log = capture(root)
        print(log.read_text(), end="")
        trace = root / "capture.jsonl"
        convert(log, trace)
        asyncio.run(replay(trace))
    assert not root.exists()
    assert not Path(f"/proc/self/task/{os.getpid()}/children").read_text().strip()
    after = len(os.listdir("/proc/self/fd")), threading.active_count()
    assert before == after, (before, after)
    print(f"CLEANUP_OK fds={after[0]} threads={after[1]} children=0 temporary_files=0")


if __name__ == "__main__":
    main()
