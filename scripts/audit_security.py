"""Scan repository files for accidental secrets/private paths and audit dependencies via OSV."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._dependency_inventory import ROOT, inventory

SCAN_ROOTS = (
    "src",
    "tests",
    "examples",
    "scripts",
    "docs",
    ".github",
    "pyproject.toml",
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CHANGELOG.md",
    "STATUS.md",
    "LICENSE",
    "NOTICE",
    "Dockerfile",
)

SECRET_OR_PRIVATE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("macOS user home path", re.compile(r"/Users/[A-Za-z0-9._-]+/")),
    ("Linux user home path", re.compile(r"/home/[A-Za-z0-9._-]+/")),
    ("Windows user home path", re.compile(r"C:\\\\Users\\\\[A-Za-z0-9._-]+")),
    (
        "GitHub personal access token",
        re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    ),
    ("Private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
)


def _iter_files() -> list[Path]:
    files: list[Path] = []
    for rel in SCAN_ROOTS:
        path = ROOT / rel
        if not path.exists():
            continue
        if path.is_file():
            files.append(path)
        else:
            for item in sorted(path.rglob("*")):
                if item.is_file() and "__pycache__" not in item.parts and item.suffix != ".pyc":
                    files.append(item)
    return files


def scan_files() -> list[str]:
    findings: list[str] = []
    self_path = Path(__file__).resolve()
    for file_path in _iter_files():
        if file_path.resolve() == self_path:
            continue
        try:
            text = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pattern in SECRET_OR_PRIVATE_PATTERNS:
                if pattern.search(line):
                    rel = file_path.relative_to(ROOT)
                    findings.append(f"{rel}:{lineno}: matched {label}")
    return findings


def audit_osv() -> tuple[int, list[str]]:
    packages = inventory()
    labels = [pkg.label for pkg in packages]
    queries: list[dict[str, Any]] = [
        {"package": {"name": pkg.name, "ecosystem": "PyPI"}, "version": pkg.version}
        for pkg in packages
    ]
    payload = json.dumps({"queries": queries})
    try:
        raw = subprocess.check_output(
            [
                "curl",
                "-sSf",
                "--retry",
                "2",
                "-X",
                "POST",
                "-H",
                "Content-Type: application/json",
                "-d",
                payload,
                "https://api.osv.dev/v1/querybatch",
            ],
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, [f"OSV query failed: {exc}"]

    results = json.loads(raw)["results"]
    vulns_found: list[str] = []
    for label, result in zip(labels, results, strict=True):
        if "error" in result or result.get("next_page_token"):
            raise ValueError(f"Incomplete OSV response for {label}")
        vulns = result.get("vulns", [])
        print(f"  [OSV] {label}: {len(vulns)} advisory record(s)")
        for vuln in vulns:
            vulns_found.append(f"{label}: {vuln['id']}")
    return len(vulns_found), vulns_found


def main() -> int:
    print("1) Scanning tracked source & docs for private paths and credentials...")
    findings = scan_files()
    if findings:
        for item in findings:
            print(f"  [FAIL] {item}")
        return 1
    print("  [OK] 0 private paths or credentials found.")

    print("\n2) Auditing all locked dependency groups against OSV vulnerability database...")
    vuln_count, details = audit_osv()
    if vuln_count < 0:
        for d in details:
            print(f"  [WARN] {d}")
        return 1
    if vuln_count > 0:
        for d in details:
            print(f"  [FAIL] {d}")
        return 1
    print("  [OK] No advisory matches returned for the queried versions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
