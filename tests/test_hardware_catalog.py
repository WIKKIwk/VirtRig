"""Tests for Virtual Hardware Provider Catalog v2, 6-state host doctor probes, and CLI commands."""

from __future__ import annotations

import json
import sys

import pytest

from virtrig import diagnose_host_hardware, load_hardware_catalog
from virtrig.cli import main as cli_main


def test_hardware_catalog_schema_v2_and_required_metadata() -> None:
    """Bundled catalog.json validates schema 2.0 and all 14 provider metadata fields."""
    catalog = load_hardware_catalog()
    assert catalog.schema_version == "2.0"
    assert len(catalog.solutions) >= 34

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

    for entry in catalog.solutions:
        assert entry.upstream_implementation
        assert entry.redistribution_restrictions
        assert entry.install_instructions
        assert entry.detection_procedure
        assert entry.independent_test_evidence
        assert entry.last_verified

    tcp = catalog.by_id("virtrig-tcp")
    assert tcp.verification_status == "VERIFIED"
    assert tcp.capability_levels == ["L1"]
    assert set(tcp.platforms) == {"linux", "macos", "windows"}

    pty = catalog.by_id("virtrig-pty")
    assert pty.verification_status == "VERIFIED"
    assert pty.capability_levels == ["L1"]
    assert pty.os_enumeration is False

    cdc = catalog.by_id("linux-usb-cdc-acm-gadget")
    assert cdc.capability_levels == ["L1", "L2", "L3"]

    serialloom = catalog.by_id("win-serialloom")
    assert serialloom.license == "MIT"
    assert serialloom.capability_levels == ["L1", "L2", "L3"]

    com0com = catalog.by_id("win-com0com")
    assert com0com.verification_status == "UNSUPPORTED"
    assert com0com.capability_levels == []

    l3_entries = catalog.filter(capability_level="L3")
    assert any(e.id == "linux-usb-cdc-acm-gadget" for e in l3_entries)
    assert all(e.id != "virtrig-pty" for e in l3_entries)


def test_hardware_doctor_six_state_cross_platform_probes() -> None:
    """Read-only host probes distinguish verified_in_environment, available, installed, etc."""
    report = diagnose_host_hardware()
    by_id = {p.id: p for p in report.providers}
    assert by_id["virtrig-tcp"].status == "verified_in_environment"
    assert by_id["virtrig-tcp"].capability_levels == ["L1"]
    assert "L2_os_hardware_enumeration" in by_id["virtrig-tcp"].unsupported_capabilities

    if sys.platform == "win32":
        assert by_id["virtrig-pty"].status == "unsupported"
        assert "WHQL" in by_id["virtrig-pty"].summary
        assert by_id["virtrig-socketcan"].status == "unsupported"
    else:
        assert by_id["virtrig-pty"].status == "verified_in_environment"
        assert by_id["virtrig-pty"].capability_levels == ["L1"]
        assert "L2_os_serial_enumeration" in by_id["virtrig-pty"].unsupported_capabilities
        assert by_id["virtrig-serial"].status == "available"

    # External CLI tools must never be labeled verified_in_environment merely for existing on PATH.
    for ext_id in ("socat-pty", "ser2net-rfc2217", "linux-can-utils", "tshark-capture"):
        assert by_id[ext_id].status != "verified_in_environment"

    # Simulated platform classification checks (no host side effects)
    win_report = diagnose_host_hardware(sys_platform="win32")
    win_by_id = {p.id: p for p in win_report.providers}
    assert win_report.platform == "windows"
    assert win_by_id["virtrig-pty"].status == "unsupported"
    assert win_by_id["virtrig-socketcan"].status == "unsupported"
    assert win_by_id["win-serialloom"].status in {"documented", "installed"}


def test_cli_hardware_list_doctor_and_show(capsys: pytest.CaptureFixture[str]) -> None:
    """Verifies `virtrig hardware list --level`, `doctor`, and `show` in text and JSON modes."""
    assert cli_main(["hardware", "list", "--category", "serial", "--level", "L3"]) == 0
    out_list = capsys.readouterr().out
    assert "linux-usb-cdc-acm-gadget" in out_list
    assert "win-serialloom" in out_list
    assert "virtrig-pty" not in out_list

    assert cli_main(["hardware", "list", "--platform", "linux", "--json"]) == 0
    parsed_list = json.loads(capsys.readouterr().out)
    assert any(item["id"] == "virtrig-socketcan" for item in parsed_list)

    assert cli_main(["hardware", "doctor", "--json"]) == 0
    parsed_doc = json.loads(capsys.readouterr().out)
    assert parsed_doc["platform"] in {"linux", "macos", "windows"}
    assert any(
        p["id"] == "virtrig-tcp" and p["status"] == "verified_in_environment"
        for p in parsed_doc["providers"]
    )

    assert cli_main(["hardware", "show", "virtrig-pty"]) == 0
    out_show = capsys.readouterr().out
    assert "VirtRig PosixPtyTransport" in out_show
    assert "Apache-2.0" in out_show
    assert "Evidence:" in out_show

    assert cli_main(["hardware", "show", "nonexistent-id"]) == 1
    assert "Unknown hardware solution" in capsys.readouterr().err
