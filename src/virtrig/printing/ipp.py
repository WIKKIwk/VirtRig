"""Driverless virtual IPP printer wrapping upstream Apache-2.0 CUPS ``ippeveprinter``.

Security & architectural boundaries:
    - Uses upstream CUPS ``ippeveprinter`` instead of reinventing an IPP server stack.
    - Binds strictly to loopback (``localhost`` -> ``127.0.0.1`` + ``[::1]``) by default.
    - Disables DNS-SD/mDNS broadcasting (``-r off``) and web status forms
      (``--no-web-forms``) by default so test printers are never exposed on the LAN.
    - Renders incoming untrusted documents in an isolated child process with bounded
      size, page count, pixel count, and wall-clock timeout into ``PrintJobStore``.
    - Never installs OS drivers or mutates host CUPS/Windows printer queues.
    - Does not claim PWG IPP Everywhere certification.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from virtrig._cleanup import preserve_error
from virtrig.printing.document_renderer import (
    MM_PER_PT,
    ColorMode,
    DocumentRenderOptions,
    render_document_bytes,
)
from virtrig.printing.media import MediaConfig, Orientation
from virtrig.printing.models import (
    DiagnosticSeverity,
    PrinterState,
    PrinterStatus,
    PrintJob,
    RenderCompleteness,
    RenderDiagnostic,
    SecurityLimits,
)
from virtrig.printing.store import PrintJobStore

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})
# First char must be alphanumeric so printer_name can never be parsed as a CLI option flag (-x).
_SAFE_PRINTER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,63}$")
_SAFE_MDNS_SUBTYPE_RE = re.compile(r"^_[a-z0-9-]{1,31}$")
_PROXY_ENV_KEYS: frozenset[str] = frozenset({"http_proxy", "https_proxy", "all_proxy", "no_proxy"})

_FAULT_TO_IPP_REASON: dict[PrinterStatus, str] = {
    PrinterStatus.MEDIA_OUT: "media-empty-warning",
    PrinterStatus.COVER_OPEN: "cover-open-warning",
    PrinterStatus.PAPER_JAM: "media-jam-warning",
    PrinterStatus.PAUSED: "paused",
    PrinterStatus.RIBBON_OUT: "marker-supply-empty-warning",
    PrinterStatus.MARK_SENSOR_ERROR: "media-needed-warning",
    PrinterStatus.BUFFER_FULL: "spool-area-full-warning",
    PrinterStatus.OFFLINE: "shutdown-warning",
}

_PPD_PRESET_NAMES: dict[str, tuple[str, str, float, float]] = {
    "a4": ("A4", "A4", 210.0, 297.0),
    "a5": ("A5", "A5", 148.0, 210.0),
    "letter": ("Letter", "US Letter", 215.9, 279.4),
    "legal": ("Legal", "US Legal", 215.9, 355.6),
}

_HOOK_PYTHON_SCRIPT = r'''"""VirtRig ippeveprinter job ingestion hook (invoked per IPP job)."""
import contextlib
import json
import os
import signal
import sys
import time
from pathlib import Path

def _handle_term(_signum: int, _frame: object) -> None:
    raise SystemExit(143)

signal.signal(signal.SIGTERM, _handle_term)

def main() -> int:
    if len(sys.argv) < 2:
        sys.stderr.write("ERROR: Missing spooled document path\n")
        return 1

    spool_file = Path(sys.argv[1]).resolve()
    inbox_dir = Path(os.environ["VIRTRIG_IPP_INBOX"]).resolve()
    fault_file = Path(os.environ["VIRTRIG_IPP_FAULT_FILE"]).resolve()
    max_job_bytes = int(os.environ.get("VIRTRIG_IPP_MAX_BYTES", "2097152"))

    fault_info = None
    if fault_file.exists():
        try:
            fault_info = json.loads(fault_file.read_text(encoding="utf-8"))
        except Exception:
            fault_info = None

    job_id = os.environ.get("IPP_JOB_ID", str(int(time.time() * 1000)))
    file_size = spool_file.stat().st_size if spool_file.exists() else 0
    delay_s = (
        float(fault_info.get("processing_delay_seconds", 0.0))
        if isinstance(fault_info, dict)
        else 0.0
    )
    if delay_s > 0.0:
        time.sleep(min(delay_s, 10.0))

    envelope = {
        "ipp_job_id": job_id,
        "document_number": os.environ.get("IPP_DOCUMENT_NUMBER", "1"),
        "document_name": os.environ.get("IPP_DOCUMENT_NAME", ""),
        "job_name": os.environ.get("IPP_JOB_NAME", "Untitled"),
        "content_type": (
            os.environ.get("CONTENT_TYPE")
            or os.environ.get("IPP_DOCUMENT_FORMAT_SUPPLIED")
            or "application/octet-stream"
        ),
        "media": os.environ.get("IPP_MEDIA") or os.environ.get("IPP_MEDIA_DEFAULT") or "",
        "orientation": os.environ.get("IPP_ORIENTATION_REQUESTED", ""),
        "color_mode": (
            os.environ.get("IPP_PRINT_COLOR_MODE")
            or os.environ.get("IPP_PRINT_COLOR_MODE_DEFAULT")
            or "auto"
        ),
        "copies": int(os.environ.get("IPP_COPIES") or os.environ.get("IPP_COPIES_DEFAULT") or "1"),
        "sides": os.environ.get("IPP_SIDES") or os.environ.get("IPP_SIDES_DEFAULT") or "one-sided",
        "spool_file": str(spool_file),
        "file_size": file_size,
        "fault": fault_info,
        "timestamp": time.time(),
    }

    tmp_path = inbox_dir / f".job-{job_id}-{os.getpid()}.tmp"
    final_path = inbox_dir / f"job-{job_id}-{time.time_ns()}.json"
    tmp_path.write_text(json.dumps(envelope), encoding="utf-8")
    os.replace(tmp_path, final_path)

    if fault_info is not None and fault_info.get("status"):
        reason = str(fault_info.get("reason", "other-warning"))
        status_name = str(fault_info.get("status", "fault"))
        sys.stderr.write(f"STATE: +{reason}\n")
        sys.stderr.write(f"ERROR: VirtRig simulated printer fault ({status_name})\n")
        sys.stderr.flush()
        return 1

    if file_size > max_job_bytes:
        sys.stderr.write("STATE: +spool-area-full-warning\n")
        sys.stderr.write(
            f"ERROR: Document size ({file_size} B) exceeds limit ({max_job_bytes} B)\n"
        )
        sys.stderr.flush()
        return 1

    sys.stderr.write("STATE: none\n")
    sys.stderr.write("INFO: Captured by VirtRig Virtual Printing Lab\n")
    sys.stderr.flush()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
'''


@dataclass(frozen=True)
class IppProviderInfo:
    """Discovery report for the upstream CUPS ``ippeveprinter`` binary."""

    available: bool
    binary_path: str | None
    ipptool_path: str | None
    cups_version: str | None
    platform: str
    reason: str | None = None


def _find_binary(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for prefix in ("/usr/bin", "/usr/sbin", "/usr/local/bin", "/opt/homebrew/bin"):
        candidate = Path(prefix) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def detect_ippeveprinter() -> IppProviderInfo:
    """Detect whether upstream CUPS ``ippeveprinter`` and ``ipptool`` are installed locally."""
    binary = _find_binary("ippeveprinter")
    ipptool = _find_binary("ipptool")
    cups_version: str | None = None
    if binary:
        try:
            res = subprocess.run(
                [binary, "--version"],
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            ver_out = (res.stdout or res.stderr).strip()
            if ver_out:
                cups_version = ver_out.splitlines()[0].strip()
        except OSError:
            cups_version = None

    if binary:
        return IppProviderInfo(
            available=True,
            binary_path=binary,
            ipptool_path=ipptool,
            cups_version=cups_version,
            platform=sys.platform,
        )

    if sys.platform == "win32":
        reason = (
            "CUPS ippeveprinter is a POSIX binary and is not shipped natively on Windows. "
            "Run VirtualIppPrinter on Linux/macOS (or WSL2/container); document rendering "
            "(render_document_bytes) works natively on Windows."
        )
    else:
        reason = (
            "ippeveprinter not found on PATH or /usr/sbin. On Debian/Ubuntu install "
            "`sudo apt-get install cups-ipp-utils`; on Fedora install `cups-ipptool`."
        )
    return IppProviderInfo(
        available=False,
        binary_path=None,
        ipptool_path=ipptool,
        cups_version=None,
        platform=sys.platform,
        reason=reason,
    )


class IppPrinterConfig(BaseModel):
    """Configuration for a loopback-only upstream CUPS ``ippeveprinter`` virtual printer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    printer_name: str = Field(default="VirtRig-IPP-Printer", min_length=1, max_length=64)
    device_id: str = Field(default="ipp-printer-1", min_length=1, max_length=64)
    host: str = Field(default="localhost")
    port: int = Field(default=0, ge=0, le=65535)
    default_media: str = Field(default="a4")
    supported_media: tuple[str, ...] = Field(default=("a4", "a5", "letter", "legal"))
    custom_media: tuple[MediaConfig, ...] = Field(default=())
    render_dpi: int = Field(default=150, ge=72, le=600)
    color_supported: bool = Field(default=True)
    duplex_supported: bool = Field(default=True)
    enable_mdns: bool = Field(default=False)
    allow_network_discovery: bool = Field(default=False)
    mdns_subtypes: tuple[str, ...] = Field(default=("_print",))
    isolate_render_process: bool = Field(default=True)
    limits: SecurityLimits = Field(default_factory=SecurityLimits)

    @field_validator("printer_name")
    @classmethod
    def _validate_printer_name(cls, value: str) -> str:
        if not _SAFE_PRINTER_NAME_RE.match(value):
            raise ValueError(
                f"printer_name must match {_SAFE_PRINTER_NAME_RE.pattern!r}, got {value!r}"
            )
        return value

    @field_validator("host")
    @classmethod
    def _validate_host(cls, value: str) -> str:
        if value not in _LOOPBACK_HOSTS:
            raise ValueError(
                f"VirtualIppPrinter only allows loopback hosts ({sorted(_LOOPBACK_HOSTS)}), "
                f"got {value!r}"
            )
        return value

    @field_validator("port")
    @classmethod
    def _validate_port(cls, value: int) -> int:
        if value != 0 and value < 1024:
            raise ValueError("Privileged ports (< 1024) are disallowed; use 0 or >= 1024.")
        return value

    @field_validator("default_media")
    @classmethod
    def _validate_default_media(cls, value: str) -> str:
        key = value.strip().lower()
        if key not in _PPD_PRESET_NAMES:
            raise ValueError(
                f"Unsupported default_media {value!r}. Supported: {sorted(_PPD_PRESET_NAMES)}"
            )
        return key

    @field_validator("supported_media")
    @classmethod
    def _validate_supported_media(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value:
            raise ValueError("supported_media must contain at least one sheet preset")
        cleaned: list[str] = []
        for item in value:
            key = item.strip().lower()
            if key not in _PPD_PRESET_NAMES:
                raise ValueError(
                    f"Unsupported media preset {item!r}. Supported: {sorted(_PPD_PRESET_NAMES)}"
                )
            if key not in cleaned:
                cleaned.append(key)
        return tuple(cleaned)

    @field_validator("mdns_subtypes")
    @classmethod
    def _validate_mdns_subtypes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value:
            raise ValueError("mdns_subtypes must not be empty")
        for sub in value:
            if not _SAFE_MDNS_SUBTYPE_RE.match(sub):
                raise ValueError(
                    f"Invalid DNS-SD subtype {sub!r}; expected {_SAFE_MDNS_SUBTYPE_RE.pattern!r}"
                )
        return value

    @model_validator(mode="after")
    def _validate_discovery_opt_in(self) -> IppPrinterConfig:
        if self.enable_mdns and not self.allow_network_discovery:
            raise ValueError(
                "Enabling mDNS/DNS-SD discovery requires explicit opt-in via both "
                "enable_mdns=True and allow_network_discovery=True (controlled networks only)."
            )
        return self


def generate_ipp_ppd(config: IppPrinterConfig) -> str:
    """Generate a deterministic PPD 4.3 capability file for upstream ``ippeveprinter -P``.

    Using a generated PPD ensures exact ``media-supported`` (A4, A5, Letter, Legal,
    plus custom page sizes), avoids the upstream CUPS 2.3.4 built-in media comma bug,
    and declares color, duplex, and resolution support cleanly without duplicate IPP
    attributes.
    """
    entries: list[tuple[str, str, float, float]] = []
    seen_codes: set[str] = set()
    for preset in config.supported_media:
        code, label, w_mm, h_mm = _PPD_PRESET_NAMES[preset]
        entries.append((code, label, round(w_mm / MM_PER_PT, 2), round(h_mm / MM_PER_PT, 2)))
        seen_codes.add(code)

    default_code = _PPD_PRESET_NAMES[config.default_media][0]
    if default_code not in seen_codes:
        code, label, w_mm, h_mm = _PPD_PRESET_NAMES[config.default_media]
        entries.insert(0, (code, label, round(w_mm / MM_PER_PT, 2), round(h_mm / MM_PER_PT, 2)))
        seen_codes.add(code)

    for idx, custom in enumerate(config.custom_media, start=1):
        safe = re.sub(r"[^A-Za-z0-9]+", "", custom.name)[:24] or f"Custom{idx}"
        code = f"Custom{safe}"
        if code in seen_codes:
            code = f"{code}{idx}"
        seen_codes.add(code)
        w_pt = max(72.0, round(custom.width_mm / MM_PER_PT, 2))
        h_pt = max(72.0, round(custom.height_mm / MM_PER_PT, 2))
        label = f"{custom.name} ({custom.width_mm:g}x{custom.height_mm:g}mm)"
        entries.append((code, label, w_pt, h_pt))

    lines: list[str] = [
        '*PPD-Adobe: "4.3"',
        '*FormatVersion: "4.3"',
        '*FileVersion: "1.0"',
        "*LanguageVersion: English",
        "*LanguageEncoding: ISOLatin1",
        '*PCFileName: "VIRTRIG.PPD"',
        '*Manufacturer: "VirtRig"',
        f'*Product: "({config.printer_name})"',
        f'*ModelName: "{config.printer_name}"',
        '*ShortNickName: "VirtRig IPP"',
        f'*NickName: "{config.printer_name}"',
        '*PSVersion: "(3010.000) 0"',
        f"*ColorDevice: {'True' if config.color_supported else 'False'}",
        f"*DefaultColorSpace: {'RGB' if config.color_supported else 'Gray'}",
        "*FileSystem: False",
        '*Throughput: "30"',
        "*LandscapeOrientation: Plus90",
        "*TTRasterizer: Type42",
        "*OpenUI *PageSize/Media Size: PickOne",
        "*OrderDependency: 10 AnySetup *PageSize",
        f"*DefaultPageSize: {default_code}",
    ]
    for code, label, w_pt, h_pt in entries:
        lines.append(
            f'*PageSize {code}/{label}: "<</PageSize[{w_pt:.2f} {h_pt:.2f}]>>setpagedevice"'
        )
    lines.extend(
        [
            "*CloseUI: *PageSize",
            "*OpenUI *PageRegion/PageRegion: PickOne",
            "*OrderDependency: 10 AnySetup *PageRegion",
            f"*DefaultPageRegion: {default_code}",
        ]
    )
    for code, label, w_pt, h_pt in entries:
        lines.append(
            f'*PageRegion {code}/{label}: "<</PageSize[{w_pt:.2f} {h_pt:.2f}]>>setpagedevice"'
        )
    lines.extend(
        [
            "*CloseUI: *PageRegion",
            f"*DefaultImageableArea: {default_code}",
        ]
    )
    for code, _label, w_pt, h_pt in entries:
        m = 14.17 if min(w_pt, h_pt) > 100.0 else 0.0
        lines.append(f'*ImageableArea {code}: "{m:.2f} {m:.2f} {w_pt - m:.2f} {h_pt - m:.2f}"')
    lines.append(f"*DefaultPaperDimension: {default_code}")
    for code, _label, w_pt, h_pt in entries:
        lines.append(f'*PaperDimension {code}: "{w_pt:.2f} {h_pt:.2f}"')

    lines.extend(
        [
            "*HWMargins: 14.17 14.17 14.17 14.17",
            '*MaxMediaWidth: "1191"',
            '*MaxMediaHeight: "1684"',
            "*ParamCustomPageSize Width: 1 points 72 1191",
            "*ParamCustomPageSize Height: 2 points 72 1684",
            "*ParamCustomPageSize WidthOffset: 3 points 0 0",
            "*ParamCustomPageSize HeightOffset: 4 points 0 0",
            "*ParamCustomPageSize Orientation: 5 int 0 3",
            '*CustomPageSize True: "pop pop pop <</PageSize[5 -2 roll]>>setpagedevice"',
            "*OpenUI *Resolution/Resolution: PickOne",
            f"*DefaultResolution: {config.render_dpi}dpi",
            '*Resolution 150dpi/150 DPI: "<</HWResolution[150 150]>>setpagedevice"',
            '*Resolution 300dpi/300 DPI: "<</HWResolution[300 300]>>setpagedevice"',
            '*Resolution 600dpi/600 DPI: "<</HWResolution[600 600]>>setpagedevice"',
            "*CloseUI: *Resolution",
        ]
    )

    if config.duplex_supported:
        lines.extend(
            [
                "*OpenUI *Duplex/2-Sided Printing: PickOne",
                "*DefaultDuplex: None",
                '*Duplex None/Off: "<</Duplex false>>setpagedevice"',
                '*Duplex DuplexNoTumble/Long-Edge: "<</Duplex true /Tumble false>>setpagedevice"',
                '*Duplex DuplexTumble/Short-Edge: "<</Duplex true /Tumble true>>setpagedevice"',
                "*CloseUI: *Duplex",
            ]
        )

    return "\n".join(lines) + "\n"


def _pick_free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _parse_orientation(raw: str) -> Orientation | None:
    norm = raw.strip().lower()
    if norm in ("landscape", "reverse-landscape", "4", "5"):
        return Orientation.LANDSCAPE
    if norm in ("portrait", "reverse-portrait", "3", "6"):
        return Orientation.PORTRAIT
    return None


def _parse_color_mode(raw: str, *, color_supported: bool) -> ColorMode:
    if not color_supported:
        return ColorMode.MONOCHROME
    norm = raw.strip().lower()
    if norm == "monochrome":
        return ColorMode.MONOCHROME
    if norm == "color":
        return ColorMode.COLOR
    return ColorMode.AUTO


class VirtualIppPrinter:
    """Managed, loopback-only virtual IPP printer backed by upstream CUPS ``ippeveprinter``.

    Integrates captured and process-isolated rendered jobs directly into VirtRig's
    existing ``PrintJobStore``, ``PrintAssertions``, and read-only ``PrintJobInspectorServer``.
    """

    def __init__(
        self,
        config: IppPrinterConfig | None = None,
        *,
        store: PrintJobStore | None = None,
    ) -> None:
        self.config = config or IppPrinterConfig()
        self.store = store or PrintJobStore(limits=self.config.limits)
        self.state = PrinterState()
        self._provider = detect_ippeveprinter()
        self._port: int = self.config.port
        self._tmpdir: tempfile.TemporaryDirectory[str] | None = None
        self._spool_dir: Path | None = None
        self._inbox_dir: Path | None = None
        self._fault_file: Path | None = None
        self._ppd_path: Path | None = None
        self._hook_wrapper: Path | None = None
        self._log_path: Path | None = None
        self._log_fh: Any = None
        self._proc: subprocess.Popen[str] | None = None
        self._stop_event = threading.Event()
        self._ingest_thread: threading.Thread | None = None
        # Never join the ingestion worker while holding its state lock.
        self._lifecycle_lock = threading.RLock()
        self._lock = threading.RLock()
        self._worker_error: BaseException | None = None
        self._job_seq = 0
        self._unavailable = False

    @property
    def provider(self) -> IppProviderInfo:
        return self._provider

    @property
    def port(self) -> int:
        if self._port <= 0:
            raise RuntimeError("VirtualIppPrinter has not been started")
        return self._port

    @property
    def uri(self) -> str:
        return f"ipp://localhost:{self.port}/ipp/print"

    @property
    def is_running(self) -> bool:
        proc = self._proc
        return proc is not None and proc.poll() is None

    def start(self, *, startup_timeout: float = 5.0) -> VirtualIppPrinter:
        """Start the loopback ``ippeveprinter`` server and background job ingestion thread."""
        with self._lifecycle_lock:
            if self.is_running and self._ingest_thread and self._ingest_thread.is_alive():
                return self
            if not self._provider.available or self._provider.binary_path is None:
                raise FileNotFoundError(
                    self._provider.reason or "Upstream CUPS ippeveprinter binary not found."
                )
            if self._stop_event.is_set() or self._worker_error is not None:
                self.stop()
            try:
                if self._tmpdir is None:
                    self._prepare_spool()
                if self._port == 0:
                    self._port = _pick_free_loopback_port()
                self._terminate_process()
                self._spawn_ippeveprinter(startup_timeout=startup_timeout)
                if self._unavailable:
                    self.state.status = PrinterStatus.READY
                    self._unavailable = False
                if self._ingest_thread is None or not self._ingest_thread.is_alive():
                    self._stop_event.clear()
                    self._ingest_thread = threading.Thread(
                        target=self._ingest_loop,
                        name=f"virtrig-ipp-ingest-{self.config.device_id}",
                        daemon=True,
                    )
                    self._ingest_thread.start()
            except BaseException as exc:
                with preserve_error(exc):
                    self.stop()
                raise
        return self

    def _prepare_spool(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory(prefix="virtrig_ipp_")
        root = Path(self._tmpdir.name)
        if os.name != "nt":
            os.chmod(root, 0o700)
        self._spool_dir = root / "spool"
        self._inbox_dir = root / "inbox"
        self._spool_dir.mkdir(mode=0o700)
        self._inbox_dir.mkdir(mode=0o700)
        self._fault_file = root / "fault.json"
        self._ppd_path = root / "printer.ppd"
        self._log_path = root / "ippeveprinter.log"
        self._ppd_path.write_text(generate_ipp_ppd(self.config), encoding="utf-8")

        hook_py = root / "hook.py"
        hook_py.write_text(_HOOK_PYTHON_SCRIPT, encoding="utf-8")
        self._hook_wrapper = root / "hook.sh"
        self._hook_wrapper.write_text(
            f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(hook_py))} "$1"\n',
            encoding="utf-8",
        )
        os.chmod(self._hook_wrapper, 0o700)

    def _spawn_ippeveprinter(self, *, startup_timeout: float = 5.0) -> None:
        assert self._provider.binary_path is not None
        assert self._spool_dir is not None
        assert self._inbox_dir is not None
        assert self._fault_file is not None
        assert self._ppd_path is not None
        assert self._hook_wrapper is not None

        # A successful connect to an existing listener would give false readiness.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            if os.name != "nt":
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", self._port))

        env = {k: v for k, v in os.environ.items() if k.lower() not in _PROXY_ENV_KEYS}
        env["VIRTRIG_IPP_INBOX"] = str(self._inbox_dir)
        env["VIRTRIG_IPP_FAULT_FILE"] = str(self._fault_file)
        env["VIRTRIG_IPP_MAX_BYTES"] = str(self.config.limits.max_job_bytes)

        # Note: ippeveprinter requires -n localhost (not raw 127.0.0.1) so both IPv4
        # (127.0.0.1) and IPv6 ([::1]) loopback listeners succeed cleanly on macOS & Linux.
        bind_hostname = "localhost"
        cmd = [
            self._provider.binary_path,
            "-n",
            bind_hostname,
            "-p",
            str(self._port),
            "--no-web-forms",
            "-d",
            str(self._spool_dir),
            "-k",
            "-P",
            str(self._ppd_path),
            "-F",
            "application/pdf",
            "-c",
            str(self._hook_wrapper),
        ]
        if not self.config.enable_mdns:
            cmd.extend(["-r", "off"])
        else:
            cmd.extend(["-r", ",".join(self.config.mdns_subtypes)])
        cmd.append(self.config.printer_name)

        assert self._log_path is not None
        # Write ippeveprinter output to a private temp file (never an unread PIPE, which
        # would deadlock after ~64 KiB of log output under sustained multi-job workloads).
        self._log_fh = self._log_path.open("w", encoding="utf-8")
        self._proc = subprocess.Popen(
            cmd,
            stdout=self._log_fh,
            stderr=subprocess.STDOUT,
            env=env,
            text=True,
        )

        deadline = time.monotonic() + startup_timeout
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                self._close_log_handle()
                with self._log_path.open(encoding="utf-8", errors="replace") as log:
                    output = log.read(400)
                raise RuntimeError(
                    f"ippeveprinter exited prematurely (rc={self._proc.returncode}): "
                    f"{output.strip()[:400]}"
                )
            try:
                with socket.create_connection(("127.0.0.1", self._port), timeout=0.15):
                    return
            except OSError:
                time.sleep(0.04)

        raise TimeoutError(
            f"Timed out waiting {startup_timeout:.1f}s for ippeveprinter on 127.0.0.1:{self._port}"
        )

    def _close_log_handle(self) -> None:
        if self._log_fh is not None:
            self._log_fh.close()
            self._log_fh = None

    def _terminate_process(self) -> None:
        proc = self._proc
        try:
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2.0)
            self._proc = None
        except BaseException as exc:
            # Keep the handle for a retry if reaping failed.
            with preserve_error(exc):
                self._close_log_handle()
            raise
        self._close_log_handle()

    def set_unavailable(self, unavailable: bool, *, startup_timeout: float = 5.0) -> None:
        """Simulate a network outage and recovery on the same port."""
        with self._lifecycle_lock:
            if unavailable:
                self._terminate_process()
                self._unavailable = True
                self.state.status = PrinterStatus.OFFLINE
            elif not self.is_running:
                if self._tmpdir is None or self._stop_event.is_set():
                    raise RuntimeError("Start the virtual IPP printer before recovery")
                if self._fault_file:
                    self._fault_file.unlink(missing_ok=True)
                self._terminate_process()
                try:
                    self._spawn_ippeveprinter(startup_timeout=startup_timeout)
                except BaseException as exc:
                    self._unavailable = True
                    self.state.status = PrinterStatus.OFFLINE
                    with preserve_error(exc):
                        self._terminate_process()
                    raise
                self._unavailable = False
                self.state.status = PrinterStatus.READY

    def set_status(self, status: PrinterStatus, *, startup_timeout: float = 5.0) -> None:
        """Inject a simulated IPP printer fault or recover cleanly back to ``READY``."""
        with self._lifecycle_lock:
            self.state.status = status
            if status == PrinterStatus.OFFLINE:
                self.set_unavailable(True)
                return

            if status == PrinterStatus.READY:
                if self._fault_file and self._fault_file.exists():
                    self._fault_file.unlink()
                # Clean fast restart clears any sticky ippeveprinter STATE reasons
                # (such as media-empty-report) while preserving the port & PrintJobStore.
                if self._tmpdir is not None:
                    self._terminate_process()
                    self.set_unavailable(False, startup_timeout=startup_timeout)
                return

            reason = _FAULT_TO_IPP_REASON.get(status, "other-warning")
            if self._fault_file is not None:
                self._fault_file.write_text(
                    json.dumps({"status": status.value, "reason": reason}),
                    encoding="utf-8",
                )

    def set_processing_delay(self, seconds: float) -> None:
        """Configure an optional hook delay (0..10 s) for mid-processing cancel/busy tests."""
        if seconds < 0.0 or seconds > 10.0:
            raise ValueError("processing_delay_seconds must be within [0.0, 10.0]")
        with self._lifecycle_lock:
            if self._fault_file is None:
                return
            payload: dict[str, object] = {}
            if self._fault_file.exists():
                with contextlib.suppress(OSError, ValueError):
                    existing = json.loads(self._fault_file.read_text(encoding="utf-8"))
                    if isinstance(existing, dict):
                        payload.update(existing)
            if seconds > 0.0:
                payload["processing_delay_seconds"] = float(seconds)
            else:
                payload.pop("processing_delay_seconds", None)
            if payload:
                self._fault_file.write_text(json.dumps(payload), encoding="utf-8")
            else:
                self._fault_file.unlink(missing_ok=True)

    def _ingest_loop(self) -> None:
        try:
            while not self._stop_event.is_set():
                self._drain_inbox_once()
                self._stop_event.wait(0.05)
            self._drain_inbox_once()
        except BaseException as exc:
            # Pass worker failures to the owner after resources have been reclaimed.
            self._worker_error = exc
            self._stop_event.set()

    def _drain_inbox_once(self) -> None:
        inbox = self._inbox_dir
        if inbox is None or not inbox.exists():
            return
        for item in sorted(inbox.glob("job-*.json")):
            try:
                envelope = json.loads(item.read_text(encoding="utf-8"))
                item.unlink(missing_ok=True)
            except (OSError, ValueError):
                continue
            self._process_envelope(envelope)

    def _process_envelope(self, envelope: dict[str, object]) -> None:
        with self._lock:
            self._job_seq += 1
            raw_ipp_id = envelope.get("ipp_job_id", self._job_seq)
            doc_num = str(envelope.get("document_number", "1")).strip() or "1"
            base_id = f"{self.config.device_id}-ipp-{raw_ipp_id}"
            job_id = (
                f"{base_id}-d{doc_num}"
                if doc_num != "1" or self.store.get(base_id) is not None
                else base_id
            )
            self.state.jobs_received += 1

        spool_raw = str(envelope.get("spool_file", ""))
        spool_candidate = Path(spool_raw)
        # Security guardrail: reject symlinks and paths outside our private spool directory
        if spool_candidate.is_symlink():
            return
        spool_path = spool_candidate.resolve()
        if self._spool_dir is None or spool_path.parent != self._spool_dir.resolve():
            return

        try:
            content_type = str(envelope.get("content_type", "application/octet-stream"))
            media_kw = str(envelope.get("media", ""))
            orientation = _parse_orientation(str(envelope.get("orientation", "")))
            color_mode = _parse_color_mode(
                str(envelope.get("color_mode", "auto")),
                color_supported=self.config.color_supported,
            )
            copies = int(str(envelope.get("copies", 1)))
            job_name = str(envelope.get("job_name", ""))
            fault_info = envelope.get("fault")

            try:
                media = (
                    MediaConfig.from_pwg_media_keyword(media_kw, dpi=self.config.render_dpi)
                    if media_kw
                    else MediaConfig.preset(self.config.default_media, dpi=self.config.render_dpi)
                )
            except ValueError:
                media = MediaConfig.preset(self.config.default_media, dpi=self.config.render_dpi)

            file_size = spool_path.stat().st_size if spool_path.exists() else 0
            if file_size > self.config.limits.max_job_bytes:
                raw_bytes = b""
                if spool_path.exists():
                    with spool_path.open("rb") as fh:
                        raw_bytes = fh.read(min(file_size, 4096))
                job = PrintJob(
                    job_id=job_id,
                    device_id=self.config.device_id,
                    language="ipp",
                    backend_name="ippeveprinter",
                    media=media,
                    raw_bytes=raw_bytes,
                    completeness=RenderCompleteness.FAILED,
                    printer_status_at_ingest=self.state.status,
                    copies=min(max(1, copies), self.config.limits.max_copies_per_job),
                    diagnostics=[
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="MAX_JOB_BYTES_EXCEEDED",
                            message=(
                                f"IPP job size ({file_size} B) exceeds "
                                f"max_job_bytes ({self.config.limits.max_job_bytes} B)."
                            ),
                        )
                    ],
                )
            elif isinstance(fault_info, dict) and fault_info.get("status"):
                raw_bytes = spool_path.read_bytes() if spool_path.exists() else b""
                fault_status_str = str(fault_info.get("status", "offline"))
                try:
                    fault_status = PrinterStatus(fault_status_str)
                except ValueError:
                    fault_status = PrinterStatus.OFFLINE
                job = PrintJob(
                    job_id=job_id,
                    device_id=self.config.device_id,
                    language="ipp",
                    backend_name="ippeveprinter",
                    media=media,
                    raw_bytes=raw_bytes,
                    completeness=RenderCompleteness.FAILED,
                    printer_status_at_ingest=fault_status,
                    copies=min(max(1, copies), self.config.limits.max_copies_per_job),
                    diagnostics=[
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="PRINTER_FAULT",
                            command=str(fault_info.get("reason", "")),
                            message=(
                                f"Job aborted due to simulated printer fault: {fault_status.value}"
                            ),
                        )
                    ],
                )
            else:
                raw_bytes = spool_path.read_bytes() if spool_path.exists() else b""
                opts = DocumentRenderOptions(
                    media=media,
                    dpi=self.config.render_dpi,
                    orientation=orientation,
                    color_mode=color_mode,
                    copies=copies,
                    job_name=job_name,
                    isolate_process=self.config.isolate_render_process,
                )
                job = render_document_bytes(
                    raw_bytes,
                    content_type,
                    device_id=self.config.device_id,
                    job_id=job_id,
                    limits=self.config.limits,
                    options=opts,
                )
                job.diagnostics.insert(
                    0,
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.INFO,
                        code="IPP_JOB_METADATA",
                        command=content_type,
                        message=(
                            f"job_name={job_name!r} "
                            f"media={media_kw or media.to_pwg_media_keyword()} "
                            f"orientation={orientation.value if orientation else 'auto'} "
                            f"color_mode={color_mode.value} copies={job.copies}"
                        ),
                    ),
                )
        finally:
            # Clean up ingested spool file & any .prn sidecar to bound spool directory growth O(1)
            with contextlib.suppress(OSError):
                spool_path.unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                spool_path.with_suffix(".prn").unlink(missing_ok=True)

        with self._lock:
            self.store.add(job)
            if job.completeness == RenderCompleteness.FAILED:
                self.state.jobs_failed += 1
                self.state.last_error = (
                    job.diagnostics[-1].message if job.diagnostics else "IPP job failed"
                )
            else:
                self.state.jobs_rendered += 1
                self.state.pages_printed += job.page_count * job.copies

    def stop(self) -> None:
        """Stop ``ippeveprinter``, drain pending jobs, and delete all temporary spool files."""
        with self._lifecycle_lock:
            try:
                self._terminate_process()
            finally:
                self._stop_event.set()
            worker = self._ingest_thread
            if worker is not None and worker.ident is not None:
                worker.join(timeout=self.config.limits.max_render_seconds + 3.0)
                if worker.is_alive():
                    # A live renderer may still be using these paths. Allow stop() to retry.
                    raise TimeoutError("IPP ingestion worker did not stop, spool retained")
            self._ingest_thread = None
            if self._tmpdir is not None:
                self._tmpdir.cleanup()
                self._tmpdir = None
                self._spool_dir = self._inbox_dir = self._fault_file = None
                self._ppd_path = self._hook_wrapper = self._log_path = None
            self._port = self.config.port
            if self._worker_error is not None:
                error, self._worker_error = self._worker_error, None
                raise RuntimeError("IPP ingestion worker failed") from error

    def __enter__(self) -> VirtualIppPrinter:
        return self.start()

    def __exit__(self, _kind: object, exc: BaseException | None, _tb: object) -> None:
        with preserve_error(exc):
            self.stop()
