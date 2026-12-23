"""Tests for the optional external BinaryKits.Zpl (.NET) reference backend.

The ``subprocess.run`` boundary is mocked so these tests run in ordinary CI
without a .NET SDK. A live cross-renderer parity test is available on an
opt-in basis via ``VIRTRIG_BINARYKITS_LIVE=1`` after provisioning the pinned
helper (see ``scripts/app_compat/binarykits_zpl/README.md``).
"""

from __future__ import annotations

import asyncio
import json
import os
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from scripts.app_compat.binarykits_zpl import binarykits_backend as bk_mod
from scripts.app_compat.binarykits_zpl.binarykits_backend import (
    BINARYKITS_DOTNET_ENV_VAR,
    BINARYKITS_HELPER_ENV_VAR,
    BinaryKitsUnavailableError,
    BinaryKitsZplBackend,
    binarykits_available,
)

from virtrig.printing.models import RenderCompleteness, SecurityLimits

SIMPLE_ZPL = (
    b"^XA^CI28^FO10,10^A0N,20,20^FDHELLO-BK^FS^BY2,2,60^FO10,50^BCN,60,Y,N,N^FDBATCH-0419^FS^XZ"
)


@pytest.fixture(autouse=True)
def _clean_binarykits_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(BINARYKITS_HELPER_ENV_VAR, raising=False)
    monkeypatch.delenv(BINARYKITS_DOTNET_ENV_VAR, raising=False)


def _png_header(width_px: int, height_px: int) -> bytes:
    ihdr_data = struct.pack(">IIBBBBB", width_px, height_px, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr_data))
        + b"IHDR"
        + ihdr_data
        + b"\x00\x00\x00\x00"
    )


def _fake_backend(tmp_path: Path) -> BinaryKitsZplBackend:
    helper = tmp_path / "VirtrigBinaryKitsHelper.dll"
    helper.write_bytes(b"fake-helper")
    return BinaryKitsZplBackend(helper_path=helper, dotnet_executable="/fake/dotnet")


def _padded_png(width_px: int, height_px: int, total_bytes: int) -> bytes:
    header = _png_header(width_px, height_px)
    if total_bytes < len(header):
        raise ValueError("total_bytes is smaller than the PNG header")
    return header + b"\x00" * (total_bytes - len(header))


def _install_fake_run(
    monkeypatch: pytest.MonkeyPatch,
    *,
    width_delta: int = 0,
    height_delta: int = 0,
    huge: bool = False,
    fail_rc: int = 0,
    stderr: str = "",
    raise_timeout: bool = False,
    write_pdf: bool = False,
) -> list[tuple[list[str], dict[str, Any]]]:
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> tuple[int, str, str]:
        calls.append((list(cmd), dict(kwargs)))
        if raise_timeout:
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=float(kwargs.get("timeout") or 0))
        if fail_rc != 0:
            return fail_rc, "", stderr
        out_dir = Path(cmd[cmd.index("--output-dir") + 1])
        width_mm = float(cmd[cmd.index("--width-mm") + 1])
        height_mm = float(cmd[cmd.index("--height-mm") + 1])
        dpmm = float(cmd[cmd.index("--dpmm") + 1])
        if huge:
            width_px, height_px = 10000, 10000
        else:
            width_px = round(width_mm * dpmm) + width_delta
            height_px = round(height_mm * dpmm) + height_delta
        (out_dir / "label-000.png").write_bytes(_png_header(width_px, height_px))
        entry: dict[str, Any] = {
            "file": "label-000.png",
            "width_px": width_px,
            "height_px": height_px,
        }
        if "--pdf" in cmd:
            (out_dir / "label-000.pdf").write_bytes(b"%PDF-1.4 fake-helper-pdf")
            entry["pdf_file"] = "label-000.pdf"
        (out_dir / "manifest.json").write_text(
            json.dumps({"viewer_version": "1.3.1", "labels": [entry]}), encoding="utf-8"
        )
        _ = write_pdf
        return 0, "", ""

    monkeypatch.setattr(bk_mod, "_run_bounded", fake_run)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    return calls


