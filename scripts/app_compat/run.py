#!/usr/bin/env python3
"""Reproducible CLI runner for VirtRig v0.6.0 third-party application compatibility suites.

Usage:
    python3 scripts/app_compat/run.py nodered
    python3 scripts/app_compat/run.py homeassistant
    python3 scripts/app_compat/run.py fuxa
    python3 scripts/app_compat/run.py telegraf
    python3 scripts/app_compat/run.py prometheus_modbus
    python3 scripts/app_compat/run.py all --repeats 3 --artifacts-dir /tmp/virtrig-compat

Design:
    - Uses ONLY Python standard library + standard external package managers (``uv``, ``npm``).
    - Provisions an isolated virtual environment with the published PyPI ``virtrig==0.6.0``
      package (never installing the local working tree) plus isolated, version-pinned
      environments for each unmodified third-party application.
    - Executes standard ``pytest`` suites with bounded timeouts, readiness/state polling,
      reliable process teardown, and optional sanitized log + JSON summary artifacts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPAT_DIR = Path(__file__).resolve().parent
EXPECTED_VIRTRIG_VERSION = "0.6.0"
PYTEST_REQUIREMENT = "pytest>=9.0.3,<10"
SUITES: tuple[str, ...] = ("nodered", "homeassistant", "fuxa", "telegraf", "prometheus_modbus")

SUITE_TEST_FILES: dict[str, Path] = {
    "nodered": COMPAT_DIR / "nodered" / "test_nodered.py",
    "homeassistant": COMPAT_DIR / "homeassistant" / "test_homeassistant.py",
    "fuxa": COMPAT_DIR / "fuxa" / "test_fuxa.py",
    "telegraf": COMPAT_DIR / "telegraf" / "test_telegraf.py",
    "prometheus_modbus": COMPAT_DIR / "prometheus_modbus" / "test_prometheus_modbus.py",
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _run_checked(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    timeout: float = 300.0,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed (rc={proc.returncode}): {' '.join(cmd)}\n"
            f"--- stdout ---\n{proc.stdout[-2000:]}\n"
            f"--- stderr ---\n{proc.stderr[-2000:]}"
        )
    return proc


def _require_tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"Required tool {name!r} not found on PATH.")
    return found


def _is_provisioned(env_dir: Path, expected_fingerprint: str) -> bool:
    marker = env_dir / ".provisioned.json"
    if not marker.is_file():
        return False
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        return bool(data.get("fingerprint") == expected_fingerprint)
    except Exception:
        return False


def _write_marker(env_dir: Path, fingerprint: str, metadata: dict[str, Any]) -> None:
    (env_dir / ".provisioned.json").write_text(
        json.dumps({"fingerprint": fingerprint, **metadata}, indent=2),
        encoding="utf-8",
    )


def provision_virtrig(
    cache_root: Path,
    *,
    reprovision: bool,
    virtrig_wheel: Path | None = None,
) -> tuple[Path, str]:
    """Provision an isolated Python 3.12 venv with published ``virtrig==0.6.0`` or a local wheel."""
    _require_tool("uv")
    if virtrig_wheel is not None:
        wheel_path = virtrig_wheel.resolve()
        if not wheel_path.is_file():
            raise FileNotFoundError(f"Wheel file not found: {wheel_path}")
        wheel_sha = _sha256_file(wheel_path)
        venv_dir = cache_root / f"virtrig-wheel-{wheel_sha[:12]}-venv"
        py_bin = venv_dir / "bin" / "python"
        fingerprint = f"wheel:{wheel_sha}|{PYTEST_REQUIREMENT}|py3.12"
        install_spec = str(wheel_path)
        expected_ver: str | None = None
    else:
        venv_dir = cache_root / f"virtrig-{EXPECTED_VIRTRIG_VERSION}-venv"
        py_bin = venv_dir / "bin" / "python"
        fingerprint = f"virtrig=={EXPECTED_VIRTRIG_VERSION}|{PYTEST_REQUIREMENT}|py3.12"
        install_spec = f"virtrig=={EXPECTED_VIRTRIG_VERSION}"
        expected_ver = EXPECTED_VIRTRIG_VERSION

    if reprovision and venv_dir.exists():
        shutil.rmtree(venv_dir)

    if not (_is_provisioned(venv_dir, fingerprint) and py_bin.exists()):
        print(f"[provision] Creating isolated VirtRig environment ({install_spec})...")
        _run_checked(["uv", "venv", "--clear", str(venv_dir), "--python", "3.12"])
        _run_checked(
            [
                "uv",
                "pip",
                "install",
                "--python",
                str(py_bin),
                install_spec,
                PYTEST_REQUIREMENT,
            ]
        )
        ver_out = _run_checked(
            [
                str(py_bin),
                "-c",
                "import importlib.metadata, virtrig; "
                "print(importlib.metadata.version('virtrig'), virtrig.__file__)",
            ]
        ).stdout.strip()
        installed_ver = ver_out.split(" ", 1)[0]
        if expected_ver is not None and installed_ver != expected_ver:
            raise RuntimeError(f"Unexpected virtrig version output: {ver_out!r}")
        _write_marker(venv_dir, fingerprint, {"virtrig_version": installed_ver})
    else:
        marker = json.loads((venv_dir / ".provisioned.json").read_text(encoding="utf-8"))
        installed_ver = str(marker.get("virtrig_version", EXPECTED_VIRTRIG_VERSION))
    return venv_dir, installed_ver


def provision_nodered(cache_root: Path, *, reprovision: bool) -> Path:
    """Provision isolated, version-pinned Node-RED 5.0.10 environment."""
    _require_tool("node")
    _require_tool("npm")
    pkg_src = COMPAT_DIR / "nodered" / "package.json"
    fingerprint = _sha256_file(pkg_src)
    env_dir = cache_root / "nodered-5.0.10"
    nr_bin = env_dir / "node_modules" / ".bin" / "node-red"

    if reprovision and env_dir.exists():
        shutil.rmtree(env_dir)

    if not (_is_provisioned(env_dir, fingerprint) and nr_bin.exists()):
        print("[provision] Installing Node-RED 5.0.10 + modbus@5.62.1 + serialport@2.1.1...")
        env_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pkg_src, env_dir / "package.json")
        _run_checked(["npm", "install", "--no-audit", "--no-fund"], cwd=env_dir, timeout=300.0)
        versions = _run_checked(
            [
                "node",
                "-p",
                "JSON.stringify({"
                "node_red: require('./node_modules/node-red/package.json').version,"
                "modbus: require('./node_modules/node-red-contrib-modbus/package.json').version,"
                "serialport: require("
                "'./node_modules/node-red-node-serialport/package.json'"
                ").version"
                "})",
            ],
            cwd=env_dir,
        ).stdout.strip()
        _write_marker(env_dir, fingerprint, {"versions": json.loads(versions)})
    return env_dir


def provision_homeassistant(cache_root: Path, *, reprovision: bool) -> Path:
    """Provision isolated Python 3.14 Home Assistant Core 2026.12.1 environment."""
    _require_tool("uv")
    req_file = COMPAT_DIR / "homeassistant" / "requirements.txt"
    fingerprint = _sha256_file(req_file)
    venv_dir = cache_root / "ha-2026.12.1-venv"
    py_bin = venv_dir / "bin" / "python"

    if reprovision and venv_dir.exists():
        shutil.rmtree(venv_dir)

    if not (_is_provisioned(venv_dir, fingerprint) and py_bin.exists()):
        print("[provision] Installing Home Assistant Core 2026.12.1 (Python 3.14)...")
        _run_checked(["uv", "venv", "--clear", str(venv_dir), "--python", "3.14"])
        _run_checked(
            ["uv", "pip", "install", "--python", str(py_bin), "-r", str(req_file)],
            timeout=300.0,
        )
        ver_json = _run_checked(
            [
                str(py_bin),
                "-c",
                "import json, importlib.metadata as m; print(json.dumps({"
                "'homeassistant': m.version('homeassistant'),"
                "'pymodbus': m.version('pymodbus'),"
                "'tmodbus': m.version('tmodbus'),"
                "'modbus_connection': m.version('modbus-connection')"
                "}))",
            ]
        ).stdout.strip()
        _write_marker(venv_dir, fingerprint, {"versions": json.loads(ver_json)})
    return venv_dir


def provision_fuxa(cache_root: Path, *, reprovision: bool) -> Path:
    """Provision isolated, SHA-256-verified FUXA v1.3.6-3098 + modbus-serial@8.0.19."""
    _require_tool("node")
    _require_tool("npm")
    _require_tool("curl")
    _require_tool("tar")
    manifest_path = COMPAT_DIR / "fuxa" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    fingerprint = _sha256_file(manifest_path)
    env_dir = cache_root / "fuxa-v1.3.6"
    srv_dir = env_dir / "server"

    if reprovision and env_dir.exists():
        shutil.rmtree(env_dir)

    if not (
        _is_provisioned(env_dir, fingerprint)
        and (srv_dir / "main.js").exists()
        and (srv_dir / "node_modules" / "modbus-serial").exists()
    ):
        print(
            f"[provision] Downloading & verifying FUXA {manifest['tag']} "
            f"({manifest['commit'][:10]})..."
        )
        if env_dir.exists():
            shutil.rmtree(env_dir)
        env_dir.mkdir(parents=True, exist_ok=True)
        tarball = env_dir / "fuxa.tar.gz"
        _run_checked(["curl", "-fsSL", manifest["tarball_url"], "-o", str(tarball)], timeout=180.0)
        actual_sha = _sha256_file(tarball)
        if actual_sha != manifest["tarball_sha256"]:
            raise RuntimeError(
                f"FUXA tarball SHA-256 mismatch: expected {manifest['tarball_sha256']}, "
                f"got {actual_sha}"
            )
        _run_checked(["tar", "-xzf", str(tarball), "--strip-components=1"], cwd=env_dir)
        tarball.unlink(missing_ok=True)

        print("[provision] Installing FUXA server dependencies + modbus-serial@8.0.19...")
        _run_checked(
            ["npm", "install", "--omit=dev", "--no-audit", "--no-fund"],
            cwd=srv_dir,
            timeout=300.0,
        )
        driver_spec = f"{manifest['modbus_driver_package']}@{manifest['modbus_driver_version']}"
        _run_checked(
            ["npm", "install", "--no-save", "--no-audit", "--no-fund", driver_spec],
            cwd=srv_dir,
            timeout=180.0,
        )
        versions = _run_checked(
            [
                "node",
                "-p",
                "JSON.stringify({"
                "fuxa: require('./package.json').version,"
                "modbus_serial: require('./node_modules/modbus-serial/package.json').version"
                "})",
            ],
            cwd=srv_dir,
        ).stdout.strip()
        _write_marker(env_dir, fingerprint, {"versions": json.loads(versions)})
    return env_dir


def _telegraf_platform_key() -> str:
    os_name = (
        "darwin"
        if sys.platform == "darwin"
        else "linux"
        if sys.platform.startswith("linux")
        else sys.platform
    )
    machine = platform.machine().lower()
    arch = (
        "arm64"
        if machine in ("arm64", "aarch64")
        else "amd64"
        if machine in ("x86_64", "amd64")
        else machine
    )
    return f"{os_name}_{arch}"


def provision_telegraf(cache_root: Path, *, reprovision: bool) -> Path:
    """Provision isolated, SHA-256-verified official InfluxData Telegraf v1.41.0 binary."""
    _require_tool("curl")
    _require_tool("tar")
    manifest_path = COMPAT_DIR / "telegraf" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    plat_key = _telegraf_platform_key()
    plat_spec = manifest["platforms"].get(plat_key)
    if not isinstance(plat_spec, dict):
        supported = ", ".join(sorted(manifest["platforms"]))
        raise RuntimeError(
            f"Unsupported platform {plat_key!r} for Telegraf manifest (supported: {supported})."
        )
    version = str(manifest["version"])
    fingerprint = f"{_sha256_file(manifest_path)}|{plat_key}"
    env_dir = cache_root / f"telegraf-{version}"
    bin_path = env_dir / "telegraf"

    if reprovision and env_dir.exists():
        shutil.rmtree(env_dir)

    if not (_is_provisioned(env_dir, fingerprint) and bin_path.is_file()):
        print(f"[provision] Downloading & verifying Telegraf v{version} ({plat_key})...")
        if env_dir.exists():
            shutil.rmtree(env_dir)
        env_dir.mkdir(parents=True, exist_ok=True)
        tarball = env_dir / f"telegraf-{version}_{plat_key}.tar.gz"
        _run_checked(["curl", "-fsSL", str(plat_spec["url"]), "-o", str(tarball)], timeout=180.0)
        actual_sha = _sha256_file(tarball)
        expected_sha = str(plat_spec["sha256"])
        if actual_sha != expected_sha:
            raise RuntimeError(
                f"Telegraf tarball SHA-256 mismatch: expected {expected_sha}, got {actual_sha}"
            )
        extract_dir = env_dir / "_extract"
        extract_dir.mkdir(parents=True, exist_ok=True)
        _run_checked(["tar", "-xzf", str(tarball), "-C", str(extract_dir)])
        tarball.unlink(missing_ok=True)
        candidates = [
            p for p in extract_dir.rglob("telegraf") if p.is_file() and os.access(p, os.X_OK)
        ]
        if not candidates:
            raise RuntimeError(f"Could not locate executable 'telegraf' binary in {extract_dir}")
        shutil.move(str(candidates[0]), str(bin_path))
        bin_path.chmod(0o755)
        shutil.rmtree(extract_dir, ignore_errors=True)
        ver_out = _run_checked([str(bin_path), "--version"]).stdout.strip()
        _write_marker(
            env_dir,
            fingerprint,
            {"version": version, "platform": plat_key, "version_output": ver_out},
        )
    return env_dir


def provision_prometheus_modbus(cache_root: Path, *, reprovision: bool) -> Path:
    """Provision isolated, SHA-256-verified official RichiH/modbus_exporter v0.5.0 binary."""
    _require_tool("curl")
    _require_tool("tar")
    manifest_path = COMPAT_DIR / "prometheus_modbus" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    plat_key = _telegraf_platform_key()
    plat_spec = manifest["platforms"].get(plat_key)
    if not isinstance(plat_spec, dict):
        supported = ", ".join(sorted(manifest["platforms"]))
        raise RuntimeError(
            f"Unsupported platform {plat_key!r} for Prometheus modbus_exporter "
            f"(supported: {supported})."
        )
    version = str(manifest["version"])
    fingerprint = f"{_sha256_file(manifest_path)}|{plat_key}"
    env_dir = cache_root / f"prometheus-modbus-{version}"
    bin_path = env_dir / "modbus_exporter"

    if reprovision and env_dir.exists():
        shutil.rmtree(env_dir)

    if not (_is_provisioned(env_dir, fingerprint) and bin_path.is_file()):
        print(
            f"[provision] Downloading & verifying Prometheus modbus_exporter "
            f"v{version} ({plat_key})..."
        )
        if env_dir.exists():
            shutil.rmtree(env_dir)
        env_dir.mkdir(parents=True, exist_ok=True)
        tarball = env_dir / f"modbus_exporter-{version}.{plat_key}.tar.gz"
        _run_checked(["curl", "-fsSL", str(plat_spec["url"]), "-o", str(tarball)], timeout=180.0)
        actual_sha = _sha256_file(tarball)
        expected_sha = str(plat_spec["sha256"])
        if actual_sha != expected_sha:
            raise RuntimeError(
                f"modbus_exporter tarball SHA-256 mismatch: "
                f"expected {expected_sha}, got {actual_sha}"
            )
        extract_dir = env_dir / "_extract"
        extract_dir.mkdir(parents=True, exist_ok=True)
        _run_checked(["tar", "-xzf", str(tarball), "-C", str(extract_dir)])
        tarball.unlink(missing_ok=True)
        candidates = [
            p for p in extract_dir.rglob("modbus_exporter") if p.is_file() and os.access(p, os.X_OK)
        ]
        if not candidates:
            raise RuntimeError(
                f"Could not locate executable 'modbus_exporter' binary in {extract_dir}"
            )
        shutil.move(str(candidates[0]), str(bin_path))
        bin_path.chmod(0o755)
        shutil.rmtree(extract_dir, ignore_errors=True)
        ver_out = _run_checked([str(bin_path), "--version"]).stdout.strip()
        _write_marker(
            env_dir,
            fingerprint,
            {"version": version, "platform": plat_key, "version_output": ver_out},
        )
    return env_dir


PROVISIONERS = {
    "nodered": provision_nodered,
    "homeassistant": provision_homeassistant,
    "fuxa": provision_fuxa,
    "telegraf": provision_telegraf,
    "prometheus_modbus": provision_prometheus_modbus,
}


def run_suite_once(
    suite: str,
    *,
    virtrig_venv: Path,
    virtrig_version: str,
    cache_root: Path,
    artifacts_dir: Path | None,
    run_index: int,
    timeout_seconds: float,
) -> dict[str, Any]:
    pytest_bin = virtrig_venv / "bin" / "pytest"
    test_file = SUITE_TEST_FILES[suite]
    env = os.environ.copy()
    env["VIRTRIG_APP_COMPAT_CACHE"] = str(cache_root)
    env["VIRTRIG_APP_COMPAT_EXPECTED_VERSION"] = virtrig_version

    run_art_dir: Path | None = None
    cmd = [
        str(pytest_bin),
        "-c",
        str(COMPAT_DIR / "pytest.ini"),
        "-v",
        str(test_file),
    ]
    if artifacts_dir is not None:
        run_art_dir = artifacts_dir / f"{suite}_run{run_index}"
        run_art_dir.mkdir(parents=True, exist_ok=True)
        env["VIRTRIG_APP_COMPAT_ARTIFACTS"] = str(run_art_dir)
        cmd.extend(["--junitxml", str(run_art_dir / "junit.xml")])

    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(REPO_ROOT),
            env=env,
            timeout=timeout_seconds,
            check=False,
        )
        elapsed = time.monotonic() - t0
        passed = proc.returncode == 0
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        elapsed = time.monotonic() - t0
        passed = False
        rc = 124
        print(
            f"[ERROR] Suite {suite!r} run {run_index} timed out after {timeout_seconds:.0f}s",
            file=sys.stderr,
        )

    return {
        "suite": suite,
        "run": run_index,
        "passed": passed,
        "returncode": rc,
        "duration_seconds": round(elapsed, 2),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run reproducible VirtRig v0.6.0 third-party application compatibility tests."
    )
    parser.add_argument(
        "target",
        choices=(*SUITES, "all"),
        help="Application compatibility suite to run (or 'all').",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path(
            os.environ.get("VIRTRIG_APP_COMPAT_CACHE", REPO_ROOT / ".cache" / "app_compat")
        ),
        help="Directory for isolated version-pinned runtime caches (default: .cache/app_compat).",
    )
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        default=None,
        help="Optional directory to store sanitized application logs, JUnit XML, and JSON summary.",
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=1,
        help="Number of repeated executions per suite to measure reliability (default: 1).",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=120.0,
        help="Hard per-run timeout in seconds (default: 120).",
    )
    parser.add_argument(
        "--reprovision",
        action="store_true",
        help="Force clean re-provisioning of selected isolated environments.",
    )
    parser.add_argument(
        "--provision-only",
        action="store_true",
        help="Provision isolated environments and exit without executing tests.",
    )
    parser.add_argument(
        "--virtrig-wheel",
        type=Path,
        default=None,
        help="Optional local .whl artifact to test instead of published PyPI virtrig==0.6.0.",
    )
    args = parser.parse_args(argv)

    if args.repeats < 1:
        parser.error("--repeats must be >= 1")

    cache_root = args.cache_dir.resolve()
    cache_root.mkdir(parents=True, exist_ok=True)
    artifacts_dir = args.artifacts_dir.resolve() if args.artifacts_dir else None
    if artifacts_dir is not None:
        artifacts_dir.mkdir(parents=True, exist_ok=True)

    selected = list(SUITES) if args.target == "all" else [args.target]

    t_prov_start = time.monotonic()
    virtrig_venv, installed_ver = provision_virtrig(
        cache_root,
        reprovision=args.reprovision,
        virtrig_wheel=args.virtrig_wheel,
    )
    for suite in selected:
        PROVISIONERS[suite](cache_root, reprovision=args.reprovision)
    provision_elapsed = round(time.monotonic() - t_prov_start, 2)
    print(f"[provision] Ready in {provision_elapsed:.2f}s (cache: {cache_root})")

    if args.provision_only:
        return 0

    all_runs: list[dict[str, Any]] = []
    any_failed = False

    for suite in selected:
        suite_runs: list[dict[str, Any]] = []
        for idx in range(1, args.repeats + 1):
            print(f"\n=== [{suite}] Run {idx}/{args.repeats} (virtrig=={installed_ver}) ===")
            rec = run_suite_once(
                suite,
                virtrig_venv=virtrig_venv,
                virtrig_version=installed_ver,
                cache_root=cache_root,
                artifacts_dir=artifacts_dir,
                run_index=idx,
                timeout_seconds=args.timeout_seconds,
            )
            suite_runs.append(rec)
            all_runs.append(rec)
            if not rec["passed"]:
                any_failed = True
        durations = [r["duration_seconds"] for r in suite_runs]
        passes = sum(1 for r in suite_runs if r["passed"])
        print(
            f"[summary:{suite}] passed={passes}/{args.repeats} "
            f"min={min(durations):.2f}s median={statistics.median(durations):.2f}s "
            f"max={max(durations):.2f}s"
        )

    if artifacts_dir is not None:
        summary = {
            "virtrig_version": installed_ver,
            "platform": sys.platform,
            "provision_seconds": provision_elapsed,
            "repeats": args.repeats,
            "runs": all_runs,
        }
        (artifacts_dir / "summary.json").write_text(
            json.dumps(summary, indent=2) + "\n",
            encoding="utf-8",
        )
        sanitize_patterns = (
            (re.compile(r"/Users/[A-Za-z0-9._-]+/"), "<HOME>/"),
            (re.compile(r"/home/[A-Za-z0-9._-]+/"), "<HOME>/"),
            (re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\"), "<HOME>/"),
        )
        for path in artifacts_dir.rglob("*"):
            if path.is_file() and path.suffix in (".log", ".txt", ".xml", ".json"):
                text = path.read_text(encoding="utf-8", errors="replace")
                for rx, repl in sanitize_patterns:
                    text = rx.sub(repl, text)
                path.write_text(text, encoding="utf-8")

    return 1 if any_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
