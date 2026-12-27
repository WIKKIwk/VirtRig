"""Check the battery example without requiring a CAN controller."""

from __future__ import annotations

import asyncio
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from examples.can_ecu import vcan_guard

from virtrig import EngineConfig, FramingConfig, SimulationHarness, TransportConfig
from virtrig.transport.socketcan import (
    CAN_MTU,
    CanFrame,
    decode_can_frame,
    encode_can_frame,
)

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "can_ecu"
PROFILE = EXAMPLE / "battery.yaml"
pytestmark = pytest.mark.skipif(sys.byteorder != "little", reason="Little-endian CAN frame fixture")


async def test_battery_rules_and_fault_over_loopback() -> None:
    """Run the same binary rules and fault on TCP when SocketCAN is unavailable."""
    config = EngineConfig.from_file(PROFILE)
    device = config.devices[0]
    assert device.transport.type == "socketcan"
    assert device.transport.options["interface"] == "vcan0"
    device.transport = TransportConfig(type="tcp", host="127.0.0.1", port=0)
    device.framing = FramingConfig(mode="fixed_length", fixed_length=CAN_MTU)
    request = encode_can_frame(CanFrame(arbitration_id=0x200, data=b"\x01"))
    # Some clients put the DLC in the optional len8_dlc field too.
    with_dlc = request[:7] + b"\x01" + request[8:]
    async with SimulationHarness(config) as harness:
        reader, writer = await asyncio.open_connection(*harness.get_address("battery"))
        try:
            for poll, frame in enumerate((request, with_dlc, with_dlc), start=1):
                writer.write(frame)
                await writer.drain()
                if poll == 2:
                    with pytest.raises(TimeoutError):
                        await asyncio.wait_for(reader.readexactly(CAN_MTU), timeout=0.2)
                    harness.assert_fault_triggered("miss-second-poll", min_times=1)
                    continue
                reply = decode_can_frame(
                    await asyncio.wait_for(reader.readexactly(CAN_MTU), timeout=2.0)
                )
                assert reply.arbitration_id == 0x201
                assert reply.data == bytes.fromhex("00 02 d3 ff 4e")
        finally:
            writer.close()
            await writer.wait_closed()


def test_physical_vcan0_never_opens_bus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An UP physical CAN device can have the expected name, type and flags."""
    physical = tmp_path / "devices/pci/net/vcan0"
    physical.mkdir(parents=True)
    interface = tmp_path / "class/net/vcan0"
    interface.parent.mkdir(parents=True)
    if sys.platform == "linux":
        interface.symlink_to(physical, target_is_directory=True)
    else:
        interface.mkdir()
    (interface / "type").write_text("280\n", encoding="ascii")
    (interface / "flags").write_text("0xc1\n", encoding="ascii")
    monkeypatch.setattr(vcan_guard, "SYSFS", tmp_path)
    can = MagicMock()
    monkeypatch.setitem(sys.modules, "can", can)
    monkeypatch.setitem(sys.modules, "cantools", MagicMock())

    with pytest.raises(pytest.skip.Exception, match="active virtual CAN"):
        require_vcan0()
    with pytest.raises(SystemExit, match="active virtual CAN"):
        runpy.run_module("examples.can_ecu.client", run_name="__main__")
    can.Bus.assert_not_called()
    can.Bus.return_value.__enter__.return_value.send.assert_not_called()


def require_vcan0() -> None:
    if not vcan_guard.active_virtual_vcan0():
        pytest.skip("Cannot verify vcan0 as an active virtual CAN interface in sysfs")


@pytest.mark.skipif(sys.platform != "linux", reason="Linux SocketCAN only")
async def test_battery_dbc_client_on_vcan0() -> None:
    require_vcan0()
    pytest.importorskip("can")
    pytest.importorskip("cantools")

    async with SimulationHarness(PROFILE) as harness:
        result = await asyncio.to_thread(
            subprocess.run,
            [sys.executable, str(EXAMPLE / "client.py")],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        harness.assert_fault_triggered("miss-second-poll", min_times=1)