def test_mocked_render_success_shell_false_timeout_and_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    calls = _install_fake_run(monkeypatch)
    monkeypatch.setenv("http_proxy", "https://proxy.invalid")
    monkeypatch.setenv("HTTPS_PROXY", "https://proxy.invalid")
    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    media = MediaConfig.preset("50x70", dpmm=8.0)
    limits = SecurityLimits(max_render_seconds=3.5)

    pages, diags, comp, copies = backend.render(SIMPLE_ZPL, media, limits=limits)

    assert comp == RenderCompleteness.COMPLETE
    assert copies == 1
    assert len(pages) == 1
    assert (pages[0].width_px, pages[0].height_px) == (400, 560)
    assert pages[0].png_bytes.startswith(b"\x89PNG")
    assert "HELLO-BK" in pages[0].extracted_texts
    assert "BATCH-0419" in pages[0].extracted_texts
    assert not [d for d in diags if d.severity.value == "error"]

    cmd, kwargs = calls[0]
    assert kwargs["timeout"] == 3.5
    assert cmd[0] == "/fake/dotnet"
    assert cmd[1].endswith("VirtrigBinaryKitsHelper.dll")
    for flag in ("--input", "--output-dir", "--width-mm", "--height-mm", "--dpmm"):
        assert flag in cmd
    env = kwargs["env"]
    assert not any(k.lower() in ("http_proxy", "https_proxy") for k in env)
    assert env["DOTNET_CLI_TELEMETRY_OPTOUT"] == "1"

    output_dir = Path(cmd[cmd.index("--output-dir") + 1])
    assert not output_dir.exists(), "temporary output directory must be cleaned up"


def test_mocked_render_include_pdf_and_copies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    _install_fake_run(monkeypatch, write_pdf=True)
    backend = _fake_backend(tmp_path)
    media = MediaConfig.preset("40x30", dpmm=12.0)
    zpl = SIMPLE_ZPL.replace(b"^XZ", b"^PQ3^XZ")

    pages, _, comp, copies = backend.render(zpl, media, include_pdf=True)

    assert comp == RenderCompleteness.COMPLETE
    assert copies == 3
    assert (pages[0].width_px, pages[0].height_px) == (480, 360)
    assert pages[0].pdf_bytes is not None
    assert pages[0].pdf_bytes.startswith(b"%PDF")


def test_missing_dotnet_is_actionable_and_never_calls_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    calls = _install_fake_run(monkeypatch)
    monkeypatch.setattr(
        "scripts.app_compat.binarykits_zpl.binarykits_backend.shutil.which", lambda _name: None
    )
    helper = tmp_path / "VirtrigBinaryKitsHelper.dll"
    helper.write_bytes(b"fake-helper")
    backend = BinaryKitsZplBackend(helper_path=helper)

    assert not backend.is_available()
    assert not binarykits_available(helper_path=helper)
    reason = backend.unavailable_reason()
    assert reason is not None and "dotnet" in reason.lower()
    with pytest.raises(BinaryKitsUnavailableError, match="dotnet"):
        backend.ensure_available()

    media = MediaConfig.preset("50x70", dpmm=8.0)
    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media)
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    assert any(d.code == "BINARYKITS_DOTNET_MISSING" for d in diags)
    assert any(BINARYKITS_DOTNET_ENV_VAR in d.message for d in diags)
    assert calls == []


def test_missing_helper_is_actionable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from virtrig.printing import MediaConfig

    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    backend = BinaryKitsZplBackend(
        helper_path=tmp_path / "no-such-helper.dll",
        dotnet_executable="/fake/dotnet",
    )
    reason = backend.unavailable_reason()
    assert reason is not None
    assert "dotnet build" in reason
    assert BINARYKITS_HELPER_ENV_VAR in reason

    media = MediaConfig.preset("50x70", dpmm=8.0)
    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media)
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    assert any(d.code == "BINARYKITS_HELPER_MISSING" for d in diags)


