"""Tests for the optional external BinaryKits.Zpl (.NET) reference backend.

The ``subprocess.run`` boundary is mocked so these tests run in ordinary CI
without a .NET SDK. A live cross-renderer parity test is available on an
opt-in basis via ``VIRTRIG_BINARYKITS_LIVE=1`` after provisioning the pinned
helper (see ``scripts/app_compat/binarykits_zpl/README.md``).
"""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from virtrig.printing import binarykits_backend as bk_mod
from virtrig.printing.binarykits_backend import (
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

    monkeypatch.setattr("virtrig.printing.binarykits_backend._run_bounded", fake_run)
    return calls


def test_mocked_render_success_shell_false_timeout_and_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    calls = _install_fake_run(monkeypatch)
    monkeypatch.setenv("http_proxy", "https://proxy.invalid")
    monkeypatch.setenv("HTTPS_PROXY", "https://proxy.invalid")
    backend = _fake_backend(tmp_path)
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
    monkeypatch.setattr("virtrig.printing.binarykits_backend.shutil.which", lambda _name: None)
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


def test_missing_helper_is_actionable(tmp_path: Path) -> None:
    from virtrig.printing import MediaConfig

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


def test_max_job_bytes_precheck_never_calls_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    calls = _install_fake_run(monkeypatch)
    backend = _fake_backend(tmp_path)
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
    media = MediaConfig.preset("50x70", dpmm=8.0)

    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media)
    assert pages == []
    assert comp == RenderCompleteness.FAILED
    helper_diags = [d for d in diags if d.code == "BINARYKITS_HELPER_ERROR"]
    assert helper_diags
    assert len(helper_diags[0].message) < 9000
    assert "truncated" in helper_diags[0].message


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell helper")
def test_pipe_capture_bounded_while_draining_both_streams(tmp_path: Path) -> None:
    """The maintainer's repro: 65,536 chars on each stream then exit 1."""
    from virtrig.printing import MediaConfig

    helper = tmp_path / "noisy-helper"
    helper.write_text(
        "#!/bin/sh\n/usr/bin/printf '%065536d' 1\n/usr/bin/printf '%065536d' 2 >&2\nexit 1\n",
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


def test_dimension_mismatch_is_honest_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from virtrig.printing import MediaConfig

    _install_fake_run(monkeypatch, width_delta=2)
    backend = _fake_backend(tmp_path)
    media = MediaConfig.preset("50x70", dpmm=8.0)

    pages, diags, comp, _ = backend.render(SIMPLE_ZPL, media)
    assert len(pages) == 1
    assert pages[0].width_px == 402
    assert comp == RenderCompleteness.PARTIAL
    assert any(d.code == "BINARYKITS_DIMENSION_MISMATCH" for d in diags)


def test_backend_protocol_and_public_exports() -> None:
    from virtrig.printing import BINARYKITS_VIEWER_VERSION
    from virtrig.printing import BinaryKitsZplBackend as Exported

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
