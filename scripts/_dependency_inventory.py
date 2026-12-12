"""Trace every locked Python package to its owning roots, including marker variants."""

from __future__ import annotations

import re
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Package:
    name: str
    version: str
    hashes: set[str]
    direct: set[str] = field(default_factory=set)
    scopes: set[str] = field(default_factory=set)

    @property
    def label(self) -> str:
        roles = ", ".join(
            scope + (" direct" if scope in self.direct else " transitive")
            for scope in sorted(self.scopes)
        )
        return f"{self.name}=={self.version} [{roles}]"


def inventory(root: Path = ROOT) -> list[Package]:
    """Use the universal lock, including packages missing from this host's environment."""
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    if project["build-system"]["requires"] != project["dependency-groups"]["build"]:
        raise ValueError("The build group must mirror build-system.requires")
    entries = lock["package"]
    app = next(entry for entry in entries if entry["name"] == project["project"]["name"])
    groups = {
        "core": app["dependencies"],
        **app["optional-dependencies"],
        **app["dev-dependencies"],
    }
    packages: dict[tuple[str, str], Package] = {}
    by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entry in entries:
        if entry is app:
            continue
        name, version = entry["name"], entry["version"]
        if (
            entry["source"] != {"registry": "https://pypi.org/simple"}
            or not re.fullmatch(r"[a-z0-9-]+", name)
            or not re.fullmatch(r"[A-Za-z0-9.+!-]+", version)
        ):
            raise ValueError(f"Review non-PyPI source or unexpected identifier for {name}")
        artifacts = list(entry.get("wheels", []))
        if "sdist" in entry:
            artifacts.append(entry["sdist"])
        hashes = {artifact["hash"] for artifact in artifacts}
        if not hashes or any(not re.fullmatch("sha256:[0-9a-f]{64}", h) for h in hashes):
            raise ValueError(f"Incomplete artifact hashes for {name}=={version}")
        packages[name, version] = Package(name, version, hashes)
        by_name[name].append(entry)

    def visit(ref: dict[str, Any], scope: str, *, direct: bool = False) -> None:
        candidates = by_name[ref["name"]]
        matches = [p for p in candidates if "version" not in ref or ref["version"] == p["version"]]
        if not matches:
            raise ValueError(f"Unresolved lock dependency {ref['name']} in {scope}")
        for entry in matches:
            package = packages[entry["name"], entry["version"]]
            if direct:
                package.direct.add(scope)
            if scope in package.scopes:
                continue
            package.scopes.add(scope)
            for dependency in entry.get("dependencies", []):
                visit(dependency, scope)

    for scope, roots in groups.items():
        for ref in roots:
            visit(ref, scope, direct=True)
    if unowned := [p.label for p in packages.values() if not p.scopes]:
        raise ValueError(f"Unclassified locked packages: {unowned}")
    backend = {f"{p.name}=={p.version}" for p in packages.values() if "build" in p.scopes}
    if backend != set(project["tool"]["uv"]["build-constraint-dependencies"]):
        raise ValueError("Isolated build constraints must pin the complete locked build group")
    return list(packages.values())
