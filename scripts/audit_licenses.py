"""Classify exact locked license declarations, including host-inactive variants."""

from __future__ import annotations

import importlib.metadata
import json
import sys
import urllib.request
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts._dependency_inventory import Package, inventory

# Match the complete declaration. A substring such as "MIT" in an unfamiliar
# dual license or a longer commercial exception is insufficient.
PERMISSIVE = {
    "MIT",
    "MIT License",
    "MIT-CMU",
    "Apache-2.0",
    "Apache Software License",
    "Apache-2.0 OR BSD-2-Clause",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "BSD License",
    "ISC",
    "PSF-2.0",
}


def declaration(package: Package) -> tuple[str, str]:
    try:
        dist = importlib.metadata.distribution(package.name)
    except importlib.metadata.PackageNotFoundError:
        dist = None
    if dist is not None and dist.version == package.version:
        meta = dist.metadata
        expression = (meta.get_all("License-Expression") or [None])[0]
        classifiers = meta.get_all("Classifier") or []
        raw = (meta.get_all("License") or [None])[0]
        source = "installed"
    else:
        # The lock also covers other OSes and Python versions. Match published
        # metadata to a locked artifact without installing code for another host.
        url = f"https://pypi.org/pypi/{package.name}/{package.version}/json"
        with urllib.request.urlopen(url, timeout=15) as response:
            release = json.load(response)
        hashes = {"sha256:" + entry["digests"]["sha256"] for entry in release["urls"]}
        if not hashes.intersection(package.hashes):
            raise ValueError(f"No matching published artifact for {package.label}")
        info = release["info"]
        expression = info.get("license_expression")
        classifiers = info["classifiers"]
        raw = info.get("license")
        source = "PyPI metadata"
    licenses = [item.split(" :: ")[-1] for item in classifiers if item.startswith("License ::")]
    text = expression or " AND ".join(licenses) or raw or "UNKNOWN"
    return str(text).strip(), source


def classify(package: Package, license_text: str) -> str:
    if license_text in PERMISSIVE:
        return "OK"
    if (
        package.name == "pathspec"
        and license_text == "Mozilla Public License 2.0 (MPL 2.0)"
        and package.scopes <= {"dev", "docs", "build"}
    ):
        return "NOTICE: MPL-2.0 tooling only"
    if (
        package.name == "pypdfium2"
        and package.scopes == {"printing-ipp"}
        and license_text == "BSD-3-Clause, Apache-2.0, dependency licenses"
    ):
        return "NOTICE: retain and review PDFium and bundled dependency licenses"
    return "FAIL"


def main() -> int:
    packages = inventory()
    failures = notices = 0
    for pkg in packages:
        text, source = declaration(pkg)
        status = classify(pkg, text)
        print(f"  [{status}] {pkg.label}: {text[:180]} ({source})")
        failures += status == "FAIL"
        notices += status.startswith("NOTICE")
    print(f"License declarations: {len(packages)} checked, {notices} notices, {failures} failures.")
    return int(failures > 0)


if __name__ == "__main__":
    sys.exit(main())
