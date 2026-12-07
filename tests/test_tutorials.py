"""Automated end-to-end verification for VirtRig's three practical tutorials."""

from __future__ import annotations

import os
import select
import subprocess
import sys
from pathlib import Path

import pytest
from pymodbus.client import ModbusTcpClient

from virtrig import EngineConfig, FaultRuleConfig, SyncSimulationHarness
from virtrig.transport.socketcan import discover_socketcan_interfaces

REPO_ROOT = Path(__file__).resolve().parent.parent
TUTORIALS_DIR = REPO_ROOT / "examples" / "tutorials"


def test_all_tutorial_profiles_validate() -> None:
    """All three tutorial YAML profiles must pass strict EngineConfig validation on every OS."""
    profiles = [
        TUTORIALS_DIR / "modbus_plc" / "plc_profile.yaml",
        TUTORIALS_DIR / "serial_scale" / "scale_profile.yaml",
        TUTORIALS_DIR / "socketcan_vcan" / "vcan_profile.yaml",
    ]
    for path in profiles:
        cfg = EngineConfig.from_file(path)
        assert len(cfg.devices) == 1


def test_tutorial_1_modbus_plc_and_outage_recovery() -> None:
    """Tutorial 1: Independent pymodbus client + OS-level connection_refused outage recovery."""
    profile = TUTORIALS_DIR / "modbus_plc" / "plc_profile.yaml"
    client_script = TUTORIALS_DIR / "modbus_plc" / "client_check.py"

    with SyncSimulationHarness(profile, ephemeral_ports=True) as sim:
        host, port = sim.get_address("pump-plc")
        res = subprocess.run(
            [sys.executable, str(client_script), host, str(port)],
            check=True,
            text=True,
            capture_output=True,
        )
        assert "INITIAL_REGISTERS=[1200, 45]" in res.stdout
        assert "UPDATED_SETPOINT=1450" in res.stdout
        assert "READ_ONLY_REJECTED=" in res.stdout

        # Failure reproduction: OS-level ECONNREFUSED and same-port recovery
        sim.inject_fault(
            FaultRuleConfig(id="plc-outage", device_id="pump-plc", kind="connection_refused")
        )
        down_client = ModbusTcpClient(host=host, port=port, timeout=0.5, retries=0)
        try:
            assert down_client.connect() is False  # type: ignore[no-untyped-call]
        finally:
            down_client.close()  # type: ignore[no-untyped-call]

        sim.remove_fault("plc-outage")
        up_client = ModbusTcpClient(host=host, port=port, timeout=1.5, retries=0)
        try:
            assert up_client.connect() is True  # type: ignore[no-untyped-call]
            rr = up_client.read_holding_registers(address=0, count=1, device_id=1)
            assert not rr.isError()
            assert rr.registers == [1450]
        finally:
            up_client.close()  # type: ignore[no-untyped-call]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTYs are Linux/macOS only")
def test_tutorial_2_serial_scale_pty_and_overload() -> None:
    """Tutorial 2: Independent POSIX serial client + MT-SICS overload failure reproduction."""
    import termios
    import tty

    profile = TUTORIALS_DIR / "serial_scale" / "scale_profile.yaml"
    client_script = TUTORIALS_DIR / "serial_scale" / "scale_client.py"

    with SyncSimulationHarness(profile, ephemeral_ports=False) as sim:
        pty_path, _ = sim.get_address("bench-scale")
        res = subprocess.run(
            [sys.executable, str(client_script), pty_path],
            check=True,
            text=True,
            capture_output=True,
        )
        assert 'I4=I4 A "VR-SCALE-001"' in res.stdout
        assert "GROSS=S S     12.345 kg" in res.stdout
        assert "TARE=T S     12.345 kg" in res.stdout
        assert "NET=S S      0.000 kg" in res.stdout

        # Failure reproduction: gross weight above max_capacity triggers overload ("S +")
        sim.set_state("bench-scale", {"gross_weight": 60.0})
        fd = os.open(pty_path, os.O_RDWR | os.O_NOCTTY)
        try:
            tty.setraw(fd, termios.TCSANOW)
            os.write(fd, b"S\r\n")
            ready, _, _ = select.select([fd], [], [], 2.0)
            assert ready
            reply = os.read(fd, 64).decode("ascii").strip()
            assert reply == "S +"
        finally:
            os.close(fd)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux SocketCAN (AF_CAN) only")
def test_tutorial_3_socketcan_vcan_and_drop_fault() -> None:
    """Tutorial 3: Independent Linux AF_CAN client over vcan0 + drop_response fault reproduction."""
    ifaces = {info.name: info for info in discover_socketcan_interfaces()}
    if "vcan0" not in ifaces or not ifaces["vcan0"].is_up:
        pytest.skip("Linux vcan0 interface is not provisioned/UP in this environment")

    profile = TUTORIALS_DIR / "socketcan_vcan" / "vcan_profile.yaml"
    client_script = TUTORIALS_DIR / "socketcan_vcan" / "can_client.py"

    with SyncSimulationHarness(profile, ephemeral_ports=False) as sim:
        res = subprocess.run(
            [sys.executable, str(client_script), "vcan0"],
            check=True,
            text=True,
            capture_output=True,
        )
        assert "RX_CAN_ID=0x121 DLC=4 DATA=0A0B0C0D" in res.stdout

        # Failure reproduction: drop_response causes client timeout (exit code 1)
        sim.inject_fault(
            FaultRuleConfig(
                id="drop-can",
                device_id="can-sensor-ecu",
                kind="drop_response",
                max_triggers=1,
            )
        )
        failed = subprocess.run(
            [sys.executable, str(client_script), "vcan0"],
            check=False,
            text=True,
            capture_output=True,
        )
        assert failed.returncode == 1
        assert "Timed out" in failed.stderr

        # Next request succeeds once the one-shot drop rule is exhausted
        recovered = subprocess.run(
            [sys.executable, str(client_script), "vcan0"],
            check=True,
            text=True,
            capture_output=True,
        )
        assert "RX_CAN_ID=0x121 DLC=4 DATA=0A0B0C0D" in recovered.stdout
