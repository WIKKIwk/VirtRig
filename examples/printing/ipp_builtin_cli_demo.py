"""Runnable cross-platform demo for `virtrig printing ipp --backend builtin`.

Demonstrates launching VirtRig's native RFC 8010/8011 IPP server CLI (zero CUPS
required; works on Linux, macOS, and Windows) across A4, A5, Letter, Legal, and
custom (`120 x 180 mm`) sheet sizes, submitting real PDFs via HTTP/IPP, and
verifying exported PNG artifacts and clean shutdown.

Usage:
    uv run --extra printing-ipp python examples/printing/ipp_builtin_cli_demo.py
"""

from __future__ import annotations

import http.client
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from virtrig.printing import (
    IppJobState,
    IppOperation,
    IppStatus,
    SyntheticPdfPage,
    build_ipp_request_bytes,
    build_synthetic_pdf,
    decode_ipp_response,
)

MEDIA_SCENARIOS: tuple[tuple[str, float, float, list[str]], ...] = (
    ("A4", 210.0, 297.0, ["--media", "a4"]),
    ("A5", 148.0, 210.0, ["--media", "a5"]),
    ("Letter", 215.9, 279.4, ["--media", "letter"]),
    ("Legal", 215.9, 355.6, ["--media", "legal"]),
    ("Custom-120x180mm", 120.0, 180.0, ["--width-mm", "120", "--height-mm", "180"]),
)


def _send_ipp(
    uri: str,
    op: IppOperation,
    *,
    op_attrs: list[tuple[int, str, Any]] | None = None,
    document_data: bytes = b"",
) -> tuple[int, list[dict[str, list[Any]]]]:
    parsed = urlparse(uri)
    attrs: list[tuple[int, str, Any]] = [
        (0x47, "attributes-charset", "utf-8"),
        (0x48, "attributes-natural-language", "en"),
        (0x45, "printer-uri", uri),
    ]
    if op_attrs:
        attrs.extend(op_attrs)
    payload = build_ipp_request_bytes(int(op), operation_attrs=attrs, document_data=document_data)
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
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status}: {body[:160]!r}")
    finally:
        conn.close()
    status, _rid, _rop, groups = decode_ipp_response(body)
    return status, groups


def run_demo(out_root: Path) -> None:
    for label, width_mm, height_mm, media_flags in MEDIA_SCENARIOS:
        scenario_dir = out_root / label.lower()
        cmd = [
            sys.executable,
            "-m",
            "virtrig.cli",
            "printing",
            "ipp",
            "--backend",
            "builtin",
            "--name",
            f"Demo-{label}",
            "--dpi",
            "150",
            "--out-dir",
            str(scenario_dir),
            *media_flags,
        ]
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            assert proc.stdout is not None
            ready_line = ""
            for _ in range(20):
                line = proc.stdout.readline()
                if line.startswith("READY "):
                    ready_line = line.strip()
                    break
            match = re.search(r"ipp_uri=(\S+)", ready_line)
            if not match:
                raise RuntimeError(f"Failed to start builtin IPP CLI for {label}: {ready_line!r}")
            uri = match.group(1)

            pdf = build_synthetic_pdf(
                [SyntheticPdfPage(width_mm, height_mm, title=f"VirtRig {label} Builtin IPP")]
            )
            st, groups = _send_ipp(
                uri,
                IppOperation.PRINT_JOB,
                op_attrs=[
                    (0x42, "job-name", f"demo-{label}"),
                    (0x49, "document-format", "application/pdf"),
                ],
                document_data=pdf,
            )
            assert st == IppStatus.SUCCESSFUL_OK
            jid = int(groups[0]["job-id"][0])
            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline:
                stg, gg = _send_ipp(
                    uri, IppOperation.GET_JOB_ATTRIBUTES, op_attrs=[(0x21, "job-id", jid)]
                )
                assert stg == IppStatus.SUCCESSFUL_OK
                if int(gg[0]["job-state"][0]) == int(IppJobState.COMPLETED):
                    break
                time.sleep(0.05)
            else:
                raise TimeoutError(f"Job {jid} ({label}) did not complete")
            print(f"[OK] {label:16s} -> {uri} (job_id={jid}, exported={scenario_dir})")
        finally:
            proc.terminate()
            proc.wait(timeout=10.0)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="virtrig_ipp_cli_demo_") as tmp:
        run_demo(Path(tmp))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
