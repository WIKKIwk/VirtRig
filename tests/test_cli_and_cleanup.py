"""CLI execution tests and resource cleanup / lifecycle rollback regression tests."""

from __future__ import annotations

import asyncio
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.framer import FramerType

from virtrig import SimulationHarness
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

    for proto in ("generic_tcp", "modbus_tcp", "modbus_rtu", "mt_sics"):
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


async def test_cli_init_modbus_rtu_read_typed_register(tmp_path: Path) -> None:
    profile = tmp_path / "rtu_plc.yaml"
    assert cli_main(["init", "modbus_rtu", "-o", str(profile)]) == 0
    assert cli_main(["validate", str(profile)]) == 0

    cfg = EngineConfig.from_file(profile)
    plc = cfg.devices[0]
    assert plc.transport.type == "tcp"
    assert plc.transport.host == "127.0.0.1"
    plc.transport.port = 0  # Use an ephemeral port for parallel test runs.

    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address(plc.id)
        client = AsyncModbusTcpClient(host=host, port=port, framer=FramerType.RTU, timeout=2.0)
        try:
            assert await client.connect()
            response = await client.read_holding_registers(10, count=2, device_id=1)
            assert not response.isError()
            temperature = client.convert_from_registers(
                response.registers, client.DATATYPE.FLOAT32, word_order="little"
            )
            assert temperature == pytest.approx(23.4)
        finally:
            client.close()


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


def test_cli_validate_deep_checks_and_pty_formatting(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Regression tests: validate catches YAML syntax errors, typos, and bad protocol_options."""
    # 1. Malformed YAML syntax -> clean Validation failed (no raw traceback)
    bad_yaml = tmp_path / "bad_yaml.yaml"
    bad_yaml.write_text("devices:\n  - id: [unclosed\n", encoding="utf-8")
    assert cli_main(["validate", str(bad_yaml)]) == 1
    assert "Validation failed" in capsys.readouterr().err

    # 2. Unknown protocol typo
    bad_proto = tmp_path / "bad_proto.yaml"
    bad_proto.write_text("devices:\n  - id: plc\n    protocol: modbus\n", encoding="utf-8")
    assert cli_main(["validate", str(bad_proto)]) == 1
    err_proto = capsys.readouterr().err
    assert "Unknown protocol 'modbus'" in err_proto

    # 3. Unknown transport typo & missing required option on 'serial' transport
    bad_transport = tmp_path / "bad_transport.yaml"
    bad_transport.write_text(
        "devices:\n  - id: ser\n    protocol: modbus_rtu\n    transport:\n      type: rs485_typo\n",
        encoding="utf-8",
    )
    assert cli_main(["validate", str(bad_transport)]) == 1
    assert "Unknown transport 'rs485_typo'" in capsys.readouterr().err

    bad_serial = tmp_path / "bad_serial.yaml"
    bad_serial.write_text(
        "devices:\n  - id: ser\n    protocol: modbus_rtu\n    transport:\n      type: serial\n",
        encoding="utf-8",
    )
    assert cli_main(["validate", str(bad_serial)]) == 1
    assert "explicit transport option 'port'" in capsys.readouterr().err

    # 4. Invalid protocol_options (mt_sics precision > 6 & generic_tcp bad greeting_hex/regex)
    bad_opts = tmp_path / "bad_opts.yaml"
    bad_opts.write_text(
        "devices:\n  - id: s\n    protocol: mt_sics\n    protocol_options:\n      precision: 99\n",
        encoding="utf-8",
    )
    assert cli_main(["validate", str(bad_opts)]) == 1
    assert "Validation failed" in capsys.readouterr().err

    bad_greet = tmp_path / "bad_greet.yaml"
    bad_greet.write_text(
        "devices:\n  - id: g\n    protocol: generic_tcp\n"
        "    protocol_options:\n      greeting_hex: 'ZZZZ'\n",
        encoding="utf-8",
    )
    assert cli_main(["validate", str(bad_greet)]) == 1
    assert "greeting_hex" in capsys.readouterr().err

    # 5. Unknown extra YAML key typo (extra='forbid')
    typo_key = tmp_path / "typo_key.yaml"
    typo_key.write_text(
        "devices:\n  - id: plc\n    protocol: modbus_tcp\n"
        "    protocol_config:\n      unit_ids: [1]\n",
        encoding="utf-8",
    )
    assert cli_main(["validate", str(typo_key)]) == 1
    assert "Extra inputs are not permitted" in capsys.readouterr().err

    # 6. PTY transport formatting does not print fake TCP host:port
    pty_cfg = tmp_path / "pty.yaml"
    pty_cfg.write_text(
        "devices:\n  - id: ser\n    protocol: modbus_rtu\n    transport:\n      type: pty\n",
        encoding="utf-8",
    )
    assert cli_main(["validate", str(pty_cfg)]) == 0
    out_pty = capsys.readouterr().out
    assert "transport=pty (auto)" in out_pty
    assert "pty://127.0.0.1:0" not in out_pty


def test_cli_ready_flushes_immediately_and_handles_errors_cleanly(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Regression tests: piped READY flushes immediately; bad --redact and scenario fail cleanly."""
    profile = tmp_path / "sensor.yaml"
    assert cli_main(["init", "generic_tcp", "-o", str(profile)]) == 0
    capsys.readouterr()
    profile.write_text(
        profile.read_text(encoding="utf-8").replace("port: 9100", "port: 0"),
        encoding="utf-8",
    )

    # 1. Piped subprocess receives READY line well before --duration expires
    import time

    proc = subprocess.Popen(
        [sys.executable, "-m", "virtrig.cli", "run", str(profile), "--duration", "4.0"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        t0 = time.monotonic()
        line = proc.stdout.readline()
        elapsed = time.monotonic() - t0
        assert line.startswith("READY temp-sensor -> 127.0.0.1:")
        assert elapsed < 3.0, f"READY line was buffered until exit ({elapsed:.2f}s)"
    finally:
        proc.terminate()
        proc.wait(timeout=5)

    # 2. Invalid --redact regex fails cleanly without unhandled re.error traceback
    rc_redact = cli_main(
        [
            "run",
            str(profile),
            "--duration",
            "0.1",
            "--record",
            str(tmp_path / "rec.jsonl"),
            "--redact",
            "[unclosed",
        ]
    )
    assert rc_redact == 1
    assert "Invalid redaction regex" in capsys.readouterr().err

    # 3. Negative --duration fails cleanly
    assert cli_main(["run", str(profile), "--duration", "-1"]) == 1
    assert "--duration must be >= 0" in capsys.readouterr().err

    # 4. Failing scenario assertion prints clean message instead of raw traceback
    fail_scen = tmp_path / "fail_scen.yaml"
    fail_scen.write_text(
        "devices:\n"
        "  - id: dev1\n"
        "    protocol: generic_tcp\n"
        "    transport:\n"
        "      type: tcp\n"
        "      host: 127.0.0.1\n"
        "      port: 0\n"
        "    initial_state:\n"
        "      val: 1\n"
        "scenarios:\n"
        "  - name: fail_check\n"
        "    assertions:\n"
        "      - kind: state\n"
        "        device_id: dev1\n"
        "        expected_state:\n"
        "          val: 999\n",
        encoding="utf-8",
    )
    rc_fail = cli_main(["scenario", str(fail_scen), "--name", "fail_check"])
    assert rc_fail == 1
    assert "Scenario assertion failed:" in capsys.readouterr().err