def test_unrestored_project_is_not_discovered_or_marked_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    project_dir = tmp_path / "VirtrigBinaryKitsHelper"
    project_dir.mkdir()
    csproj = project_dir / "VirtrigBinaryKitsHelper.csproj"
    csproj.write_text("<Project />", encoding="utf-8")

    # Default discovery must only accept built DLLs, never an unbuilt .csproj.
    monkeypatch.setattr(bk_mod, "_repo_helper_dir", lambda: project_dir)
    default_backend = BinaryKitsZplBackend(dotnet_executable="/fake/dotnet")
    assert default_backend._resolve_helper() is None
    assert not default_backend.is_available()

    # Even an explicit .csproj path must require obj/project.assets.json so
    # dotnet run --no-restore cannot fail with NETSDK1004 on a fresh checkout.
    explicit_backend = BinaryKitsZplBackend(helper_path=csproj, dotnet_executable="/fake/dotnet")
    assert not explicit_backend.is_available()
    reason = explicit_backend.unavailable_reason()
    assert reason is not None and "project.assets.json" in reason

    assets = project_dir / "obj" / "project.assets.json"
    assets.parent.mkdir(parents=True)
    assets.write_text("{}", encoding="utf-8")
    assert explicit_backend.is_available()


def test_unsupported_platform_reports_unavailable_and_blocks_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: False)
    backend = _fake_backend(tmp_path)
    assert not backend.is_available()
    reason = backend.unavailable_reason()
    assert reason is not None and "posix" in reason.lower()

    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, MediaConfig.preset("50x70", dpmm=8.0))
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    assert any(d.code == "BINARYKITS_UNSUPPORTED_PLATFORM" for d in diags)

    with pytest.raises(BinaryKitsUnavailableError, match="POSIX"):
        bk_mod._run_bounded([sys.executable, "-c", "pass"], env=dict(os.environ), timeout=5.0)


def test_max_job_bytes_precheck_never_calls_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    calls = _install_fake_run(monkeypatch)
    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    media = MediaConfig.preset("50x70", dpmm=8.0)
    limits = SecurityLimits(max_job_bytes=2048)
    oversized = b"^XA" + b"A" * 4096 + b"^XZ"

    pages, diags, comp, _ = backend.render(oversized, media, limits=limits)
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    assert any(d.code == "JOB_TOO_LARGE" for d in diags)
    assert calls == []


def test_max_pixels_enforced_after_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    _install_fake_run(monkeypatch, huge=True)
    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    media = MediaConfig.preset("50x70", dpmm=8.0)

    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media)
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    assert any(d.code == "RASTER_TOO_LARGE" for d in diags)


def test_helper_timeout_uses_limits_max_render_seconds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    calls = _install_fake_run(monkeypatch, raise_timeout=True)
    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    media = MediaConfig.preset("50x70", dpmm=8.0)
    limits = SecurityLimits(max_render_seconds=2.5)

    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media, limits=limits)
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    assert any(d.code == "RENDER_TIMEOUT" for d in diags)
    assert calls[0][1]["timeout"] == 2.5


def test_helper_nonzero_exit_bounds_stderr_excerpt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    _install_fake_run(monkeypatch, fail_rc=3, stderr="E" * 50_000)
    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    media = MediaConfig.preset("50x70", dpmm=8.0)

    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media)
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    helper_diags = [d for d in diags if d.code == "BINARYKITS_HELPER_ERROR"]
    assert helper_diags
    assert len(helper_diags[0].message) < 9000
    assert "truncated" in helper_diags[0].message


@pytest.mark.skipif(os.name != "posix", reason="POSIX subprocess containment")
def test_pipe_capture_bounded_while_draining_both_streams(tmp_path: Path) -> None:
    """The maintainer's repro: 65,536 chars on each stream then exit 1 (no coreutils dependency)."""
    from virtrig.printing import MediaConfig

    helper = tmp_path / "noisy-helper"
    helper.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        "sys.stdout.write('1' * 65536)\n"
        "sys.stderr.write('2' * 65536)\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    helper.chmod(0o755)
    backend = BinaryKitsZplBackend(helper_path=helper)

    pages, diags, comp, _ = backend.render(
        b"^XA^FO10,10^GB50,40,2^FS^XZ", MediaConfig.preset("50x70", dpmm=8)
    )

    assert pages == []
    assert comp == RenderCompleteness.FAILED
    errors = [d for d in diags if d.code == "BINARYKITS_HELPER_ERROR"]
    assert errors
    assert "truncated" in errors[0].message
    assert len(errors[0].message) < 9000


