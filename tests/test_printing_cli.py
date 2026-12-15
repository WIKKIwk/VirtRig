"""Tests for `virtrig printing render` and `virtrig printing thermal` CLI commands."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from virtrig.cli import main

HAS_PRINTING = importlib.util.find_spec("PIL") is not None and (
    importlib.util.find_spec("zxingcpp") is not None
)

requires_printing = pytest.mark.skipif(
    not HAS_PRINTING,
    reason="Optional virtrig[printing] dependencies (Pillow, zxing-cpp) not installed",
)

SAMPLE_ZPL = (
    "^XA\n"
    "^PW560^LL800\n"
    "^FO30,30^A0N,40,40^FDVIRTRIG CLI TEST^FS\n"
    "^FO30,95^GE120,60,4,B^FS\n"
    "^FO180,95^GD100,60,4,B,L^FS\n"
    "^FO30,190^BY2,3,80^BCN,80,Y,N,N^FDCLI-70X100-OK^FS\n"
    "^XZ\n"
)

SAMPLE_ESCPOS = (
    b"\x1b@"
    b"\x1ba\x01"
    b"VIRTRIG RECEIPT TEST\n"
    b"\x1ba\x00"
    b"Item A            10.00\n"
    b"Total             10.00\n"
    b"\n\n"
    b"\x1dV\x00"
)


def _http_get(url: str, timeout: float = 5.0) -> tuple[int, bytes]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as resp:
        return int(resp.status), resp.read()


def test_printing_render_missing_extras_clean_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import virtrig.printing.barcodes as barcodes_mod

    zpl_file = tmp_path / "label.zpl"
    zpl_file.write_text(SAMPLE_ZPL, encoding="utf-8")

    def _boom() -> None:
        raise RuntimeError('Virtual Printing Lab requires `pip install "virtrig[printing]"`.')

    monkeypatch.setattr(barcodes_mod, "require_printing_extras", _boom)

    rc = main(["printing", "render", str(zpl_file)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "virtrig[printing]" in captured.err


def test_printing_thermal_missing_extras_clean_error(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import virtrig.printing.barcodes as barcodes_mod

    def _boom() -> None:
        raise RuntimeError('Virtual Printing Lab requires `pip install "virtrig[printing]"`.')

    monkeypatch.setattr(barcodes_mod, "require_printing_extras", _boom)

    rc = main(["printing", "thermal", "--duration", "0"])
    captured = capsys.readouterr()
    assert rc == 1
    assert "virtrig[printing]" in captured.err


@requires_printing
def test_printing_render_argument_validation(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    zpl_file = tmp_path / "label.zpl"
    zpl_file.write_text(SAMPLE_ZPL, encoding="utf-8")

    # --width-mm without --height-mm
    rc1 = main(["printing", "render", str(zpl_file), "--width-mm", "50"])
    assert rc1 == 1
    assert "--height-mm" in capsys.readouterr().err

    # Both --media and --width-mm/--height-mm
    rc2 = main(
        [
            "printing",
            "render",
            str(zpl_file),
            "--media",
            "50x70",
            "--width-mm",
            "50",
            "--height-mm",
            "70",
        ]
    )
    assert rc2 == 1
    assert "not both" in capsys.readouterr().err

    # Unknown media preset
    rc3 = main(["printing", "render", str(zpl_file), "--media", "nonexistent_preset"])
    assert rc3 == 1
    assert "Unknown media preset" in capsys.readouterr().err

    # Missing file
    rc4 = main(["printing", "render", str(tmp_path / "missing.zpl")])
    assert rc4 == 1
    assert "not found" in capsys.readouterr().err

    # Empty file
    empty_file = tmp_path / "empty.zpl"
    empty_file.write_bytes(b"")
    rc5 = main(["printing", "render", str(empty_file)])
    assert rc5 == 1
    assert "empty" in capsys.readouterr().err


@requires_printing
def test_printing_render_rejects_oversized_input(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from virtrig.printing.models import SecurityLimits

    limit = SecurityLimits().max_job_bytes
    big_file = tmp_path / "oversized.zpl"
    with big_file.open("wb") as fh:
        fh.seek(limit)
        fh.write(b"X")

    rc = main(["printing", "render", str(big_file)])
    err = capsys.readouterr().err
    assert rc == 1
    assert "exceeds maximum job size" in err


@requires_printing
def test_printing_render_zpl_json_export_and_barcode_decode(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    zpl_file = tmp_path / "label.zpl"
    zpl_file.write_text(SAMPLE_ZPL, encoding="utf-8")
    out_dir = tmp_path / "out"

    rc = main(
        [
            "printing",
            "render",
            str(zpl_file),
            "--protocol",
            "zpl",
            "--media",
            "70x100",
            "--dpmm",
            "8",
            "--pdf",
            "--svg",
            "--decode-barcodes",
            "--out-dir",
            str(out_dir),
            "--json",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0, captured.err

    data = json.loads(captured.out)
    assert data["protocol"] == "zpl"
    assert data["completeness"] == "complete"
    assert data["copies"] == 1
    assert data["media"]["width_mm"] == 70.0
    assert data["media"]["height_mm"] == 100.0
    assert data["media"]["dpmm"] == 8.0
    assert len(data["pages"]) == 1

    page = data["pages"][0]
    assert page["width_px"] == 560
    assert page["height_px"] == 800
    assert page["has_pdf"] is True
    assert page["has_svg"] is True
    assert any(bc["text"] == "CLI-70X100-OK" for bc in page["barcodes"])

    png_path = out_dir / "page_001.png"
    pdf_path = out_dir / "page_001.pdf"
    svg_path = out_dir / "page_001.svg"
    assert png_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert pdf_path.read_bytes().startswith(b"%PDF-")
    assert "<svg" in svg_path.read_text(encoding="utf-8")
    assert len(data["exported_files"]) == 3

    # Also exercise human-readable text output mode
    rc_txt = main(
        [
            "printing",
            "render",
            str(zpl_file),
            "--media",
            "70x100",
            "--dpmm",
            "8",
            "--decode-barcodes",
            "--out-dir",
            str(tmp_path / "out_txt"),
        ]
    )
    txt_out = capsys.readouterr().out
    assert rc_txt == 0
    assert "RENDER complete" in txt_out
    assert "CLI-70X100-OK" in txt_out
    assert "page_001.png" in txt_out


@requires_printing
def test_printing_render_custom_media_landscape_and_escpos(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    zpl_file = tmp_path / "custom.zpl"
    zpl_file.write_text("^XA^FO10,10^A0N,24,24^FDCUSTOM^FS^XZ", encoding="utf-8")

    rc = main(
        [
            "printing",
            "render",
            str(zpl_file),
            "--width-mm",
            "60",
            "--height-mm",
            "40",
            "--dpmm",
            "8",
            "--orientation",
            "landscape",
            "--json",
        ]
    )
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["media"]["width_mm"] == 40.0
    assert data["media"]["height_mm"] == 60.0
    assert data["pages"][0]["width_px"] == 320
    assert data["pages"][0]["height_px"] == 480

    esc_file = tmp_path / "receipt.bin"
    esc_file.write_bytes(SAMPLE_ESCPOS)
    rc_esc = main(
        [
            "printing",
            "render",
            str(esc_file),
            "--protocol",
            "escpos",
            "--media",
            "receipt_58mm",
            "--json",
        ]
    )
    assert rc_esc == 0
    esc_data = json.loads(capsys.readouterr().out)
    assert esc_data["protocol"] == "escpos"
    assert esc_data["completeness"] == "complete"
    assert len(esc_data["pages"]) == 1


@requires_printing
def test_printing_render_stdin_and_failed_payload(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    qr_zpl = b"^XA^FO40,40^BQN,2,6^FDQA,STDIN-QR-42^FS^XZ"
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(qr_zpl)))

    rc = main(["printing", "render", "-", "--decode-barcodes", "--json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert any(bc["text"] == "STDIN-QR-42" for bc in data["pages"][0]["barcodes"])

    # Invalid / non-ZPL payload with zero labels should exit 1
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(b"NOT A VALID ZPL JOB")))
    rc_bad = main(["printing", "render", "-"])
    assert rc_bad == 1


@requires_printing
def test_printing_thermal_escpos_duration_exits_cleanly(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = main(
        [
            "printing",
            "thermal",
            "--protocol",
            "escpos",
            "--port",
            "0",
            "--duration",
            "0.15",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert "READY device_id=virtual-escpos" in captured.out
    assert "protocol=escpos_printer" in captured.out


@requires_printing
def test_printing_thermal_live_tcp_inspector_and_export(tmp_path: Path) -> None:
    from virtrig.printing.barcodes import decode_barcodes_from_png

    out_dir = tmp_path / "thermal_out"
    cmd = [
        sys.executable,
        "-m",
        "virtrig.cli",
        "printing",
        "thermal",
        "--protocol",
        "zpl",
        "--name",
        "cli-zpl-live",
        "--host",
        "127.0.0.1",
        "--port",
        "0",
        "--media",
        "70x100",
        "--dpmm",
        "8",
        "--pdf",
        "--out-dir",
        str(out_dir),
        "--inspector",
        "--inspector-port",
        "0",
    ]
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        assert proc.stdout is not None
        ready_line = proc.stdout.readline().strip()
        inspector_line = proc.stdout.readline().strip()

        m_ep = re.search(r"endpoint=([0-9.]+):(\d+)", ready_line)
        m_url = re.search(r"INSPECTOR url=(http://127\.0\.0\.1:\d+)", inspector_line)
        assert m_ep is not None, f"Unexpected READY line: {ready_line!r}"
        assert m_url is not None, f"Unexpected INSPECTOR line: {inspector_line!r}"

        host, port = m_ep.group(1), int(m_ep.group(2))
        inspector_url = m_url.group(1).rstrip("/")

        with socket.create_connection((host, port), timeout=5.0) as sock:
            sock.sendall(SAMPLE_ZPL.encode("utf-8"))

        # Poll /jobs.json until the job is rendered and stored
        deadline = time.monotonic() + 10.0
        jobs: list[dict[str, object]] = []
        while time.monotonic() < deadline:
            status, body = _http_get(f"{inspector_url}/jobs.json")
            assert status == 200
            jobs = json.loads(body.decode("utf-8"))["jobs"]
            if jobs:
                break
            time.sleep(0.05)

        assert len(jobs) == 1
        job = jobs[0]
        assert job["device_id"] == "cli-zpl-live"
        assert job["completeness"] == "complete"
        job_id = str(job["job_id"])

        png_status, png_bytes = _http_get(f"{inspector_url}/jobs/{job_id}/page/0.png")
        assert png_status == 200
        assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")

        decoded = decode_barcodes_from_png(png_bytes)
        assert any(sym.text == "CLI-70X100-OK" for sym in decoded)

        exported_pngs = list(out_dir.glob("*.png"))
        exported_pdfs = list(out_dir.glob("*.pdf"))
        assert len(exported_pngs) == 1
        assert len(exported_pdfs) == 1
    finally:
        if proc.poll() is None:
            if sys.platform == "win32":
                proc.terminate()
            else:
                proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=10.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5.0)

    if sys.platform != "win32":
        assert proc.returncode == 0
