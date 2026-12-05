"""Audit installed runtime dependency licenses for permissive compatibility."""

from __future__ import annotations

import importlib.metadata
import re
import sys

RUNTIME_DEPENDENCIES = (
    "pydantic",
    "pydantic-core",
    "annotated-types",
    "typing-extensions",
    "PyYAML",
    "pymodbus",
)

ALLOWED_LICENSE_PATTERNS = (
    re.compile(r"\bMIT\b", re.IGNORECASE),
    re.compile(r"Apache[- ]2\.0|Apache Software License", re.IGNORECASE),
    re.compile(r"BSD", re.IGNORECASE),
    re.compile(r"PSF|Python Software Foundation", re.IGNORECASE),
    re.compile(r"\bISC\b", re.IGNORECASE),
)

DISALLOWED_PATTERNS = (
    re.compile(r"\bGPL\b|\bAGPL\b|\bLGPL\b", re.IGNORECASE),
    re.compile(r"Proprietary", re.IGNORECASE),
)


def _extract_license(dist: importlib.metadata.Distribution) -> str:
    meta = dist.metadata
    license_exprs = meta.get_all("License-Expression")
    if license_exprs:
        return str(license_exprs[0])
    classifiers = [value for value in (meta.get_all("Classifier") or []) if "License ::" in value]
    if classifiers:
        return "; ".join(classifiers)
    raw_licenses = meta.get_all("License")
    if raw_licenses and raw_licenses[0]:
        return str(raw_licenses[0]).splitlines()[0].strip()
    return "UNKNOWN"


def main() -> int:
    failures: list[str] = []
    print("Runtime Dependency License Audit:")
    for pkg in RUNTIME_DEPENDENCIES:
        try:
            dist = importlib.metadata.distribution(pkg)
        except importlib.metadata.PackageNotFoundError:
            failures.append(f"  [MISSING] {pkg}")
            continue

        lic = _extract_license(dist)
        is_disallowed = any(p.search(lic) for p in DISALLOWED_PATTERNS)
        is_allowed = any(p.search(lic) for p in ALLOWED_LICENSE_PATTERNS)
        status = "OK" if (is_allowed and not is_disallowed) else "FAIL"
        print(f"  [{status}] {pkg}=={dist.version}: {lic}")
        if status != "OK":
            failures.append(f"{pkg}=={dist.version} has non-approved license: {lic}")

    if failures:
        print("\nAudit FAILED:")
        for item in failures:
            print(f"  - {item}")
        return 1

    print("\nAudit PASSED: all runtime dependencies use approved permissive licenses.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
