import json
import subprocess
import sys
from pathlib import Path

import pytest


def device(kind: str, **options: object) -> dict[str, object]:
    return {"devices": [{"id": "probe", "transport": {"type": kind, "options": options}}]}


def fault(**fields: object) -> dict[str, object]:
    return {"faults": [{"id": "f", "kind": "malformed_payload", **fields}]}


@pytest.mark.parametrize(
    ("payload", "rc", "fragment"),
    [
        (device("serial", port=None), 1, "port"),
        (device("socketcan", interface=None), 1, "interface"),
        (device("serial", port="probe", baudrate=[]), 1, "baudrate"),
        (device("socketcan", interface="vcan0", filters=7), 1, "filters"),
        (
            device("socketcan", interface="vcan0", filters=[{"can_id": None, "can_mask": 1}]),
            1,
            "filters",
        ),
        (
            device("socketcan", interface="vcan0", filters=[{"can_id": 2**32, "can_mask": 1}]),
            1,
            "uint32",
        ),
        (
            device("socketcan", interface="vcan0", filters=[{"can_id": 2**32 - 1, "can_mask": 1}]),
            0,
            "",
        ),
        (fault(malformed_hex="aa"), 1, "malformed_hex"),
        ({"devices": [{"id": "d", "transport": {"optons": {}}}]}, 1, "optons"),
        (fault(probability=-0.01), 1, "probability"),
        (fault(probability=1.01), 1, "probability"),
        (fault(probability=0), 0, ""),
        (fault(probability=1), 0, ""),
        (fault(malformed_payload_hex="A"), 1, "malformed_payload_hex"),
        (fault(malformed_payload_hex="xz"), 1, "malformed_payload_hex"),
    ],
)
def test_profile(tmp_path: Path, payload: dict[str, object], rc: int, fragment: str) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(payload), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "virtrig.cli", "validate", str(profile)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == rc
    assert "Traceback" not in result.stderr
    if rc:
        assert fragment in result.stderr
    else:
        assert "Valid VirtRig config" in result.stdout


@pytest.mark.parametrize("flag", ["--level", "--category"])
def test_hardware(flag: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "virtrig.cli", "hardware", "list", flag, "INVALID"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert flag in result.stderr and "invalid choice" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        (device("serial", port=None), "port"),
        (device("serial", port="   "), "port"),
        (device("serial", port=123), "port"),
        (device("serial", port="COM20", baudrate=[]), "baudrate"),
        (device("serial", port="COM20", baudrate=True), "baudrate"),
        (device("serial", port="COM20", bytesize=None), "bytesize"),
        (device("serial", port="COM20", parity=None), "parity"),
        (device("serial", port="COM20", stopbits=False), "stopbits"),
        (device("socketcan", interface=None), "interface"),
        (device("socketcan", interface="   "), "interface"),
        (device("socketcan", interface="vcan0", can_fd="false"), "can_fd"),
        (device("socketcan", interface="vcan0", allow_physical="true"), "allow_physical"),
        (device("socketcan", interface="vcan0", filters=7), "filters"),
        (device("socketcan", interface="vcan0", filters="abc"), "filters"),
        (
            device("socketcan", interface="vcan0", filters=[{"can_id": None, "can_mask": 1}]),
            "filters",
        ),
        (
            device("socketcan", interface="vcan0", filters=[{"can_id": True, "can_mask": 1}]),
            "filters",
        ),
    ],
)
def test_runtime_sdk_rejects_malformed_transport_options(
    payload: dict[str, object],
    fragment: str,
) -> None:
    """SimulationEngine (SDK/runtime) enforces the same transport option validation as CLI."""
    from virtrig import EngineConfig, SimulationEngine

    cfg = EngineConfig.model_validate(payload)
    with pytest.raises(ValueError, match=fragment):
        SimulationEngine(cfg)


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        (device("serial", port=None), "port"),
        (device("socketcan", interface=None), "interface"),
        (device("serial", port="probe", baudrate=[]), "baudrate"),
        (device("socketcan", interface="vcan0", filters=7), "filters"),
        (
            device("socketcan", interface="vcan0", filters=[{"can_id": None, "can_mask": 1}]),
            "filters",
        ),
    ],
)
def test_cli_run_rejects_malformed_transport_options_without_traceback(
    tmp_path: Path,
    payload: dict[str, object],
    fragment: str,
) -> None:
    """`virtrig run` rejects malformed transport options cleanly with exit code 1."""
    profile = tmp_path / "bad_run.json"
    profile.write_text(json.dumps(payload), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "virtrig.cli", "run", str(profile)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert fragment in result.stderr