@pytest.mark.skipif(os.name == "nt", reason="POSIX subprocess semantics")
def test_run_bounded_caps_each_stream_hard() -> None:
    code = (
        "import sys; "
        "sys.stdout.write('a' * 1_000_000); "
        "sys.stderr.write('b' * 1_000_000); "
        "sys.exit(1)"
    )
    returncode, stdout, stderr = bk_mod._run_bounded(
        [sys.executable, "-c", code], env=dict(os.environ), timeout=60
    )

    assert returncode == 1
    assert stdout.startswith("a")
    assert stderr.startswith("b")
    assert "truncated" in stdout
    assert "truncated" in stderr
    assert len(stdout.encode("utf-8")) <= bk_mod._MAX_CAPTURE_BYTES + 100
    assert len(stderr.encode("utf-8")) <= bk_mod._MAX_CAPTURE_BYTES + 100


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlinks")
def test_output_symlinks_are_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from virtrig.printing import MediaConfig

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "page.png").write_bytes(_png_header(400, 560))
    (outside / "page.pdf").write_bytes(b"%PDF-1.4 outside")
    (outside / "manifest.json").write_text(json.dumps({"labels": [{"file": "page.png"}]}))

    def run_with(kind: str) -> Any:
        def fake_run(cmd: list[str], **kwargs: Any) -> tuple[int, str, str]:
            out_dir = Path(cmd[cmd.index("--output-dir") + 1])
            if kind == "manifest":
                (out_dir / "manifest.json").symlink_to(outside / "manifest.json")
            else:
                entry: dict[str, Any] = {"file": "page.png"}
                if kind == "png":
                    (out_dir / "page.png").symlink_to(outside / "page.png")
                else:
                    (out_dir / "page.png").write_bytes(_png_header(400, 560))
                if kind == "pdf":
                    (out_dir / "page.pdf").symlink_to(outside / "page.pdf")
                    entry["pdf_file"] = "page.pdf"
                (out_dir / "manifest.json").write_text(json.dumps({"labels": [entry]}))
            return 0, "", ""

        return fake_run

    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    media = MediaConfig.preset("50x70", dpmm=8.0)
    for kind in ("manifest", "png", "pdf"):
        monkeypatch.setattr(bk_mod, "_run_bounded", run_with(kind))
        pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media, include_pdf=True)
        if kind == "manifest":
            assert pages == []
            assert comp == RenderCompleteness.FAILED
            assert any(d.code == "BINARYKITS_HELPER_ERROR" for d in diags)
        elif kind == "png":
            assert pages == []
            assert comp == RenderCompleteness.FAILED
            assert any(d.code == "RENDER_OUTPUT_TOO_LARGE" for d in diags)
        else:
            assert len(pages) == 1
            assert pages[0].pdf_bytes is None
            assert any(d.code == "BINARYKITS_PDF_MISSING" for d in diags)


