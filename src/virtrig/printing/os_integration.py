"""Safe, opt-in native OS printer integration helpers (CUPS L2 queue lifecycle & L3 probes).

Security & non-interference guarantees:
    - Never escalates privileges (never invokes ``sudo``).
    - Never overwrites an existing OS printer queue or changes the default printer.
    - Never installs third-party or unsigned OS printer drivers.
    - Automatically removes temporary CUPS queues registered via ``CupsQueueManager`` on exit.
    - Read-only capability inspection (``detect_os_printing_capabilities``) performs zero mutations.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from virtrig.printing.ipp import detect_ippeveprinter

_SAFE_QUEUE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_SAFE_IPP_URI_RE = re.compile(
    r"^ipps?://(localhost|127\.0\.0\.1|\[::1\]):\d{4,5}/[A-Za-z0-9._/-]+$"
)
_LP_REQUEST_ID_RE = re.compile(r"request id is ([A-Za-z0-9_.-]+-\d+)")

_PROXY_ENV_KEYS: frozenset[str] = frozenset({"http_proxy", "https_proxy", "all_proxy", "no_proxy"})


def _clean_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.lower() not in _PROXY_ENV_KEYS}
    env["NO_PROXY"] = "127.0.0.1,localhost,::1"
    return env


def _find_tool(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for prefix in ("/usr/bin", "/usr/sbin", "/usr/local/bin", "/opt/homebrew/bin"):
        candidate = Path(prefix) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


@dataclass(frozen=True)
class OsPrintingCapabilities:
    """Read-only summary of host OS printing utilities and VirtRig printing extras."""

    platform: str
    has_thermal_extra: bool
    has_ipp_render_extra: bool
    ippeveprinter_path: str | None
    ipptool_path: str | None
    ippfind_path: str | None
    cups_version: str | None
    lpadmin_path: str | None
    lp_path: str | None
    lpr_path: str | None
    lpstat_path: str | None
    lpoptions_path: str | None
    cancel_path: str | None
    cups_scheduler_running: bool
    existing_queues: tuple[str, ...]
    default_queue: str | None
    max_local_capability_hint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "platform": self.platform,
            "has_thermal_extra": self.has_thermal_extra,
            "has_ipp_render_extra": self.has_ipp_render_extra,
            "ippeveprinter_path": self.ippeveprinter_path,
            "ipptool_path": self.ipptool_path,
            "ippfind_path": self.ippfind_path,
            "cups_version": self.cups_version,
            "lpadmin_path": self.lpadmin_path,
            "lp_path": self.lp_path,
            "lpr_path": self.lpr_path,
            "lpstat_path": self.lpstat_path,
            "lpoptions_path": self.lpoptions_path,
            "cancel_path": self.cancel_path,
            "cups_scheduler_running": self.cups_scheduler_running,
            "existing_queues": list(self.existing_queues),
            "default_queue": self.default_queue,
            "max_local_capability_hint": self.max_local_capability_hint,
        }


def _read_cups_queues(lpstat_path: str) -> tuple[bool, tuple[str, ...], str | None]:
    env = _clean_env()
    sched = subprocess.run(
        [lpstat_path, "-r"],
        capture_output=True,
        text=True,
        env=env,
        timeout=5.0,
        check=False,
    )
    running = sched.returncode == 0 and "is running" in (sched.stdout + sched.stderr).lower()
    if not running:
        return False, (), None

    q_res = subprocess.run(
        [lpstat_path, "-p"],
        capture_output=True,
        text=True,
        env=env,
        timeout=5.0,
        check=False,
    )
    queues: list[str] = []
    for line in q_res.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0].lower() == "printer":
            queues.append(parts[1])

    d_res = subprocess.run(
        [lpstat_path, "-d"],
        capture_output=True,
        text=True,
        env=env,
        timeout=5.0,
        check=False,
    )
    default_q: str | None = None
    if ":" in d_res.stdout and "no system default" not in d_res.stdout.lower():
        candidate = d_res.stdout.split(":", 1)[1].strip()
        if candidate:
            default_q = candidate
    return True, tuple(queues), default_q


def detect_os_printing_capabilities() -> OsPrintingCapabilities:
    """Inspect host OS printing tools and VirtRig optional extras without modifying host state."""
    prov = detect_ippeveprinter()
    has_thermal = all(
        importlib.util.find_spec(mod) is not None for mod in ("PIL", "barcode", "segno", "zxingcpp")
    )
    has_ipp_render = all(importlib.util.find_spec(mod) is not None for mod in ("PIL", "pypdfium2"))
    lpadmin = _find_tool("lpadmin")
    lp = _find_tool("lp")
    lpr = _find_tool("lpr")
    lpstat = _find_tool("lpstat")
    lpoptions = _find_tool("lpoptions")
    cancel = _find_tool("cancel")
    ippfind = _find_tool("ippfind")

    sched_running = False
    queues: tuple[str, ...] = ()
    default_q: str | None = None
    if lpstat and sys.platform != "win32":
        sched_running, queues, default_q = _read_cups_queues(lpstat)

    if sys.platform == "win32":
        hint = (
            "Client-only L1/L2 via Microsoft IPP Class Driver (native Windows ippeveprinter "
            "server is not supported; host VirtualIppPrinter in Linux/WSL2/container)"
        )
    elif prov.available and sched_running and lpadmin and lp:
        hint = "L1 (direct IPP URI) + L2-capable (CUPS driverless -m everywhere queue)"
    elif prov.available:
        hint = "L1 (direct IPP URI via ippeveprinter; CUPS scheduler not running for L2)"
    else:
        hint = "Document rendering only (install cups-ipp-utils / CUPS for live L1/L2 IPP)"

    return OsPrintingCapabilities(
        platform=sys.platform,
        has_thermal_extra=has_thermal,
        has_ipp_render_extra=has_ipp_render,
        ippeveprinter_path=prov.binary_path,
        ipptool_path=prov.ipptool_path,
        ippfind_path=ippfind,
        cups_version=prov.cups_version,
        lpadmin_path=lpadmin,
        lp_path=lp,
        lpr_path=lpr,
        lpstat_path=lpstat,
        lpoptions_path=lpoptions,
        cancel_path=cancel,
        cups_scheduler_running=sched_running,
        existing_queues=queues,
        default_queue=default_q,
        max_local_capability_hint=hint,
    )


def format_os_registration_instructions(
    uri: str,
    *,
    queue_name: str = "virtrig_ipp",
) -> dict[str, str]:
    """Return copy-pasteable, safe OS L2 registration and cleanup commands for an IPP URI."""
    validate_queue_name(queue_name)
    http_uri = uri.replace("ipp://", "http://", 1) if uri.startswith("ipp://") else uri
    return {
        "linux_cups_register": f"lpadmin -p {queue_name} -E -v {uri} -m everywhere",
        "linux_cups_print": f"lp -d {queue_name} /path/to/document.pdf",
        "linux_cups_remove": f"lpadmin -x {queue_name}",
        "macos_cups_register": f"lpadmin -p {queue_name} -E -v {uri} -m everywhere",
        "macos_cups_print": f"lp -d {queue_name} /path/to/document.pdf",
        "macos_cups_remove": f"lpadmin -x {queue_name}",
        "windows_ipp_register": (
            f'Add-Printer -Name "{queue_name}" '
            f'-DriverName "Microsoft IPP Class Driver" -PortName "{http_uri}"'
        ),
        "windows_ipp_remove": f'Remove-Printer -Name "{queue_name}"',
    }


def validate_queue_name(queue_name: str) -> str:
    if not _SAFE_QUEUE_NAME_RE.match(queue_name):
        raise ValueError(
            f"CUPS queue name must match {_SAFE_QUEUE_NAME_RE.pattern!r}, got {queue_name!r}"
        )
    return queue_name


def validate_loopback_ipp_uri(ipp_uri: str) -> str:
    if not _SAFE_IPP_URI_RE.match(ipp_uri):
        raise ValueError(
            f"CupsQueueManager only accepts loopback IPP URIs on unprivileged ports, "
            f"got {ipp_uri!r}"
        )
    return ipp_uri


def discover_ipp_services_ippfind(*, timeout: float = 3.0) -> list[str]:
    """Run read-only ``ippfind`` to list currently advertised DNS-SD IPP service URIs."""
    ippfind = _find_tool("ippfind")
    if not ippfind:
        return []
    res = subprocess.run(
        [ippfind, "-T", str(max(1, int(timeout))), "--print"],
        capture_output=True,
        text=True,
        env=_clean_env(),
        timeout=timeout + 5.0,
        check=False,
    )
    # ippfind exits 1 when no services are discovered; return empty list cleanly
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


class CupsQueueManager:
    """Managed, strictly temporary CUPS driverless (``-m everywhere``) queue wrapper.

    Designed for disposable CI environments and explicit developer opt-in:
    - Refuses to overwrite any existing queue (``FileExistsError``).
    - Never changes the OS default printer.
    - Guarantees removal (``lpadmin -x``) on context exit and verifies cleanup.
    """

    def __init__(
        self,
        ipp_uri: str,
        queue_name: str,
        *,
        location: str = "VirtRig Virtual Printing Lab",
        description: str = "VirtRig Temporary Driverless IPP Queue",
    ) -> None:
        if sys.platform == "win32":
            raise RuntimeError(
                "CupsQueueManager requires POSIX CUPS (Linux/macOS). On Windows, register the "
                "Linux-hosted IPP URI manually using the inbox Microsoft IPP Class Driver."
            )
        self.ipp_uri = validate_loopback_ipp_uri(ipp_uri)
        self.queue_name = validate_queue_name(queue_name)
        self.location = location
        self.description = description
        self._caps = detect_os_printing_capabilities()
        self._registered = False
        self._initial_queues: tuple[str, ...] = ()
        self._initial_default: str | None = None

    @property
    def is_registered(self) -> bool:
        return self._registered

    def _require_cups_tools(self) -> tuple[str, str, str]:
        if not self._caps.cups_scheduler_running:
            raise RuntimeError(
                "CUPS scheduler is not running. Start cupsd in your disposable environment first."
            )
        if not self._caps.lpadmin_path or not self._caps.lp_path or not self._caps.lpstat_path:
            raise FileNotFoundError("Required CUPS CLI tools (lpadmin, lp, lpstat) were not found.")
        return self._caps.lpadmin_path, self._caps.lp_path, self._caps.lpstat_path

    def register(self, *, timeout: float = 15.0) -> CupsQueueManager:
        """Register the temporary driverless CUPS queue using ``-m everywhere``."""
        lpadmin, _lp, lpstat = self._require_cups_tools()
        _, existing, default_q = _read_cups_queues(lpstat)
        if self.queue_name in existing:
            raise FileExistsError(
                f"Refusing to overwrite pre-existing CUPS queue {self.queue_name!r}."
            )
        self._initial_queues = existing
        self._initial_default = default_q

        res = subprocess.run(
            [
                lpadmin,
                "-p",
                self.queue_name,
                "-E",
                "-v",
                self.ipp_uri,
                "-m",
                "everywhere",
                "-L",
                self.location,
                "-D",
                self.description,
            ],
            capture_output=True,
            text=True,
            env=_clean_env(),
            timeout=timeout,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"lpadmin registration failed (rc={res.returncode}): "
                f"{(res.stderr or res.stdout).strip()}"
            )
        # Explicitly enable and accept jobs on the temporary queue (macOS & Linux CUPS safety)
        for tool_name in ("cupsenable", "cupsaccept"):
            tool_bin = _find_tool(tool_name)
            if tool_bin:
                subprocess.run(
                    [tool_bin, self.queue_name],
                    capture_output=True,
                    text=True,
                    env=_clean_env(),
                    timeout=5.0,
                    check=False,
                )
        self._registered = True
        return self

    def list_options(self) -> str:
        """Return CUPS-discovered driverless printer capabilities via ``lpoptions -l``."""
        if not self._caps.lpoptions_path:
            raise FileNotFoundError("lpoptions binary not found")
        res = subprocess.run(
            [self._caps.lpoptions_path, "-p", self.queue_name, "-l"],
            capture_output=True,
            text=True,
            env=_clean_env(),
            timeout=10.0,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"lpoptions failed: {(res.stderr or res.stdout).strip()}")
        return res.stdout

    def status(self) -> str:
        """Return current queue status string via ``lpstat -p <queue>``."""
        _, _, lpstat = self._require_cups_tools()
        res = subprocess.run(
            [lpstat, "-p", self.queue_name],
            capture_output=True,
            text=True,
            env=_clean_env(),
            timeout=10.0,
            check=False,
        )
        return (res.stdout + res.stderr).strip()

    def submit_lp(
        self,
        file_path: str | Path,
        *,
        media: str | None = None,
        orientation: int | None = None,
        color_mode: str | None = None,
        copies: int = 1,
        hold: bool = False,
        title: str | None = None,
        extra_options: dict[str, str] | None = None,
    ) -> str:
        """Submit a document through unmodified OS ``lp`` and return the CUPS job ID."""
        _, lp_bin, _ = self._require_cups_tools()
        path = Path(file_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Document not found: {path}")

        cmd = [lp_bin, "-d", self.queue_name, "-n", str(max(1, copies))]
        if title:
            cmd.extend(["-t", title])
        if hold:
            cmd.extend(["-H", "hold"])
        if media:
            cmd.extend(["-o", f"media={media}"])
        if orientation is not None:
            cmd.extend(["-o", f"orientation-requested={orientation}"])
        if color_mode:
            cmd.extend(["-o", f"print-color-mode={color_mode}"])
        if extra_options:
            for k, v in extra_options.items():
                cmd.extend(["-o", f"{k}={v}"])
        cmd.append(str(path))

        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=_clean_env(),
            timeout=15.0,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"lp submission failed (rc={res.returncode}): {(res.stderr or res.stdout).strip()}"
            )
        match = _LP_REQUEST_ID_RE.search(res.stdout)
        return match.group(1) if match else res.stdout.strip()

    def submit_lpr(
        self,
        file_path: str | Path,
        *,
        copies: int = 1,
        options: dict[str, str] | None = None,
    ) -> None:
        """Submit a document through unmodified OS ``lpr``."""
        if not self._caps.lpr_path:
            raise FileNotFoundError("lpr binary not found")
        path = Path(file_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Document not found: {path}")
        cmd = [self._caps.lpr_path, "-P", self.queue_name, f"-#{max(1, copies)}"]
        if options:
            for k, v in options.items():
                cmd.extend(["-o", f"{k}={v}"])
        cmd.append(str(path))
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=_clean_env(),
            timeout=15.0,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"lpr submission failed (rc={res.returncode}): {(res.stderr or res.stdout).strip()}"
            )

    def cancel_job(self, cups_job_id: str) -> None:
        """Cancel a CUPS print job via unmodified OS ``cancel``."""
        if not self._caps.cancel_path:
            raise FileNotFoundError("cancel binary not found")
        res = subprocess.run(
            [self._caps.cancel_path, cups_job_id],
            capture_output=True,
            text=True,
            env=_clean_env(),
            timeout=10.0,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"cancel failed (rc={res.returncode}): {(res.stderr or res.stdout).strip()}"
            )

    def remove(self) -> None:
        """Cancel pending jobs on this temporary queue, remove it, and verify cleanup."""
        if not self._registered:
            return
        lpadmin, _, lpstat = self._require_cups_tools()
        if self._caps.cancel_path:
            subprocess.run(
                [self._caps.cancel_path, "-a", self.queue_name],
                capture_output=True,
                text=True,
                env=_clean_env(),
                timeout=10.0,
                check=False,
            )
        res = subprocess.run(
            [lpadmin, "-x", self.queue_name],
            capture_output=True,
            text=True,
            env=_clean_env(),
            timeout=10.0,
            check=False,
        )
        self._registered = False
        if res.returncode != 0:
            raise RuntimeError(
                f"Failed to remove temporary CUPS queue {self.queue_name!r}: "
                f"{(res.stderr or res.stdout).strip()}"
            )
        _, after_queues, after_default = _read_cups_queues(lpstat)
        if self.queue_name in after_queues:
            raise RuntimeError(f"Temporary CUPS queue {self.queue_name!r} still present after -x")
        if after_default != self._initial_default:
            raise RuntimeError(
                f"Default CUPS destination changed unexpectedly: "
                f"{self._initial_default!r} -> {after_default!r}"
            )

    def __enter__(self) -> CupsQueueManager:
        return self.register()

    def __exit__(self, *_exc: object) -> None:
        self.remove()
