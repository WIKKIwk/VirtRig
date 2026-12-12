"""Regression checks for audit coverage and fail-closed behavior without network access."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from scripts._dependency_inventory import Package, inventory
from scripts.audit_licenses import classify
from scripts.audit_security import action_pins, audit_osv


def test_lock_includes_indirect_packages_and_platform_variants() -> None:
    packages = inventory()
    roles = {p.name: p for p in packages}
    assert "core" in roles["pydantic"].direct
    assert "core" in roles["typing-inspection"].scopes
    assert "core" not in roles["typing-inspection"].direct
    assert "dev" in roles["colorama"].scopes  # Windows, also checked on POSIX
    assert roles["pytest"].scopes == {"dev"}
    assert "build" in roles["hatchling"].direct
    assert "docs" in roles["zensical"].direct
    assert roles["pillow"].direct == {"printing", "printing-ipp"}


def test_advisories_are_not_suppressed_or_counted_as_unique_cves() -> None:
    records = [{"id": "GHSA-test"}, {"id": "PYSEC-test"}]
    with (
        patch("scripts.audit_security.inventory", return_value=[Package("pytest", "8.4.2", set())]),
        patch("scripts.audit_security.action_pins", return_value={("actions/checkout", "f" * 40)}),
        patch("subprocess.check_output") as fetch,
    ):
        fetch.return_value = json.dumps({"results": [{"vulns": records}, {}]})
        count, findings = audit_osv()
        assert count == 2
        assert all("pytest==8.4.2" in result for result in findings)
        cases: list[list[dict[str, str]]] = [
            [{}],
            [{"next_page_token": "more"}, {}],
            [{"error": "invalid"}, {}],
        ]
        for incomplete in cases:
            fetch.return_value = json.dumps({"results": incomplete})
            with pytest.raises(ValueError):
                audit_osv()


def test_license_checks_require_complete_declarations_and_expected_scope() -> None:
    pkg = Package("pathspec", "1.1.1", set(), scopes={"build"})
    text = "Mozilla Public License 2.0 (MPL 2.0)"
    assert classify(pkg, text).startswith("NOTICE")
    pkg.scopes.add("core")
    assert classify(pkg, text) == "FAIL"
    assert classify(pkg, "MIT AND Proprietary") == "FAIL"
    assert classify(pkg, "UNKNOWN") == "FAIL"


def test_workflow_pins_and_credentials(tmp_path: Path) -> None:
    path = tmp_path / "workflow.yaml"
    ref = "actions/checkout@" + "a" * 40
    step = "jobs:\n  build:\n    steps:\n      - uses: "
    path.write_text(step + ref + "\n        with:\n          persist-credentials: false\n")
    assert action_pins(tmp_path) == {("actions/checkout", "a" * 40)}
    for invalid in (
        step + ref,
        step + ref + "\n        with:\n          persist-credentials: true\n",
        step + "actions/checkout@v7",
        "jobs:\n  build:\n    uses: example/repo/.github/workflows/action.yml@main",
    ):
        path.write_text(invalid)
        with pytest.raises(ValueError):
            action_pins(tmp_path)
