"""CLI execution tests and resource cleanup / lifecycle rollback regression tests."""

from __future__ import annotations

import asyncio
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from virtrig.cli import main as cli_main
from virtrig.config import EngineConfig
from virtrig.devices import build_generic_tcp_device_config
from virtrig.engine import SimulationEngine

EXAMPLE_PROFILE = Path(__file__).parent.parent / "examples" / "failure_recovery" / "profile.yaml"


def test_cli_validate_valid_and_invalid(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    rc = cli_main(["validate", str(EXAMPLE_PROFILE)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Valid VirtRig config" in out
    assert "temp-controller" in out

    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text("devices:\n  - id: ''\n", encoding="utf-8")
    rc_bad = cli_main(["validate", str(bad_file)])
    err = capsys.readouterr().err
    assert rc_bad == 1
    assert "Validation failed" in err


def test_cli_plugins_json_output(capsys: pytest.CaptureFixture[str]) -> None:
    rc = cli_main(["plugins", "--json"])
    assert rc == 0
    parsed = json.loads(capsys.readouterr().out)
    assert "generic_tcp" in parsed["protocols"]
    assert "tcp" in parsed["transports"]
    assert set(parsed["framers"]) >= {"delimiter", "length_prefix", "fixed_length", "raw"}


def test_cli_scenario_and_run_duration(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Copy example profile with ephemeral port so parallel runs never conflict.
    text = EXAMPLE_PROFILE.read_text(encoding="utf-8").replace("port: 9100", "port: 0")
    ephemeral_profile = tmp_path / "ephemeral.yaml"
    ephemeral_profile.write_text(text, encoding="utf-8")

    rc_scen = cli_main(["scenario", str(ephemeral_profile), "--name", "outage_and_recovery"])
    out_scen = capsys.readouterr().out
    assert rc_scen == 0
    assert "SCENARIO COMPLETED name=outage_and_recovery" in out_scen

    rc_run = cli_main(["run", str(ephemeral_profile), "--duration", "0.05"])
    out_run = capsys.readouterr().out
    assert rc_run == 0
    assert "READY temp-controller -> 127.0.0.1:" in out_run


def test_cli_subprocess_entrypoint() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "virtrig.cli", "plugins", "--json"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert "generic_tcp" in data["protocols"]


def test_cli_version_and_init_templates(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """PyPI 0.3.0rc1 acceptance regression: --version and standalone 'virtrig init' work."""
    proc = subprocess.run(
        [sys.executable, "-m", "virtrig.cli", "--version"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert proc.returncode == 0
    assert "virtrig " in proc.stdout

    for proto in ("generic_tcp", "modbus_tcp", "mt_sics"):
        out_file = tmp_path / f"{proto}.yaml"
        assert cli_main(["init", proto, "-o", str(out_file)]) == 0
        assert out_file.exists()
        cfg = EngineConfig.from_file(out_file)
        assert cfg.devices[0].protocol == proto

    # Refuses to overwrite without --force; succeeds with --force
    existing = tmp_path / "generic_tcp.yaml"
    assert cli_main(["init", "generic_tcp", "-o", str(existing)]) == 1
    assert "Refusing to overwrite" in capsys.readouterr().err
    assert cli_main(["init", "generic_tcp", "-o", str(existing), "--force"]) == 0


async def test_resource_cleanup_with_active_clients_and_port_release() -> None:
    """Stopping engine closes active client connections, releases port, and leaks zero tasks."""
    cfg = EngineConfig(
        devices=[
            build_generic_tcp_device_config(
                "cleanup-dev",
                rules=[{"match": "PING", "response": "PONG"}],
            )
        ]
    )
    tasks_before = len(asyncio.all_tasks())

    engine = SimulationEngine(cfg)
    addresses = await engine.start()
    host, port = addresses["cleanup-dev"].as_tuple()

    r1, w1 = await asyncio.open_connection(host, port)
    r2, w2 = await asyncio.open_connection(host, port)
    w1.write(b"PING\n")
    await w1.drain()
    assert await r1.readline() == b"PONG\n"
    assert engine.devices.get("cleanup-dev").transport.active_connection_count == 2

    await engine.stop()

    assert engine.is_running is False
    assert engine.devices.get("cleanup-dev").address is None
    assert engine.devices.get("cleanup-dev").transport.active_connection_count == 0

    # Active clients observe EOF after server shutdown.
    assert await r1.readline() == b""
    assert await r2.readline() == b""
    w1.close()
    w2.close()
    await w1.wait_closed()
    await w2.wait_closed()

    # Let event loop finish any closing callbacks.
    await asyncio.sleep(0.02)
    assert len(asyncio.all_tasks()) <= tasks_before

    # Verify port is no longer listening (connection refused).
    with pytest.raises(OSError):
        await asyncio.open_connection(host, port)


async def test_lifecycle_rollback_when_second_device_fails_to_bind() -> None:
    """Regression test: if device 2 fails to bind, device 1 is stopped and cleaned up."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        occupied_port = blocker.getsockname()[1]

        cfg = EngineConfig(
            devices=[
                build_generic_tcp_device_config("dev-ok", port=0),
                build_generic_tcp_device_config("dev-conflict", port=occupied_port),
            ]
        )
        engine = SimulationEngine(cfg)
        with pytest.raises(OSError):
            await engine.start()

        assert engine.devices.get("dev-ok").is_running is False
        assert engine.devices.get("dev-ok").address is None
