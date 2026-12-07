"""Tests for Virtual Hardware Knowledge Base catalog, host doctor probes, and CLI commands."""

from __future__ import annotations

import json
import sys

import pytest

from virtrig import diagnose_host_hardware, load_hardware_catalog
from virtrig.cli import main as cli_main


def test_hardware_catalog_schema_uniqueness_and_category_coverage() -> None:
    """Bundled catalog.json validates cleanly and covers all documented hardware categories."""
    catalog = load_hardware_catalog()
    assert catalog.schema_version == "1.0"
    assert len(catalog.solutions) >= 25

    ids = [entry.id for entry in catalog.solutions]
    assert len(ids) == len(set(ids)), "Duplicate solution IDs in hardware catalog"

    categories = {entry.category for entry in catalog.solutions}
    assert categories == {
        "serial",
        "usb",
        "network",
        "bluetooth",
        "hid",
        "can",
        "gpio_i2c_spi",
        "industrial",
    }

    tcp = catalog.by_id("virtrig-tcp")
    assert tcp.verification_status == "VERIFIED"
    assert set(tcp.platforms) == {"linux", "macos", "windows"}

    pty = catalog.by_id("virtrig-pty")
    assert pty.verification_status == "VERIFIED"
    assert set(pty.platforms) == {"linux", "macos"}

    com0com = catalog.by_id("win-com0com")
    assert com0com.verification_status == "UNSUPPORTED"


def test_hardware_doctor_cross_platform_probes() -> None:
    """Read-only host hardware probes report accurate status across Linux, macOS, and Windows."""
    report = diagnose_host_hardware()
    by_id = {p.id: p for p in report.providers}
    assert by_id["virtrig-tcp"].status == "ready"
    if sys.platform == "win32":
        assert by_id["virtrig-pty"].status == "unsupported"
        assert "WHQL" in by_id["virtrig-pty"].summary
    else:
        assert by_id["virtrig-pty"].status == "ready"

    # Simulated platform classification checks (no host side effects)
    win_report = diagnose_host_hardware(sys_platform="win32")
    win_by_id = {p.id: p for p in win_report.providers}
    assert win_report.platform == "windows"
    assert win_by_id["virtrig-tcp"].status == "ready"
    assert win_by_id["virtrig-pty"].status == "unsupported"
    assert win_by_id["linux-vcan"].status == "unsupported"


def test_cli_hardware_list_doctor_and_show(capsys: pytest.CaptureFixture[str]) -> None:
    """Verifies `virtrig hardware list`, `doctor`, and `show` in both text and JSON modes."""
    assert cli_main(["hardware", "list", "--category", "serial"]) == 0
    out_list = capsys.readouterr().out
    assert "virtrig-pty" in out_list
    assert "win-com0com" in out_list

    assert cli_main(["hardware", "list", "--platform", "linux", "--json"]) == 0
    parsed_list = json.loads(capsys.readouterr().out)
    assert any(item["id"] == "linux-vcan" for item in parsed_list)

    assert cli_main(["hardware", "doctor", "--json"]) == 0
    parsed_doc = json.loads(capsys.readouterr().out)
    assert parsed_doc["platform"] in {"linux", "macos", "windows"}
    assert any(p["id"] == "virtrig-tcp" and p["status"] == "ready" for p in parsed_doc["providers"])

    assert cli_main(["hardware", "show", "virtrig-pty"]) == 0
    out_show = capsys.readouterr().out
    assert "VirtRig PosixPtyTransport" in out_show
    assert "Apache-2.0" in out_show

    assert cli_main(["hardware", "show", "nonexistent-id"]) == 1
    assert "Unknown hardware solution" in capsys.readouterr().err
