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
