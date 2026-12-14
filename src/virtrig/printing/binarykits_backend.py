"""Optional external ``BinaryKits.Zpl`` (.NET) reference ZPL II rendering backend.

This backend wraps the pinned ``BinaryKits.Zpl.Viewer`` NuGet package (MIT,
C#/.NET + SkiaSharp) through a small CLI helper
(``scripts/app_compat/binarykits_zpl/VirtrigBinaryKitsHelper``) executed in a
subprocess. It is strictly optional: importing ``virtrig`` or
``virtrig.printing`` never requires the .NET SDK, the helper, or Pillow, and
the built-in :class:`PillowZplBackend` remains the default.

Security posture (honest boundary): the helper runs with ``shell=False`` and
an explicit argument array, an explicit ``timeout=limits.max_render_seconds``,
a minimal child environment, bounded captured output, resource budgets passed
to and enforced by the helper, and regular (non-link) input / output files
confined to a private temporary directory that is removed afterwards.
Subprocess separation bounds crashes and timeouts; it is *not* an OS kernel
sandbox, and the backend does not claim physical Zebra hardware equivalence.
Rendering makes no network calls in the helper itself; building /
provisioning the helper (NuGet restore) is a separate, explicit step that
may use the network once.

The helper is expected to be provisioned before rendering, for example::

    dotnet build -c Release scripts/app_compat/binarykits_zpl/VirtrigBinaryKitsHelper

or by pointing ``VIRTRIG_BINARYKITS_HELPER`` at a built
``VirtrigBinaryKitsHelper.dll`` (or a standalone published executable).
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import stat
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from virtrig.printing.media import MediaConfig
from virtrig.printing.models import (
    DiagnosticSeverity,
    RenderCompleteness,
    RenderDiagnostic,
    RenderedPage,
    SecurityLimits,
)
from virtrig.printing.zpl_parser import ZplBarcodeElement, ZplTextElement, parse_zpl

#: Pinned BinaryKits.Zpl.Viewer NuGet version used by the CLI helper project.
BINARYKITS_VIEWER_VERSION = "1.3.1"

#: Environment variable naming a pre-built helper (.dll, .csproj, or executable).
BINARYKITS_HELPER_ENV_VAR = "VIRTRIG_BINARYKITS_HELPER"

#: Environment variable naming an explicit ``dotnet`` executable.
BINARYKITS_DOTNET_ENV_VAR = "VIRTRIG_BINARYKITS_DOTNET"

_HELPER_ASSEMBLY_NAME = "VirtrigBinaryKitsHelper"
_HELPER_PROJECT_NAME = "VirtrigBinaryKitsHelper.csproj"
_MAX_CAPTURE_CHARS = 8192
_MAX_CAPTURE_BYTES = _MAX_CAPTURE_CHARS * 4
_READ_CHUNK_BYTES = 65536
_DRAIN_JOIN_GRACE_SECONDS = 1.0
_MAX_MANIFEST_BYTES = 1024 * 1024
_MAX_PAGE_OVERHEAD_BYTES = 1024 * 1024
_DEFAULT_GC_HEAP_HARD_LIMIT_BYTES = 256 * 1024 * 1024
_MAX_DIMENSION_PX = 16_384
#: Minimal child environment: only variables needed to locate and run the
#: helper. Everything else (proxies, tokens, dynamic loader overrides, and
#: unrelated caller state) is dropped.
_CHILD_ENV_ALLOWLIST: frozenset[str] = frozenset(
    {
        "path",
        "home",
        "user",
        "logname",
        "shell",
        "lang",
        "lc_all",
        "lc_ctype",
        "tmpdir",
        "temp",
        "tmp",
        "systemroot",
        "windir",
        "comspec",
        "pathext",
        "userprofile",
        "homedrive",
        "homepath",
        "appdata",
        "localappdata",
        "programdata",
        "dotnet_root",
        "dotnet_root(x86)",
        "dotnet_cli_home",
        "dotnet_bundle_extract_base_dir",
        "nuget_packages",
        "xdg_cache_home",
        "xdg_config_home",
        "xdg_data_home",
    }
)
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PARTIAL_CODES: frozenset[str] = frozenset(
    {
        "UNSUPPORTED_COMMAND",
        "SECURITY_BLOCKED_COMMAND",
        "BARCODE_RENDER_ERROR",
        "MALFORMED_GF",
        "MALFORMED_RASTER_IMAGE",
        "UNTERMINATED_LABEL",
        "BINARYKITS_DIMENSION_MISMATCH",
        "BINARYKITS_SVG_UNSUPPORTED",
        "BINARYKITS_PDF_MISSING",
        "PAGE_LIMIT_EXCEEDED",
    }
)


class BinaryKitsUnavailableError(RuntimeError):
    """Raised by :meth:`BinaryKitsZplBackend.ensure_available` when .NET/helper is missing."""


def _truncate(text: str, limit: int = _MAX_CAPTURE_CHARS) -> str:
    stripped = text.strip()
    if len(stripped) <= limit:
        return stripped
    return stripped[:limit] + f"... [truncated, {len(stripped)} chars total]"


def _drain_stream(stream: Any, limit_bytes: int, sink: list[bytes]) -> int:
    """Drain ``stream`` to EOF keeping at most ``limit_bytes``; return total bytes read."""
    kept = 0
    total = 0
    with contextlib.suppress(OSError, ValueError):
        while True:
            chunk = stream.read(_READ_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if kept < limit_bytes:
                take = chunk[: limit_bytes - kept]
                sink.append(take)
                kept += len(take)
    return total


def _captured_text(chunks: list[bytes], total_bytes: int) -> str:
    data = b"".join(chunks)
    text = data.decode("utf-8", "replace")
    if total_bytes > len(data):
        text += f"\n... [truncated, {total_bytes} bytes total]"
    return text


class UnsafeOutputError(ValueError):
    """Raised when helper output is not a bounded regular file in the output directory."""


def _read_bounded_output(path: Path, root: Path, max_bytes: int) -> bytes:
    """Read a regular, non-symlink file inside ``root`` under a hard byte cap.

    The helper is untrusted: it must not be able to exfiltrate host files through
    links, special files or paths escaping the private output directory, and it
    must not make the parent allocate unbounded memory through a huge output.
    """
    try:
        link_stat = path.lstat()
    except OSError as exc:
        raise UnsafeOutputError(f"is missing or unreadable ({exc.__class__.__name__})") from exc
    if stat.S_ISLNK(link_stat.st_mode):
        raise UnsafeOutputError("is a symbolic link")
    if not stat.S_ISREG(link_stat.st_mode):
        raise UnsafeOutputError("is not a regular file")
    try:
        resolved = path.resolve(strict=True)
        root_resolved = root.resolve(strict=True)
    except OSError as exc:
        raise UnsafeOutputError(f"cannot be resolved ({exc.__class__.__name__})") from exc
    if not resolved.is_relative_to(root_resolved):
        raise UnsafeOutputError("is outside the private output directory")
    if link_stat.st_size > max_bytes:
        raise UnsafeOutputError(f"is {link_stat.st_size} bytes, over the {max_bytes}-byte limit")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise UnsafeOutputError(f"cannot be opened safely ({exc.__class__.__name__})") from exc
    try:
        opened_stat = os.fstat(fd)
        if not stat.S_ISREG(opened_stat.st_mode):
            raise UnsafeOutputError("is not a regular file")
        if opened_stat.st_size > max_bytes:
            raise UnsafeOutputError(
                f"is {opened_stat.st_size} bytes, over the {max_bytes}-byte limit"
            )
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = handle.read(max_bytes + 1)
    finally:
        os.close(fd)
    if len(data) > max_bytes:
        raise UnsafeOutputError(f"exceeds the {max_bytes}-byte limit")
    return data


def _platform_supported() -> bool:
    """Return True on platforms with verified process-tree containment (POSIX)."""
    return os.name == "posix"


def _terminate_process_tree(proc: subprocess.Popen[bytes], pgid: int | None = None) -> None:
    """Kill the helper and every descendant in its process group, then reap it."""
    target_pgid = proc.pid if pgid is None else pgid
    if os.name == "posix":
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(target_pgid, signal.SIGKILL)
    if proc.poll() is None:
        with contextlib.suppress(OSError):
            proc.kill()
        with contextlib.suppress(OSError):
            proc.wait()


def _join_drainers(threads: list[threading.Thread], deadline: float) -> None:
    """Join drain threads within ``deadline``."""
    for thread in threads:
        thread.join(max(0.0, deadline - time.monotonic()))


def _close_pipes(proc: subprocess.Popen[bytes]) -> None:
    for pipe in (proc.stdout, proc.stderr):
        if pipe is not None:
            with contextlib.suppress(OSError):
                pipe.close()


def _run_bounded(
    command: list[str],
    *,
    env: dict[str, str],
    timeout: float,
    limit_bytes: int = _MAX_CAPTURE_BYTES,
) -> tuple[int, str, str]:
    """Run ``command`` draining both pipes concurrently under a hard byte cap.

    Unlike ``subprocess.run(capture_output=True)``, which buffers a stream in
    full before any truncation, each pipe is read in fixed-size chunks and only
    the first ``limit_bytes`` are retained while the rest is discarded. Both
    streams are drained concurrently so the child can never block on a full
    pipe, and the retained memory is bounded regardless of child output.

    On all exits (normal return, early parent exit while descendants hold pipes,
    timeout, or ``BaseException`` such as ``CancelledError``), the entire POSIX
    process group is killed and reaped, reader threads are joined, and both
    pipes are closed.
    """
    if not _platform_supported():
        raise BinaryKitsUnavailableError(
            "BinaryKits.Zpl subprocess process-tree containment is currently verified on "
            "POSIX (Linux/macOS) only."
        )
    proc = subprocess.Popen(
        command,
        shell=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        start_new_session=True,
    )
    pgid = proc.pid
    assert proc.stdout is not None and proc.stderr is not None
    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []
    totals = {"stdout": 0, "stderr": 0}

    def drain(name: str, stream: Any, sink: list[bytes]) -> None:
        totals[name] = _drain_stream(stream, limit_bytes, sink)

    threads = [
        threading.Thread(target=drain, args=("stdout", proc.stdout, stdout_chunks), daemon=True),
        threading.Thread(target=drain, args=("stderr", proc.stderr, stderr_chunks), daemon=True),
    ]
    for thread in threads:
        thread.start()
    try:
        returncode = proc.wait(timeout=timeout)
    finally:
        try:
            _terminate_process_tree(proc, pgid)
            _join_drainers(threads, time.monotonic() + _DRAIN_JOIN_GRACE_SECONDS)
        finally:
            _close_pipes(proc)
            _join_drainers(threads, time.monotonic() + _DRAIN_JOIN_GRACE_SECONDS)
    return (
        returncode,
        _captured_text(stdout_chunks, totals["stdout"]),
        _captured_text(stderr_chunks, totals["stderr"]),
    )


def _repo_helper_dir() -> Path:
    # src/virtrig/printing/binarykits_backend.py -> repository root is 3 levels up
    # from this file's directory when running from a source checkout. When
    # installed from a wheel the scripts tree is absent and no candidate exists.
    return (
        Path(__file__).resolve().parents[3]
        / "scripts"
        / "app_compat"
        / "binarykits_zpl"
        / _HELPER_ASSEMBLY_NAME
    )


def _default_helper_candidates() -> tuple[Path, ...]:
    helper_dir = _repo_helper_dir()
    return (
        helper_dir / "bin" / "Release" / "net8.0" / f"{_HELPER_ASSEMBLY_NAME}.dll",
        helper_dir / "bin" / "Debug" / "net8.0" / f"{_HELPER_ASSEMBLY_NAME}.dll",
    )


def _project_assets_ready(helper: Path) -> bool:
    """Return True when a ``.csproj`` or project directory has restored NuGet assets."""
    project_dir = helper if helper.is_dir() else helper.parent
    return (project_dir / "obj" / "project.assets.json").is_file()


def _png_dimensions(png_bytes: bytes) -> tuple[int, int] | None:
    """Return ``(width_px, height_px)`` from a PNG IHDR chunk, or ``None`` if invalid."""
    if len(png_bytes) < 24 or png_bytes[:8] != _PNG_SIGNATURE:
        return None
    if png_bytes[12:16] != b"IHDR":
        return None
    width_px, height_px = struct.unpack(">II", png_bytes[16:24])
    return width_px, height_px


def _completeness(diagnostics: list[RenderDiagnostic], page_count: int) -> RenderCompleteness:
    if any(d.severity == DiagnosticSeverity.ERROR for d in diagnostics) or page_count == 0:
        return RenderCompleteness.FAILED
    if any(d.code in _PARTIAL_CODES for d in diagnostics):
        return RenderCompleteness.PARTIAL
    return RenderCompleteness.COMPLETE


def _clean_subprocess_env(
    *, gc_heap_hard_limit_bytes: int = _DEFAULT_GC_HEAP_HARD_LIMIT_BYTES
) -> dict[str, str]:
    """Return a minimal child environment with a CoreCLR GC heap ceiling."""
    clean = {k: v for k, v in os.environ.items() if k.lower() in _CHILD_ENV_ALLOWLIST}
    clean["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
    clean["DOTNET_NOLOGO"] = "1"
    clean["DOTNET_SKIP_FIRST_TIME_EXPERIENCE"] = "1"
    # CoreCLR parses DOTNET_GCHeapHardLimit as hexadecimal bytes; this puts a
    # runtime-enforced ceiling on managed allocations inside Draw()/DrawPdf().
    clean["DOTNET_GCHeapHardLimit"] = format(max(64 * 1024 * 1024, gc_heap_hard_limit_bytes), "x")
    return clean


class BinaryKitsZplBackend:
    """Subprocess-isolated external ZPL II renderer backed by BinaryKits.Zpl.Viewer.

    Implements the :class:`RenderBackend` protocol. Missing ``dotnet`` SDK or
    an unbuilt helper yields a ``FAILED`` result with an actionable
    diagnostic (see :meth:`unavailable_reason` / :meth:`ensure_available`)
    instead of raising, so standard ``virtrig`` / ``virtrig[printing]``
    users are unaffected unless they opt into this backend explicitly.
    """

    backend_name: str = "binarykits-zpl"
    language: str = "zpl"

    def __init__(
        self,
        *,
        helper_path: str | Path | None = None,
        dotnet_executable: str | None = None,
    ) -> None:
        self._helper_path = Path(helper_path) if helper_path is not None else None
        self._dotnet_executable = dotnet_executable

    # -- availability -----------------------------------------------------

    def _resolve_dotnet(self) -> str | None:
        explicit = self._dotnet_executable or os.environ.get(BINARYKITS_DOTNET_ENV_VAR)
        if explicit:
            if os.sep in explicit or Path(explicit).suffix:
                return explicit
            return shutil.which(explicit) or explicit
        return shutil.which("dotnet")

    def _resolve_helper(self) -> Path | None:
        explicit = self._helper_path or (
            Path(os.environ[BINARYKITS_HELPER_ENV_VAR])
            if os.environ.get(BINARYKITS_HELPER_ENV_VAR)
            else None
        )
        if explicit is not None:
            return explicit if explicit.exists() else None
        for candidate in _default_helper_candidates():
            if candidate.exists():
                return candidate
        return None

    def _helper_requires_dotnet(self, helper: Path) -> bool:
        return helper.suffix in (".dll", ".csproj") or helper.is_dir()

    def _unavailability(self) -> tuple[str, str] | None:
        """Return ``(diagnostic_code, actionable_message)`` or ``None`` when usable."""
        if not _platform_supported():
            return (
                "BINARYKITS_UNSUPPORTED_PLATFORM",
                "BinaryKits.Zpl subprocess process-tree containment is currently verified on "
                "POSIX (Linux/macOS) only; the optional BinaryKits backend is unavailable on "
                "this platform. The built-in PillowZplBackend works on all platforms.",
            )
        helper = self._resolve_helper()
        if helper is None:
            configured = self._helper_path or os.environ.get(BINARYKITS_HELPER_ENV_VAR)
            detail = (
                f"configured helper {configured!r} does not exist"
                if configured
                else "no built BinaryKits helper was found"
            )
            return (
                "BINARYKITS_HELPER_MISSING",
                f"BinaryKits.Zpl helper unavailable: {detail}. Build it with "
                f"`dotnet build -c Release scripts/app_compat/binarykits_zpl/"
                f"{_HELPER_ASSEMBLY_NAME}` (NuGet restore of the pinned "
                f"BinaryKits.Zpl.Viewer {BINARYKITS_VIEWER_VERSION} may use the "
                f"network once), or set {BINARYKITS_HELPER_ENV_VAR} to a built "
                f"{_HELPER_ASSEMBLY_NAME}.dll / executable.",
            )
        if (helper.suffix == ".csproj" or helper.is_dir()) and not _project_assets_ready(helper):
            return (
                "BINARYKITS_HELPER_MISSING",
                f"BinaryKits.Zpl project {helper!r} has not been restored/built yet "
                "(missing obj/project.assets.json). Provision it explicitly with "
                f"`dotnet build -c Release scripts/app_compat/binarykits_zpl/"
                f"{_HELPER_ASSEMBLY_NAME}` before rendering.",
            )
        if self._helper_requires_dotnet(helper) and self._resolve_dotnet() is None:
            return (
                "BINARYKITS_DOTNET_MISSING",
                "The .NET SDK (`dotnet`) was not found on PATH. Install .NET 8 SDK "
                "(https://dotnet.microsoft.com/download) or set "
                f"{BINARYKITS_DOTNET_ENV_VAR} to the dotnet executable. The "
                "built-in PillowZplBackend does not need .NET.",
            )
        return None

    def unavailable_reason(self) -> str | None:
        """Return an actionable reason the backend cannot run, or ``None`` if usable."""
        unavailability = self._unavailability()
        return unavailability[1] if unavailability is not None else None

    def is_available(self) -> bool:
        """Return True when both the helper and (when required) ``dotnet`` are usable."""
        return self._unavailability() is None

    def ensure_available(self) -> None:
        """Raise :class:`BinaryKitsUnavailableError` with an actionable message if unusable."""
        unavailability = self._unavailability()
        if unavailability is not None:
            raise BinaryKitsUnavailableError(unavailability[1])

    # -- subprocess plumbing ------------------------------------------------

    def _build_command(
        self,
        *,
        dotnet: str | None,
        helper: Path,
        input_path: Path,
        output_dir: Path,
        media: MediaConfig,
        include_pdf: bool,
        limits: SecurityLimits,
    ) -> list[str]:
        page_bytes = limits.max_pixels * 4 + _MAX_PAGE_OVERHEAD_BYTES
        total_bytes = limits.max_total_pixels_per_job * 4 + _MAX_MANIFEST_BYTES
        rounded_dpmm = max(1, round(media.dots_per_mm))
        max_width_px = min(
            _MAX_DIMENSION_PX,
            max(media.width_dots, round(media.effective_width_mm * rounded_dpmm)),
        )
        max_height_px = min(
            _MAX_DIMENSION_PX,
            max(media.height_dots, round(media.effective_height_mm * rounded_dpmm)),
        )
        helper_args = [
            "--input",
            str(input_path),
            "--output-dir",
            str(output_dir),
            "--width-mm",
            str(media.effective_width_mm),
            "--height-mm",
            str(media.effective_height_mm),
            "--dpmm",
            format(media.dots_per_mm, ".6g"),
            "--max-input-bytes",
            str(limits.max_job_bytes),
            "--max-pages",
            str(limits.max_pages_per_job),
            "--max-pixels",
            str(limits.max_pixels),
            "--max-total-pixels",
            str(limits.max_total_pixels_per_job),
            "--max-width-px",
            str(max_width_px),
            "--max-height-px",
            str(max_height_px),
            "--max-elements",
            str(limits.max_elements_per_page),
            "--max-output-bytes",
            str(page_bytes),
            "--max-total-output-bytes",
            str(total_bytes),
        ]
        if include_pdf:
            helper_args.append("--pdf")
        if helper.is_dir():
            project = helper / _HELPER_PROJECT_NAME
            # --no-restore guarantees rendering itself never touches the network.
            return [
                dotnet or "",
                "run",
                "--project",
                str(project),
                "--no-restore",
                "--",
                *helper_args,
            ]
        if helper.suffix == ".dll":
            return [dotnet or "", str(helper), *helper_args]
        if helper.suffix == ".csproj":
            return [
                dotnet or "",
                "run",
                "--project",
                str(helper),
                "--no-restore",
                "--",
                *helper_args,
            ]
        return [str(helper), *helper_args]

    # -- RenderBackend protocol ----------------------------------------------

    def render(
        self,
        raw_bytes: bytes,
        media: MediaConfig,
        *,
        limits: SecurityLimits | None = None,
        include_pdf: bool = False,
        include_svg: bool = False,
    ) -> tuple[list[RenderedPage], list[RenderDiagnostic], RenderCompleteness, int]:
        sec = limits or SecurityLimits()

        if len(raw_bytes) > sec.max_job_bytes:
            return (
                [],
                [
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="JOB_TOO_LARGE",
                        message=(
                            f"ZPL job size {len(raw_bytes)} bytes exceeds "
                            f"max_job_bytes ({sec.max_job_bytes})."
                        ),
                    )
                ],
                RenderCompleteness.FAILED,
                1,
            )

        parsed = parse_zpl(raw_bytes, limits=sec)
        diagnostics: list[RenderDiagnostic] = list(parsed.diagnostics)
        if not parsed.labels:
            if not diagnostics:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="EMPTY_ZPL",
                        message="No complete ZPL labels (^XA...^XZ) were found.",
                    )
                )
            return [], diagnostics, RenderCompleteness.FAILED, 1

        total_copies = max((label.copies for label in parsed.labels), default=1)
        expected_dims: list[tuple[int, int]] = []
        for label in parsed.labels:
            est_w = label.print_width_dots or media.width_dots
            est_h = label.label_length_dots or media.height_dots
            expected_dims.append((est_w, est_h))
            if est_w * est_h > sec.max_pixels:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="RASTER_TOO_LARGE",
                        message=(
                            f"Requested label raster {est_w}x{est_h} exceeds "
                            f"max_pixels ({sec.max_pixels})."
                        ),
                    )
                )
                return [], diagnostics, RenderCompleteness.FAILED, total_copies

        # Preflight the actual canvas and label count the helper would render:
        # BinaryKits always draws the full media size, regardless of ^PW/^LL.
        canvas_w, canvas_h = media.width_dots, media.height_dots
        canvas_px = canvas_w * canvas_h
        if canvas_px > sec.max_pixels:
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="RASTER_TOO_LARGE",
                    message=(
                        f"Requested label canvas {canvas_w}x{canvas_h} exceeds "
                        f"max_pixels ({sec.max_pixels})."
                    ),
                )
            )
            return [], diagnostics, RenderCompleteness.FAILED, total_copies
        if any(d.code == "PAGE_LIMIT_EXCEEDED" for d in diagnostics):
            return [], diagnostics, RenderCompleteness.FAILED, total_copies
        if canvas_px * len(parsed.labels) > sec.max_total_pixels_per_job:
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code="MAX_TOTAL_PIXELS_EXCEEDED",
                    message=(
                        f"Cumulative label pixels ({canvas_px * len(parsed.labels)}) "
                        f"exceed max_total_pixels_per_job ({sec.max_total_pixels_per_job})."
                    ),
                )
            )
            return [], diagnostics, RenderCompleteness.FAILED, total_copies

        unavailability = self._unavailability()
        if unavailability is not None:
            code, message = unavailability
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.ERROR,
                    code=code,
                    message=message,
                )
            )
            return [], diagnostics, RenderCompleteness.FAILED, total_copies

        helper = self._resolve_helper()
        # _unavailability() above guarantees the helper exists at this point.
        assert helper is not None
        dotnet = self._resolve_dotnet() if self._helper_requires_dotnet(helper) else None

        t_start = time.monotonic()
        pages: list[RenderedPage] = []
        with tempfile.TemporaryDirectory(prefix="virtrig-binarykits-") as tmp_str:
            tmp = Path(tmp_str)
            if os.name != "nt":
                with contextlib.suppress(OSError):
                    os.chmod(tmp, 0o700)
            input_path = tmp / "input.zpl"
            output_dir = tmp / "out"
            output_dir.mkdir(parents=True, exist_ok=True)
            input_path.write_bytes(raw_bytes)
            command = self._build_command(
                dotnet=dotnet,
                helper=helper,
                input_path=input_path,
                output_dir=output_dir,
                media=media,
                include_pdf=include_pdf,
                limits=sec,
            )
            try:
                returncode, stdout_text, stderr_text = _run_bounded(
                    command,
                    env=_clean_subprocess_env(),
                    timeout=sec.max_render_seconds,
                )
            except subprocess.TimeoutExpired:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="RENDER_TIMEOUT",
                        message=(
                            f"BinaryKits helper exceeded max_render_seconds "
                            f"({sec.max_render_seconds}s) and was terminated."
                        ),
                    )
                )
                return [], diagnostics, RenderCompleteness.FAILED, total_copies
            except OSError as exc:
                code = (
                    "BINARYKITS_DOTNET_MISSING" if dotnet is not None else "BINARYKITS_HELPER_ERROR"
                )
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code=code,
                        message=(
                            f"Failed to execute BinaryKits helper {command[0]!r}: {exc}. "
                            "Ensure the .NET 8 SDK and the built helper are installed "
                            f"(see {BINARYKITS_HELPER_ENV_VAR})."
                        ),
                    )
                )
                return [], diagnostics, RenderCompleteness.FAILED, total_copies

            if returncode != 0:
                stderr_excerpt = _truncate(stderr_text)
                stdout_excerpt = _truncate(stdout_text)
                excerpt = stderr_excerpt or stdout_excerpt
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="BINARYKITS_HELPER_ERROR",
                        message=(f"BinaryKits helper exited ({returncode}): {excerpt}"),
                    )
                )
                return [], diagnostics, RenderCompleteness.FAILED, total_copies

            manifest_path = output_dir / "manifest.json"
            try:
                manifest_raw = _read_bounded_output(manifest_path, output_dir, _MAX_MANIFEST_BYTES)
            except UnsafeOutputError as exc:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="BINARYKITS_HELPER_ERROR",
                        message=f"BinaryKits helper manifest {exc}.",
                    )
                )
                return [], diagnostics, RenderCompleteness.FAILED, total_copies
            try:
                # utf-8-sig tolerates a BOM from .NET's Encoding.UTF8 writers.
                manifest: Any = json.loads(manifest_raw.decode("utf-8-sig"))
            except ValueError as exc:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="BINARYKITS_HELPER_ERROR",
                        message=f"BinaryKits helper manifest is unreadable: {exc}",
                    )
                )
                return [], diagnostics, RenderCompleteness.FAILED, total_copies

            label_entries = manifest.get("labels") if isinstance(manifest, dict) else None
            if not isinstance(label_entries, list) or not label_entries:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.ERROR,
                        code="BINARYKITS_HELPER_ERROR",
                        message="BinaryKits helper manifest contains no labels.",
                    )
                )
                return [], diagnostics, RenderCompleteness.FAILED, total_copies

            if len(label_entries) > sec.max_pages_per_job:
                diagnostics.append(
                    RenderDiagnostic(
                        severity=DiagnosticSeverity.WARNING,
                        code="PAGE_LIMIT_EXCEEDED",
                        message=(
                            f"BinaryKits helper returned {len(label_entries)} labels; "
                            f"truncated to max_pages_per_job ({sec.max_pages_per_job})."
                        ),
                    )
                )
                label_entries = label_entries[: sec.max_pages_per_job]

            cumulative_pixels = 0
            cumulative_bytes = 0
            max_page_bytes = sec.max_pixels * 4 + _MAX_PAGE_OVERHEAD_BYTES
            max_total_bytes = sec.max_total_pixels_per_job * 4 + _MAX_MANIFEST_BYTES
            for index, entry in enumerate(label_entries):
                if time.monotonic() - t_start > sec.max_render_seconds:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="RENDER_TIMEOUT",
                            message=(
                                f"Post-processing exceeded max_render_seconds "
                                f"({sec.max_render_seconds}s)."
                            ),
                        )
                    )
                    break
                if not isinstance(entry, dict):
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="BINARYKITS_HELPER_ERROR",
                            message=f"BinaryKits manifest label {index} is malformed.",
                        )
                    )
                    break
                png_name = entry.get("file")
                if not isinstance(png_name, str) or Path(png_name).name != png_name:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="BINARYKITS_HELPER_ERROR",
                            message=(
                                f"BinaryKits manifest label {index} names a file "
                                f"outside the output directory: {png_name!r}."
                            ),
                        )
                    )
                    break
                png_path = output_dir / png_name
                try:
                    png_bytes = _read_bounded_output(png_path, output_dir, max_page_bytes)
                except UnsafeOutputError as exc:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="RENDER_OUTPUT_TOO_LARGE",
                            message=(
                                f"BinaryKits output for label {index} {exc} "
                                f"(per-page byte limit {max_page_bytes} B)."
                            ),
                        )
                    )
                    break
                if cumulative_bytes + len(png_bytes) > max_total_bytes:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="RENDER_OUTPUT_TOO_LARGE",
                            message=(
                                f"Cumulative BinaryKits output bytes "
                                f"({cumulative_bytes + len(png_bytes)}) exceed the "
                                f"total byte limit ({max_total_bytes} B)."
                            ),
                        )
                    )
                    break
                cumulative_bytes += len(png_bytes)
                dims = _png_dimensions(png_bytes)
                if dims is None:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="BINARYKITS_HELPER_ERROR",
                            message=f"BinaryKits output for label {index} is not a PNG.",
                        )
                    )
                    break
                width_px, height_px = dims
                if width_px * height_px > sec.max_pixels:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="RASTER_TOO_LARGE",
                            message=(
                                f"BinaryKits label {index} raster {width_px}x{height_px} "
                                f"exceeds max_pixels ({sec.max_pixels})."
                            ),
                        )
                    )
                    break
                if cumulative_pixels + width_px * height_px > sec.max_total_pixels_per_job:
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.ERROR,
                            code="MAX_TOTAL_PIXELS_EXCEEDED",
                            message=(
                                f"Cumulative BinaryKits pixels "
                                f"({cumulative_pixels + width_px * height_px}) exceed "
                                f"max_total_pixels_per_job "
                                f"({sec.max_total_pixels_per_job})."
                            ),
                        )
                    )
                    break
                cumulative_pixels += width_px * height_px

                exp_w, exp_h = (
                    expected_dims[index] if index < len(expected_dims) else expected_dims[-1]
                )
                if (width_px, height_px) != (exp_w, exp_h):
                    diagnostics.append(
                        RenderDiagnostic(
                            severity=DiagnosticSeverity.WARNING,
                            code="BINARYKITS_DIMENSION_MISMATCH",
                            message=(
                                f"BinaryKits label {index} raster is "
                                f"{width_px}x{height_px}, expected {exp_w}x{exp_h} "
                                "from media/^PW/^LL. BinaryKits rounds dpmm to an "
                                "integer; use an explicit dpmm MediaConfig "
                                "(e.g. 8 or 12 dpmm) for exact cross-renderer parity."
                            ),
                        )
                    )

                pdf_bytes: bytes | None = None
                if include_pdf:
                    pdf_name = entry.get("pdf_file")
                    pdf_path = (
                        output_dir / pdf_name
                        if isinstance(pdf_name, str) and Path(pdf_name).name == pdf_name
                        else None
                    )
                    if pdf_path is not None:
                        try:
                            candidate = _read_bounded_output(pdf_path, output_dir, max_page_bytes)
                        except UnsafeOutputError:
                            candidate = None
                        if candidate is not None and candidate.startswith(b"%PDF"):
                            if cumulative_bytes + len(candidate) > max_total_bytes:
                                diagnostics.append(
                                    RenderDiagnostic(
                                        severity=DiagnosticSeverity.ERROR,
                                        code="RENDER_OUTPUT_TOO_LARGE",
                                        message=(
                                            f"Cumulative BinaryKits output bytes "
                                            f"({cumulative_bytes + len(candidate)}) exceed "
                                            f"the total byte limit ({max_total_bytes} B)."
                                        ),
                                    )
                                )
                                break
                            pdf_bytes = candidate
                            cumulative_bytes += len(candidate)
                    if pdf_bytes is None:
                        diagnostics.append(
                            RenderDiagnostic(
                                severity=DiagnosticSeverity.WARNING,
                                code="BINARYKITS_PDF_MISSING",
                                message=(
                                    f"BinaryKits label {index} PDF output missing "
                                    "or invalid; returning PNG only."
                                ),
                            )
                        )

                extracted: tuple[str, ...] = ()
                if index < len(parsed.labels):
                    texts: list[str] = []
                    for elem in parsed.labels[index].elements:
                        if isinstance(elem, ZplTextElement):
                            texts.append(elem.text)
                        elif isinstance(elem, ZplBarcodeElement):
                            texts.append(elem.data)
                    extracted = tuple(texts)

                pages.append(
                    RenderedPage(
                        page_index=index,
                        width_px=width_px,
                        height_px=height_px,
                        dpi=media.effective_dpi,
                        width_mm=media.dots_to_mm(width_px),
                        height_mm=media.dots_to_mm(height_px),
                        png_bytes=png_bytes,
                        pdf_bytes=pdf_bytes,
                        extracted_texts=extracted,
                    )
                )

        if include_svg and pages:
            diagnostics.append(
                RenderDiagnostic(
                    severity=DiagnosticSeverity.WARNING,
                    code="BINARYKITS_SVG_UNSUPPORTED",
                    message=(
                        "BinaryKits.Zpl helper renders PNG (and optionally PDF) "
                        "only; SVG output is available from PillowZplBackend."
                    ),
                )
            )

        completeness = _completeness(diagnostics, len(pages))
        return pages, diagnostics, completeness, total_copies


def binarykits_available(
    *,
    helper_path: str | Path | None = None,
    dotnet_executable: str | None = None,
) -> bool:
    """Return True when a BinaryKits backend with these settings could render."""
    return BinaryKitsZplBackend(
        helper_path=helper_path, dotnet_executable=dotnet_executable
    ).is_available()