def test_output_byte_caps_enforced_before_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    monkeypatch.setattr(bk_mod, "_MAX_PAGE_OVERHEAD_BYTES", 0)
    monkeypatch.setattr(bk_mod, "_MAX_MANIFEST_BYTES", 1024)
    media = MediaConfig(name="tiny", width_mm=10.0, height_mm=10.0, dpmm=8.0)
    limits = SecurityLimits(max_pixels=10_000, max_total_pixels_per_job=12_800)
    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)

    def run_with(png_sizes: list[int], pdf_size: int = 0) -> Any:
        def fake_run(cmd: list[str], **kwargs: Any) -> tuple[int, str, str]:
            out_dir = Path(cmd[cmd.index("--output-dir") + 1])
            entries = []
            for i, size in enumerate(png_sizes):
                name = f"label-{i:03d}.png"
                (out_dir / name).write_bytes(_padded_png(80, 80, size))
                entry: dict[str, Any] = {"file": name}
                if pdf_size:
                    pdf_name = f"label-{i:03d}.pdf"
                    data = b"%PDF-1.4 " + b"x" * max(0, pdf_size - 9)
                    (out_dir / pdf_name).write_bytes(data[:pdf_size])
                    entry["pdf_file"] = pdf_name
                entries.append(entry)
            (out_dir / "manifest.json").write_text(json.dumps({"labels": entries}))
            return 0, "", ""

        return fake_run

    two_labels = SIMPLE_ZPL.replace(b"^XZ", b"^XZ^XA^FO10,10^GB5,5,1^FS^XZ")

    total_limit = 12_800 * 4 + 1024
    monkeypatch.setattr(bk_mod, "_run_bounded", run_with([total_limit // 2, total_limit // 2]))
    pages, diags, comp, _ = backend.render(two_labels, media, limits=limits)
    assert len(pages) == 2
    assert comp == RenderCompleteness.COMPLETE

    monkeypatch.setattr(bk_mod, "_run_bounded", run_with([total_limit // 2 + 1, total_limit // 2]))
    pages, diags, comp, _ = backend.render(two_labels, media, limits=limits)
    assert len(pages) == 1
    assert comp == RenderCompleteness.FAILED
    assert any(d.code == "RENDER_OUTPUT_TOO_LARGE" and "Cumulative" in d.message for d in diags)

    monkeypatch.setattr(bk_mod, "_run_bounded", run_with([40_001]))
    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media, limits=limits)
    assert pages == []
    assert any(d.code == "RENDER_OUTPUT_TOO_LARGE" for d in diags)

    monkeypatch.setattr(bk_mod, "_run_bounded", run_with([100], pdf_size=40_001))
    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media, include_pdf=True, limits=limits)
    assert len(pages) == 1
    assert pages[0].pdf_bytes is None
    assert any(d.code == "BINARYKITS_PDF_MISSING" for d in diags)


def test_child_environment_is_minimal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VIRTRIG_SYNTHETIC_SECRET", "must-not-leak")
    monkeypatch.setenv("http_proxy", "http://proxy.invalid")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/evil-libs")
    monkeypatch.setenv("DYLD_LIBRARY_PATH", "/tmp/evil-libs")
    monkeypatch.setenv("DYLD_FALLBACK_LIBRARY_PATH", "/tmp/evil-libs")

    env = bk_mod._clean_subprocess_env()

    assert "VIRTRIG_SYNTHETIC_SECRET" not in env
    assert not any(
        k.lower()
        in (
            "http_proxy",
            "https_proxy",
            "ld_library_path",
            "dyld_library_path",
            "dyld_fallback_library_path",
        )
        for k in env
    )
    assert env["DOTNET_CLI_TELEMETRY_OPTOUT"] == "1"
    assert int(env["DOTNET_GCHeapHardLimit"], 16) >= 64 * 1024 * 1024


def test_preflight_rejects_canvas_before_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    calls = _install_fake_run(monkeypatch)
    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    media = MediaConfig.preset("50x70", dpmm=8.0)
    limits = SecurityLimits(max_pixels=10_000)

    pages, diags, comp, _ = backend.render(
        b"^XA^PW80^LL80^FO5,5^GB10,10,1^FS^XZ", media, limits=limits
    )

    assert calls == []
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    assert any(d.code == "RASTER_TOO_LARGE" for d in diags)


def test_preflight_rejects_page_limit_before_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    calls = _install_fake_run(monkeypatch)
    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    media = MediaConfig.preset("50x70", dpmm=8.0)
    limits = SecurityLimits(max_pages_per_job=1)

    pages, diags, comp, _ = backend.render(SIMPLE_ZPL * 2, media, limits=limits)

    assert calls == []
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    assert any(d.code == "PAGE_LIMIT_EXCEEDED" for d in diags)


def test_budget_arguments_are_passed_to_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    calls = _install_fake_run(monkeypatch)
    backend = _fake_backend(tmp_path)
    media = MediaConfig(name="tiny", width_mm=10.0, height_mm=10.0, dpmm=8.0)
    limits = SecurityLimits(max_pages_per_job=2, max_pixels=10_000, max_total_pixels_per_job=20_000)

    backend.render(SIMPLE_ZPL, media, limits=limits)

    cmd = calls[0][0]
    assert cmd[cmd.index("--max-input-bytes") + 1] == str(limits.max_job_bytes)
    assert cmd[cmd.index("--max-pages") + 1] == "2"
    assert cmd[cmd.index("--max-pixels") + 1] == "10000"
    assert cmd[cmd.index("--max-total-pixels") + 1] == "20000"
    assert cmd[cmd.index("--max-width-px") + 1] == "80"
    assert cmd[cmd.index("--max-height-px") + 1] == "80"
    assert cmd[cmd.index("--max-elements") + 1] == str(limits.max_elements_per_page)
    assert cmd[cmd.index("--max-output-bytes") + 1] == str(
        10_000 * 4 + bk_mod._MAX_PAGE_OVERHEAD_BYTES
    )
    assert cmd[cmd.index("--max-total-output-bytes") + 1] == str(
        20_000 * 4 + bk_mod._MAX_MANIFEST_BYTES
    )


@pytest.mark.skipif(os.name == "nt", reason="POSIX subprocess semantics")
def test_run_bounded_keeps_exact_limit_and_truncates_one_over() -> None:
    limit = bk_mod._MAX_CAPTURE_BYTES
    code = f"import sys; sys.stdout.write('a' * {limit}); sys.stderr.write('b' * {limit + 1})"

    returncode, stdout, stderr = bk_mod._run_bounded(
        [sys.executable, "-c", code], env=dict(os.environ), timeout=60
    )

    assert returncode == 0
    assert stdout == "a" * limit
    assert "truncated" not in stdout
    assert stderr.startswith("b" * limit)
    assert "truncated" in stderr


@pytest.mark.skipif(os.name != "posix", reason="POSIX subprocess containment")
def test_run_bounded_terminates_and_reaps_on_timeout() -> None:
    started = time.monotonic()

    with pytest.raises(subprocess.TimeoutExpired):
        bk_mod._run_bounded(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            env=dict(os.environ),
            timeout=0.2,
        )

    assert time.monotonic() - started < 10


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _wait_pid_dead(pid: int, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while _pid_alive(pid) and time.monotonic() < deadline:
        time.sleep(0.01)
    return not _pid_alive(pid)


@pytest.mark.skipif(os.name != "posix", reason="POSIX process groups")
@pytest.mark.parametrize("mode", ["timeout", "early_exit", "cancel"])
def test_run_bounded_owns_and_reaps_process_tree_and_readers_on_all_exits(
    tmp_path: Path, mode: str
) -> None:
    marker = tmp_path / f"child-{mode}.pid"
    helper_code = (
        "from pathlib import Path\n"
        "import subprocess, sys, time\n"
        "marker = Path(sys.argv[1])\n"
        "child = 'import os, pathlib, time, sys; "
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(9)'\n"
        "subprocess.Popen([sys.executable, '-I', '-c', child, str(marker)], "
        "stdout=sys.stdout, stderr=sys.stderr)\n"
        "if sys.argv[2] != 'early_exit':\n"
        "    time.sleep(10)\n"
    )
    threads_before = set(threading.enumerate())
    parents: list[subprocess.Popen[Any]] = []
    real_wait = subprocess.Popen.wait

    def barrier(proc: subprocess.Popen[Any], timeout: float | None = None) -> int:
        if not parents:
            parents.append(proc)
            deadline = time.monotonic() + 5.0
            while not marker.exists() or not marker.stat().st_size:
                if time.monotonic() >= deadline:
                    raise TimeoutError("grandchild did not signal readiness")
                time.sleep(0.01)
            if mode == "cancel":
                raise asyncio.CancelledError
        return real_wait(proc, timeout=timeout)

    started = time.monotonic()
    with patch.object(subprocess.Popen, "wait", barrier):
        if mode == "early_exit":
            rc, _, _ = bk_mod._run_bounded(
                [sys.executable, "-I", "-c", helper_code, str(marker), mode],
                env=bk_mod._clean_subprocess_env(),
                timeout=5.0,
            )
            assert rc == 0
        elif mode == "timeout":
            with pytest.raises(subprocess.TimeoutExpired):
                bk_mod._run_bounded(
                    [sys.executable, "-I", "-c", helper_code, str(marker), mode],
                    env=bk_mod._clean_subprocess_env(),
                    timeout=0.3,
                )
        else:
            with pytest.raises(asyncio.CancelledError):
                bk_mod._run_bounded(
                    [sys.executable, "-I", "-c", helper_code, str(marker), mode],
                    env=bk_mod._clean_subprocess_env(),
                    timeout=5.0,
                )

    assert time.monotonic() - started < 5.0
    assert parents and parents[0].poll() is not None
    child_pid = int(marker.read_text(encoding="utf-8"))
    assert _wait_pid_dead(child_pid), f"grandchild {child_pid} survived {mode}"
    extra_threads = set(threading.enumerate()) - threads_before
    assert not extra_threads, f"reader threads leaked on {mode}: {extra_threads}"
    assert parents[0].stdout is not None and parents[0].stdout.closed
    assert parents[0].stderr is not None and parents[0].stderr.closed


def test_dimension_mismatch_is_honest_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    _install_fake_run(monkeypatch, width_delta=2)
    backend = _fake_backend(tmp_path)
    monkeypatch.setattr(bk_mod, "_platform_supported", lambda: True)
    media = MediaConfig.preset("50x70", dpmm=8.0)

    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media)
    assert len(pages) == 1
    assert pages[0].width_px == 402
    assert comp == RenderCompleteness.PARTIAL
    assert any(d.code == "BINARYKITS_DIMENSION_MISMATCH" for d in diags)


def test_backend_protocol_and_public_exports() -> None:
    from scripts.app_compat.binarykits_zpl import BINARYKITS_VIEWER_VERSION
    from scripts.app_compat.binarykits_zpl import BinaryKitsZplBackend as Exported

    import virtrig.printing

    assert not hasattr(virtrig.printing, "BinaryKitsZplBackend")
    backend = BinaryKitsZplBackend()
    assert isinstance(backend, Exported)
    assert backend.backend_name == "binarykits-zpl"
    assert backend.language == "zpl"
    assert callable(backend.render)
    assert BINARYKITS_VIEWER_VERSION == "1.3.1"
    assert bk_mod.BINARYKITS_VIEWER_VERSION == BINARYKITS_VIEWER_VERSION


def test_synthetic_labels_decode_on_pillow_at_8_and_12_dpmm() -> None:
    """Validate the cross-renderer fixtures decode identically on the Pillow side.

    A stub backend delegating to PillowZplBackend stands in for BinaryKits so
    CI without .NET still verifies label dimensions (exact at 8/12 dpmm),
    barcode payloads via zxing-cpp, and the comparison harness itself.
    """
    pytest.importorskip("PIL")
    pytest.importorskip("zxingcpp")

    from scripts.app_compat.binarykits_zpl.cross_renderer_compare import compare_all

    from virtrig.printing import PillowZplBackend

    pillow = PillowZplBackend()

    class PillowStub:
        backend_name = "binarykits-zpl"
        language = "zpl"

        def render(self, raw_bytes: bytes, media: Any, **kwargs: Any) -> Any:
            return pillow.render(raw_bytes, media, **kwargs)

    results = compare_all([8.0, 12.0], binarykits_backend=PillowStub())  # type: ignore[arg-type]
    assert len(results) == 6
    for res in results:
        assert res.dimensions_match, res.to_dict()
        assert res.payload_parity, res.to_dict()
        assert res.expected_all_present, res.to_dict()
        assert res.mean_abs_error == 0.0
        assert not res.errors


_LIVE = os.environ.get("VIRTRIG_BINARYKITS_LIVE") == "1"


@pytest.mark.skipif(
    not _LIVE,
    reason="live BinaryKits helper test is opt-in: set VIRTRIG_BINARYKITS_LIVE=1 after "
    "provisioning the pinned .NET helper",
)
def test_helper_enforces_budget_arguments_directly(tmp_path: Path) -> None:
    from virtrig.printing import MediaConfig

    backend = BinaryKitsZplBackend()
    if not backend.is_available():
        pytest.skip(f"BinaryKits backend unavailable: {backend.unavailable_reason()}")
    helper = backend._resolve_helper()
    assert helper is not None
    dotnet = backend._resolve_dotnet() if backend._helper_requires_dotnet(helper) else None

    input_path = tmp_path / "input.zpl"
    input_path.write_bytes(b"^XA^FO10,10^GB50,40,2^FS^XZ" * 2)

    out_pages = tmp_path / "out-pages"
    command = backend._build_command(
        dotnet=dotnet,
        helper=helper,
        input_path=input_path,
        output_dir=out_pages,
        media=MediaConfig.preset("50x70", dpmm=8.0),
        include_pdf=False,
        limits=SecurityLimits(max_pages_per_job=1),
    )
    proc = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 3
    assert "--max-pages" in proc.stderr
    assert not (out_pages / "label-000.png").exists()

    out_pixels = tmp_path / "out-pixels"
    command = backend._build_command(
        dotnet=dotnet,
        helper=helper,
        input_path=input_path,
        output_dir=out_pixels,
        media=MediaConfig.preset("50x70", dpmm=8.0),
        include_pdf=False,
        limits=SecurityLimits(max_pixels=10_000),
    )
    proc = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 3
    assert "--max-pixels" in proc.stderr
    assert not (out_pixels / "label-000.png").exists()

    # Maintainer repro: 2 labels x 400x560 = 448,000 px > 447,999 must fail
    # BEFORE drawing label-000.png.
    out_total = tmp_path / "out-total"
    command = backend._build_command(
        dotnet=dotnet,
        helper=helper,
        input_path=input_path,
        output_dir=out_total,
        media=MediaConfig.preset("50x70", dpmm=8.0),
        include_pdf=False,
        limits=SecurityLimits(max_total_pixels_per_job=447_999),
    )
    proc = subprocess.run(command, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 3
    assert "--max-total-pixels" in proc.stderr
    assert not (out_total / "label-000.png").exists()

    # Maintainer repro: direct CLI invocation with 500x5 mm must be rejected
    # even when total area (4000*40 = 160,000) fits --max-pixels 160000.
    out_dims = tmp_path / "out-dims"
    base_cmd = [dotnet or "", str(helper)] if helper.suffix == ".dll" else [str(helper)]
    direct_cmd = [
        *base_cmd,
        "--input",
        str(input_path),
        "--output-dir",
        str(out_dims),
        "--width-mm",
        "500",
        "--height-mm",
        "5",
        "--dpmm",
        "8",
        "--max-pixels",
        "160000",
    ]
    proc = subprocess.run(direct_cmd, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 3
    assert not (out_dims / "label-000.png").exists()


@pytest.mark.skipif(
    not _LIVE,
    reason="live BinaryKits test is opt-in: set VIRTRIG_BINARYKITS_LIVE=1 after "
    "provisioning the pinned .NET helper",
)
def test_live_binarykits_cross_renderer_parity() -> None:
    pytest.importorskip("PIL")
    pytest.importorskip("zxingcpp")

    from scripts.app_compat.binarykits_zpl.cross_renderer_compare import compare_all

    backend = BinaryKitsZplBackend()
    if not backend.is_available():
        pytest.skip(f"BinaryKits backend unavailable: {backend.unavailable_reason()}")

    results = compare_all([8.0, 12.0], binarykits_backend=backend)
    assert len(results) == 6
    for res in results:
        assert res.dimensions_match, res.to_dict()
        assert res.payload_parity, res.to_dict()
        assert res.expected_all_present, res.to_dict()
        assert res.mean_abs_error is not None
        assert not res.errors
