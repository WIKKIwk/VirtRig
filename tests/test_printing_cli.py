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

SAMPLE_TSPL = (
    "SIZE 50 mm,70 mm\n"
    "GAP 3 mm,0 mm\n"
    "DIRECTION 1,0\n"
    "CLS\n"
    "BOX 16,16,384,544,3\n"
    'TEXT 32,34,"3",0,1,1,"VIRTRIG TSPL CLI"\n'
    'BARCODE 32,120,"128",70,1,0,2,2,"CLI-TSPL-OK"\n'
    'QRCODE 120,260,M,5,A,0,"https://virtrig.invalid/tspl/cli"\n'
    "PRINT 1,1\n"
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_SAMPLES_DIR = REPO_ROOT / "examples" / "printing" / "cli_samples"


def _http_get_with_headers(url: str, timeout: float = 5.0) -> tuple[int, dict[str, str], bytes]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as resp:
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        return int(resp.status), hdrs, resp.read()


def _http_get(url: str, timeout: float = 5.0) -> tuple[int, bytes]:
    status, _, body = _http_get_with_headers(url, timeout=timeout)
    return status, body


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

    for proto in ("zpl", "escpos", "tspl"):
        rc = main(["printing", "render", str(zpl_file), "--protocol", proto])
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

    for proto in ("zpl", "escpos", "tspl"):
        rc = main(["printing", "thermal", "--protocol", proto, "--duration", "0"])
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

    # Invalid --max-job-bytes below SecurityLimits minimum (1024)
    rc6 = main(["printing", "render", str(zpl_file), "--max-job-bytes", "100"])
    assert rc6 == 1
    assert "Render failed" in capsys.readouterr().err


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

    # Tighter custom --max-job-bytes limit enforced before rendering
    mid_file = tmp_path / "mid.tspl"
    mid_file.write_text(SAMPLE_TSPL + ("REM " + "A" * 1200 + "\n"), encoding="utf-8")
    rc_custom = main(
        ["printing", "render", str(mid_file), "--protocol", "tspl", "--max-job-bytes", "1024"]
    )
    assert rc_custom == 1
    assert "exceeds maximum job size" in capsys.readouterr().err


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


@requires_printing
@pytest.mark.parametrize(
    ("dpi", "dpmm", "expected_w", "expected_h"),
    [
        (203, None, 400, 559),
        (300, None, 591, 827),
        (600, None, 1181, 1654),
        (203, 8.0, 400, 560),
        (300, 12.0, 600, 840),
        (600, 24.0, 1200, 1680),
    ],
)
@pytest.mark.parametrize("protocol", ["zpl", "tspl"])
def test_printing_render_50x70_dpi_and_dpmm_matrix(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    protocol: str,
    dpi: int,
    dpmm: float | None,
    expected_w: int,
    expected_h: int,
) -> None:
    if protocol == "zpl":
        src = tmp_path / "label.zpl"
        src.write_text(
            "^XA^FO20,20^A0N,30,30^FD50x70 MATRIX^FS"
            "^FO20,80^BY2,3,70^BCN,70,Y,N,N^FDMATRIX-ZPL^FS^XZ\n",
            encoding="utf-8",
        )
        expected_code = "MATRIX-ZPL"
    else:
        src = tmp_path / "label.tspl"
        src.write_text(
            'SIZE 50 mm,70 mm\nGAP 3 mm,0 mm\nCLS\nTEXT 20,20,"3",0,1,1,"50x70 MATRIX"\n'
            'BARCODE 20,80,"128",70,1,0,2,2,"MATRIX-TSPL"\nPRINT 1,1\n',
            encoding="utf-8",
        )
        expected_code = "MATRIX-TSPL"

    out_dir = tmp_path / f"out_{protocol}_{dpi}_{dpmm}"
    argv = [
        "printing",
        "render",
        str(src),
        "--protocol",
        protocol,
        "--media",
        "50x70",
        "--dpi",
        str(dpi),
        "--pdf",
        "--svg",
        "--decode-barcodes",
        "--out-dir",
        str(out_dir),
        "--json",
    ]
    if dpmm is not None:
        argv.extend(["--dpmm", str(dpmm)])

    rc = main(argv)
    captured = capsys.readouterr()
    assert rc == 0, captured.err

    data = json.loads(captured.out)
    assert data["protocol"] == protocol
    assert data["completeness"] == "complete"
    page = data["pages"][0]
    assert page["width_px"] == expected_w
    assert page["height_px"] == expected_h
    assert page["has_pdf"] is True
    assert page["has_svg"] is True
    assert any(bc["text"] == expected_code for bc in page["barcodes"])
    assert (out_dir / "page_001.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert (out_dir / "page_001.pdf").read_bytes().startswith(b"%PDF-")
    assert "<svg" in (out_dir / "page_001.svg").read_text(encoding="utf-8")


@requires_printing
def test_printing_render_committed_cli_sample_files(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cases = [
        (
            "zpl",
            CLI_SAMPLES_DIR / "label_50x70.zpl",
            ["--media", "50x70", "--dpmm", "8", "--pdf", "--svg"],
            {"ZPL-5070-OK", "https://virtrig.invalid/zpl/5070"},
        ),
        (
            "tspl",
            CLI_SAMPLES_DIR / "label_50x70.tspl",
            ["--media", "50x70", "--dpmm", "8", "--pdf", "--svg"],
            {"TSPL-5070-OK", "https://virtrig.invalid/tspl/5070"},
        ),
        (
            "escpos",
            CLI_SAMPLES_DIR / "receipt_80mm.bin",
            ["--media", "receipt_80mm", "--dpi", "203", "--pdf"],
            {"POS-80MM-OK", "https://virtrig.invalid/escpos/80"},
        ),
    ]
    for proto, sample_path, extra_args, expected_texts in cases:
        out_dir = tmp_path / f"sample_{proto}"
        rc = main(
            [
                "printing",
                "render",
                str(sample_path),
                "--protocol",
                proto,
                *extra_args,
                "--decode-barcodes",
                "--out-dir",
                str(out_dir),
                "--json",
            ]
        )
        captured = capsys.readouterr()
        assert rc == 0, f"{proto} sample failed: {captured.err}"
        data = json.loads(captured.out)
        assert data["completeness"] == "complete"
        assert data["diagnostics"] == []
        decoded = {bc["text"] for bc in data["pages"][0]["barcodes"]}
        assert expected_texts.issubset(decoded), f"{proto} decoded={decoded}"


@requires_printing
def test_printing_thermal_live_tcp_tspl_inspector_limits_and_export(tmp_path: Path) -> None:
    from virtrig.printing.barcodes import decode_barcodes_from_png

    out_dir = tmp_path / "tspl_out"
    cmd = [
        sys.executable,
        "-m",
        "virtrig.cli",
        "printing",
        "thermal",
        "--protocol",
        "tspl",
        "--name",
        "cli-tspl-live",
        "--host",
        "127.0.0.1",
        "--port",
        "0",
        "--media",
        "50x70",
        "--dpmm",
        "8",
        "--pdf",
        "--svg",
        "--max-job-bytes",
        "4096",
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

        assert "protocol=tspl_printer" in ready_line
        m_ep = re.search(r"endpoint=([0-9.]+):(\d+)", ready_line)
        m_url = re.search(r"INSPECTOR url=(http://127\.0\.0\.1:\d+)", inspector_line)
        assert m_ep is not None, f"Unexpected READY line: {ready_line!r}"
        assert m_url is not None, f"Unexpected INSPECTOR line: {inspector_line!r}"

        host, port = m_ep.group(1), int(m_ep.group(2))
        inspector_url = m_url.group(1).rstrip("/")

        # 1) Send an oversized TSPL payload (> 4096 B) first to verify budget enforcement & recovery
        with socket.create_connection((host, port), timeout=5.0) as sock:
            sock.sendall(b"REM " + b"X" * 4500 + b"\nPRINT 1,1\n")

        # 2) Send a valid TSPL label in fragmented TCP chunks
        tspl_bytes = SAMPLE_TSPL.encode("utf-8")
        with socket.create_connection((host, port), timeout=5.0) as sock:
            for idx in range(0, len(tspl_bytes), 13):
                sock.sendall(tspl_bytes[idx : idx + 13])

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
        assert job["device_id"] == "cli-tspl-live"
        assert job["language"] == "tspl"
        assert job["completeness"] == "complete"
        job_id = str(job["job_id"])

        png_status, png_bytes = _http_get(f"{inspector_url}/jobs/{job_id}/page/0.png")
        assert png_status == 200
        assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        decoded = {sym.text for sym in decode_barcodes_from_png(png_bytes)}
        assert {"CLI-TSPL-OK", "https://virtrig.invalid/tspl/cli"}.issubset(decoded)

        raw_status, raw_hdrs, raw_bytes = _http_get_with_headers(
            f"{inspector_url}/jobs/{job_id}/raw"
        )
        assert raw_status == 200
        assert ".tspl" in raw_hdrs.get("content-disposition", "")
        assert b"CLI-TSPL-OK" in raw_bytes

        assert len(list(out_dir.glob("*.png"))) == 1
        assert len(list(out_dir.glob("*.pdf"))) == 1
        assert len(list(out_dir.glob("*.svg"))) == 1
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


HAS_IPP_RENDER = (
    importlib.util.find_spec("PIL") is not None
    and importlib.util.find_spec("pypdfium2") is not None
)

requires_ipp_render = pytest.mark.skipif(
    not HAS_IPP_RENDER,
    reason="Optional virtrig[printing-ipp] dependencies (Pillow, pypdfium2) not installed",
)


def _send_ipp_cli(
    uri: str,
    op_id: int,
    *,
    op_attrs: list[tuple[int, str, object]] | None = None,
    document_data: bytes = b"",
) -> tuple[int, list[dict[str, list[object]]]]:
    import http.client
    from urllib.parse import urlparse

    from virtrig.printing import build_ipp_request_bytes, decode_ipp_response

    parsed = urlparse(uri)
    base_op: list[tuple[int, str, object]] = [
        (0x47, "attributes-charset", "utf-8"),
        (0x48, "attributes-natural-language", "en"),
        (0x45, "printer-uri", uri),
    ]
    if op_attrs:
        base_op.extend(op_attrs)
    payload = build_ipp_request_bytes(op_id, operation_attrs=base_op, document_data=document_data)
    conn = http.client.HTTPConnection(
        parsed.hostname or "127.0.0.1", parsed.port or 631, timeout=15.0
    )
    try:
        conn.request(
            "POST",
            "/ipp/print",
            body=payload,
            headers={"Content-Type": "application/ipp"},
        )
        resp = conn.getresponse()
        body = resp.read()
        assert resp.status == 200, f"HTTP {resp.status}: {body[:200]!r}"
    finally:
        conn.close()
    st, _rid, _rop, groups = decode_ipp_response(body)
    return st, groups


def test_printing_ipp_builtin_validation_and_missing_extras(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import virtrig.printing.document_renderer as doc_mod

    rc_host = main(["printing", "ipp", "--backend", "builtin", "--host", "0.0.0.0"])
    assert rc_host == 1
    assert "loopback" in capsys.readouterr().err

    rc_port = main(["printing", "ipp", "--backend", "builtin", "--port", "631"])
    assert rc_port == 1
    err_port = capsys.readouterr().err
    assert "631" in err_port or "Privileged" in err_port

    rc_w = main(["printing", "ipp", "--backend", "builtin", "--width-mm", "120"])
    assert rc_w == 1
    assert "--height-mm" in capsys.readouterr().err

    rc_dur = main(["printing", "ipp", "--backend", "builtin", "--duration", "-1"])
    assert rc_dur == 1
    assert "--duration" in capsys.readouterr().err

    def _missing_ipp() -> tuple[object, object]:
        raise RuntimeError(
            'Driverless IPP PDF rendering requires `pip install "virtrig[printing-ipp]"`.'
        )

    monkeypatch.setattr(doc_mod, "require_ipp_render_extras", _missing_ipp)
    rc_ext = main(["printing", "ipp", "--backend", "builtin", "--duration", "0"])
    err = capsys.readouterr().err
    assert rc_ext == 1
    assert "virtrig[printing-ipp]" in err


def test_printing_ipp_cups_missing_binary_suggests_builtin(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import virtrig.printing as printing_mod

    class _MissingCups:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> _MissingCups:
            raise FileNotFoundError("CUPS ippeveprinter not found on PATH")

        def __exit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(printing_mod, "VirtualIppPrinter", _MissingCups)
    rc = main(["printing", "ipp", "--backend", "cups", "--duration", "0"])
    err = capsys.readouterr().err
    assert rc == 1
    assert "--backend builtin" in err


@requires_ipp_render
def test_printing_ipp_builtin_cli_live_multidoc_cancel_custom_media_and_shutdown(
    tmp_path: Path,
) -> None:
    """Exercise `virtrig printing ipp --backend builtin` end-to-end across media & lifecycle."""
    from virtrig.printing import (
        IppJobState,
        IppOperation,
        IppStatus,
        SyntheticPdfPage,
        build_synthetic_pdf,
    )

    out_dir = tmp_path / "ipp_exported"
    cmd = [
        sys.executable,
        "-m",
        "virtrig.cli",
        "printing",
        "ipp",
        "--backend",
        "builtin",
        "--name",
        "CLI-IPP-Builtin",
        "--width-mm",
        "120",
        "--height-mm",
        "180",
        "--dpi",
        "150",
        "--max-queued-jobs",
        "8",
        "--max-documents-per-job",
        "4",
        "--max-job-bytes",
        "2097152",
        "--no-isolate-render",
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
        ready_line = ""
        custom_line = ""
        inspector_line = ""
        for _ in range(10):
            line = proc.stdout.readline().strip()
            if line.startswith("READY "):
                ready_line = line
            elif line.startswith("CUSTOM_MEDIA "):
                custom_line = line
            elif line.startswith("INSPECTOR "):
                inspector_line = line
                break

        assert "backend=builtin" in ready_line
        assert "isolate_render=false" in ready_line
        assert "max_queued_jobs=8" in ready_line
        m_uri = re.search(r"ipp_uri=(ipp://127\.0\.0\.1:\d+/ipp/print)", ready_line)
        m_pwg = re.search(r"pwg=(\S+)", custom_line)
        m_insp = re.search(r"INSPECTOR url=(http://127\.0\.0\.1:\d+)", inspector_line)
        assert m_uri is not None, f"Unexpected READY line: {ready_line!r}"
        assert m_pwg is not None, f"Unexpected CUSTOM_MEDIA line: {custom_line!r}"
        assert m_insp is not None, f"Unexpected INSPECTOR line: {inspector_line!r}"

        uri = m_uri.group(1)
        custom_pwg = m_pwg.group(1)
        inspector_url = m_insp.group(1).rstrip("/")

        st_attr, groups_attr = _send_ipp_cli(uri, int(IppOperation.GET_PRINTER_ATTRIBUTES))
        assert st_attr == IppStatus.SUCCESSFUL_OK
        supported = {str(x) for x in groups_attr[0]["media-supported"]}
        assert {
            "iso_a4_210x297mm",
            "iso_a5_148x210mm",
            "na_letter_8.5x11in",
            "na_legal_8.5x14in",
            custom_pwg,
        }.issubset(supported)
        assert str(groups_attr[0]["media-default"][0]) == custom_pwg

        doc1 = build_synthetic_pdf([SyntheticPdfPage(120.0, 180.0, title="CLI CUSTOM DOC1")])
        doc2 = build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, title="CLI A4 DOC2")])
        st_c, g_c = _send_ipp_cli(
            uri, int(IppOperation.CREATE_JOB), op_attrs=[(0x42, "job-name", "cli-multi")]
        )
        assert st_c == IppStatus.SUCCESSFUL_OK
        jid = int(str(g_c[0]["job-id"][0]))

        st_d1, _ = _send_ipp_cli(
            uri,
            int(IppOperation.SEND_DOCUMENT),
            op_attrs=[
                (0x21, "job-id", jid),
                (0x49, "document-format", "application/pdf"),
                (0x22, "last-document", False),
            ],
            document_data=doc1,
        )
        st_d2, _ = _send_ipp_cli(
            uri,
            int(IppOperation.SEND_DOCUMENT),
            op_attrs=[
                (0x21, "job-id", jid),
                (0x49, "document-format", "application/pdf"),
                (0x22, "last-document", True),
            ],
            document_data=doc2,
        )
        assert st_d1 == IppStatus.SUCCESSFUL_OK and st_d2 == IppStatus.SUCCESSFUL_OK

        st_c2, g_c2 = _send_ipp_cli(
            uri, int(IppOperation.CREATE_JOB), op_attrs=[(0x42, "job-name", "cli-cancel")]
        )
        assert st_c2 == IppStatus.SUCCESSFUL_OK
        jid_cancel = int(str(g_c2[0]["job-id"][0]))
        st_can, g_can = _send_ipp_cli(
            uri, int(IppOperation.CANCEL_JOB), op_attrs=[(0x21, "job-id", jid_cancel)]
        )
        assert st_can == IppStatus.SUCCESSFUL_OK
        assert int(str(g_can[0]["job-state"][0])) == int(IppJobState.CANCELED)

        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            stg, gg = _send_ipp_cli(
                uri, int(IppOperation.GET_JOB_ATTRIBUTES), op_attrs=[(0x21, "job-id", jid)]
            )
            assert stg == IppStatus.SUCCESSFUL_OK
            if int(str(gg[0]["job-state"][0])) == int(IppJobState.COMPLETED):
                break
            time.sleep(0.05)
        else:
            raise AssertionError("Multi-document CLI IPP job did not complete in time")

        status_insp, body_insp = _http_get(f"{inspector_url}/jobs.json")
        assert status_insp == 200
        jobs = json.loads(body_insp.decode("utf-8"))["jobs"]
        assert len(jobs) == 1
        assert jobs[0]["page_count"] == 2

        deadline_exp = time.monotonic() + 5.0
        pngs: list[Path] = []
        while time.monotonic() < deadline_exp:
            pngs = list(out_dir.rglob("*.png"))
            if len(pngs) >= 2:
                break
            time.sleep(0.05)
        assert len(pngs) == 2
        assert all(p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n") for p in pngs)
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


@requires_ipp_render
def test_printing_ipp_builtin_cli_duration_and_doctor(capsys: pytest.CaptureFixture[str]) -> None:
    rc_doc = main(["printing", "doctor"])
    doc_out = capsys.readouterr().out
    assert rc_doc == 0
    assert "builtin IPP server" in doc_out
    assert "--backend builtin" in doc_out

    for preset in ("a4", "a5", "letter", "legal"):
        rc = main(
            [
                "printing",
                "ipp",
                "--backend",
                "builtin",
                "--media",
                preset,
                "--no-isolate-render",
                "--duration",
                "0.05",
            ]
        )
        out = capsys.readouterr().out
        assert rc == 0
        assert f"media={preset}" in out
        assert "STOPPED backend=builtin" in out
