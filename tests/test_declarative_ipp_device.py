"""Deterministic integration tests for declarative ``ipp_server`` device profiles (M40 Phase 3)."""

from __future__ import annotations

import asyncio
import http.client
import importlib.util
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import psutil
import pytest

from virtrig.cli import main as cli_main
from virtrig.config import DeviceConfig, EngineConfig, FaultRuleConfig, TransportConfig
from virtrig.engine import SimulationEngine
from virtrig.printing import (
    IppJobState,
    IppOperation,
    IppPrinterState,
    IppStatus,
    PrintAssertions,
    PrinterStatus,
    RenderCompleteness,
    SyntheticPdfPage,
    build_ipp_request_bytes,
    build_synthetic_pdf,
    decode_ipp_response,
    get_printer_store,
)
from virtrig.testing import SimulationHarness, SyncSimulationHarness

HAS_PRINTING = importlib.util.find_spec("PIL") is not None and (
    importlib.util.find_spec("zxingcpp") is not None
)
HAS_IPP_RENDER = (
    importlib.util.find_spec("PIL") is not None
    and importlib.util.find_spec("pypdfium2") is not None
)

requires_ipp = pytest.mark.skipif(
    not HAS_IPP_RENDER,
    reason="Optional virtrig[printing-ipp] dependencies (Pillow, pypdfium2) not installed",
)
requires_full_printing = pytest.mark.skipif(
    not (HAS_PRINTING and HAS_IPP_RENDER),
    reason="Optional virtrig[printing,printing-ipp] dependencies not installed",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
IPP_EXAMPLE_PROFILE = REPO_ROOT / "examples" / "printing" / "ipp_server_profile.yaml"
MES_IPP_PROFILE = REPO_ROOT / "examples" / "mes_packaging_line" / "profile_with_ipp.yaml"


def _ipp_call(
    uri: str,
    op: IppOperation,
    *,
    request_id: int = 1,
    op_attrs: list[tuple[int, str, Any]] | None = None,
    job_attrs: list[tuple[int, str, Any]] | None = None,
    document_data: bytes = b"",
    chunked: bool = False,
) -> tuple[int, dict[str, list[Any]], list[dict[str, list[Any]]]]:
    parsed = urlparse(uri)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 631
    base_op: list[tuple[int, str, Any]] = [
        (0x47, "attributes-charset", "utf-8"),
        (0x48, "attributes-natural-language", "en"),
        (0x45, "printer-uri", uri),
    ]
    if op_attrs:
        base_op.extend(op_attrs)
    payload = build_ipp_request_bytes(
        int(op),
        request_id=request_id,
        operation_attrs=base_op,
        job_attrs=job_attrs,
        document_data=document_data,
    )
    conn = http.client.HTTPConnection(host, port, timeout=10.0)
    try:
        if chunked:
            conn.putrequest("POST", "/ipp/print")
            conn.putheader("Content-Type", "application/ipp")
            conn.putheader("Transfer-Encoding", "chunked")
            conn.endheaders()
            step = max(1, len(payload) // 3)
            for off in range(0, len(payload), step):
                part = payload[off : off + step]
                conn.send(f"{len(part):x}\r\n".encode("ascii") + part + b"\r\n")
            conn.send(b"0\r\n\r\n")
        else:
            conn.request(
                "POST",
                "/ipp/print",
                body=payload,
                headers={"Content-Type": "application/ipp"},
            )
        resp = conn.getresponse()
        body = resp.read()
        assert resp.status == 200, f"Unexpected HTTP status {resp.status}: {body!r}"
    finally:
        conn.close()
    status, _rid, resp_op, groups = decode_ipp_response(body)
    return status, resp_op, groups


@requires_ipp
def test_ipp_server_config_and_loopback_validation(tmp_path: Path) -> None:
    """Reject non-loopback hosts, privileged ports, non-TCP transports, and unknown options."""
    # Non-loopback host rejected
    bad_host_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="bad-ipp-host",
                protocol="ipp_server",
                transport=TransportConfig(type="tcp", host="0.0.0.0", port=0),
            )
        ]
    )
    with pytest.raises(ValueError, match="loopback"):
        SimulationEngine(bad_host_cfg)

    # Privileged port rejected
    bad_port_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="bad-ipp-port",
                protocol="ipp_server",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=631),
            )
        ]
    )
    with pytest.raises(ValueError, match="privileged ports"):
        SimulationEngine(bad_port_cfg)

    # Non-TCP transport rejected
    bad_transport_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="bad-ipp-pty",
                protocol="ipp_server",
                transport=TransportConfig(type="pty"),
            )
        ]
    )
    with pytest.raises(ValueError, match=r"transport\.type='tcp'"):
        SimulationEngine(bad_transport_cfg)

    # Unknown protocol_options rejected
    bad_opt_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="bad-ipp-opt",
                protocol="ipp_server",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"unknown_key": 123},
            )
        ]
    )
    with pytest.raises(ValueError, match="Unsupported ipp_server protocol_options"):
        SimulationEngine(bad_opt_cfg)

    # CLI validate rejects non-loopback YAML
    bad_yaml = tmp_path / "bad_ipp.yaml"
    bad_yaml.write_text(
        "devices:\n"
        "  - id: bad-ipp\n"
        "    protocol: ipp_server\n"
        "    transport:\n"
        "      type: tcp\n"
        "      host: 0.0.0.0\n"
        "      port: 8631\n",
        encoding="utf-8",
    )
    assert cli_main(["validate", str(bad_yaml)]) == 1


@requires_full_printing
def test_example_profiles_validate_and_scenario_runs() -> None:
    """Runnable YAML examples validate cleanly and built-in scenario executes deterministically."""
    assert cli_main(["validate", str(IPP_EXAMPLE_PROFILE)]) == 0
    assert cli_main(["validate", str(MES_IPP_PROFILE)]) == 0

    cfg = EngineConfig.from_file(IPP_EXAMPLE_PROFILE)
    with SyncSimulationHarness(cfg, ephemeral_ports=True) as sim:
        report = sim.run_scenario("ipp_paper_out_and_recovery")
        assert report.steps_executed == 4
        assert sim.get_state("office-ipp")["printer_status"] == "ready"


@requires_ipp
def test_declarative_ipp_isolation_custom_media_faults_and_chunked(tmp_path: Path) -> None:
    """Two isolated ipp_server devices with custom media, faults, connection_refused, and export."""
    export_dir = tmp_path / "ipp_exports"
    cfg = EngineConfig(
        seed=40,
        devices=[
            DeviceConfig(
                id="ipp-a4",
                protocol="ipp_server",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "printer_name": "Line-A4-IPP",
                    "default_media": "a4",
                    "render_dpi": 150,
                    "max_queued_jobs": 4,
                    "isolate_render_process": False,
                    "output_dir": str(export_dir),
                },
            ),
            DeviceConfig(
                id="ipp-custom",
                protocol="ipp_server",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "printer_name": "Line-Custom-IPP",
                    "width_mm": 120.0,
                    "height_mm": 180.0,
                    "dpi": 150,
                    "color_supported": False,
                    "isolate_render_process": False,
                },
            ),
        ],
    )

    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        h1, p1 = sim.get_address("ipp-a4")
        h2, p2 = sim.get_address("ipp-custom")
        uri1 = f"ipp://{h1}:{p1}/ipp/print"
        uri2 = f"ipp://{h2}:{p2}/ipp/print"

        assert sim.get_state("ipp-a4")["ipp_uri"] == uri1
        assert sim.get_state("ipp-custom")["ipp_uri"] == uri2

        store1 = get_printer_store("ipp-a4")
        store2 = get_printer_store("ipp-custom")
        assert store1 is not None and store2 is not None and store1 is not store2

        # Verify independent attributes & custom media discovery
        st1, _, g1 = _ipp_call(uri1, IppOperation.GET_PRINTER_ATTRIBUTES)
        st2, _, g2 = _ipp_call(uri2, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert st1 == IppStatus.SUCCESSFUL_OK and st2 == IppStatus.SUCCESSFUL_OK
        assert g1[0]["printer-name"] == ["Line-A4-IPP"]
        assert g1[0]["media-default"] == ["iso_a4_210x297mm"]
        assert g2[0]["printer-name"] == ["Line-Custom-IPP"]
        assert "120x180mm" in g2[0]["media-default"][0]
        assert g2[0]["color-supported"] == [False]

        # Print A4 PDF with chunked transfer-encoding to ipp-a4
        pdf_a4 = build_synthetic_pdf(
            [
                SyntheticPdfPage(width_mm=210.0, height_mm=297.0, title="A4 Page 1"),
                SyntheticPdfPage(width_mm=210.0, height_mm=297.0, title="A4 Page 2"),
            ]
        )
        st_p, _, _ = _ipp_call(
            uri1,
            IppOperation.PRINT_JOB,
            op_attrs=[
                (0x42, "requesting-user-name", "tester"),
                (0x42, "job-name", "Chunked-A4"),
                (0x49, "document-format", "application/pdf"),
            ],
            document_data=pdf_a4,
            chunked=True,
        )
        assert st_p == IppStatus.SUCCESSFUL_OK
        pa1 = PrintAssertions(store1, device_id="ipp-a4")
        job1 = pa1.wait_for_jobs(1, timeout=10.0)[0]
        assert job1.completeness == RenderCompleteness.COMPLETE
        assert job1.page_count == 2
        assert store2.count() == 0  # Independent job storage!
        assert any(p.suffix == ".png" for p in export_dir.iterdir())

        # Inject media_out fault on ipp-a4; verify ipp-custom remains idle/ready
        sim.set_state("ipp-a4", {"printer_status": PrinterStatus.MEDIA_OUT.value})
        _, _, g1_fault = _ipp_call(uri1, IppOperation.GET_PRINTER_ATTRIBUTES)
        _, _, g2_ok = _ipp_call(uri2, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert g1_fault[0]["printer-state"] == [int(IppPrinterState.STOPPED)]
        assert "media-empty-error" in g1_fault[0]["printer-state-reasons"]
        assert g2_ok[0]["printer-state"] == [int(IppPrinterState.IDLE)]

        # Submit a custom 120x180 PDF to ipp-custom while ipp-a4 is faulted
        pdf_custom = build_synthetic_pdf(
            [SyntheticPdfPage(width_mm=120.0, height_mm=180.0, title="Custom Sheet")]
        )
        st_c, _, _ = _ipp_call(
            uri2,
            IppOperation.PRINT_JOB,
            op_attrs=[(0x49, "document-format", "application/pdf")],
            document_data=pdf_custom,
        )
        assert st_c == IppStatus.SUCCESSFUL_OK
        pa2 = PrintAssertions(store2, device_id="ipp-custom")
        job2 = pa2.wait_for_jobs(1, timeout=10.0)[0]
        assert job2.completeness == RenderCompleteness.COMPLETE
        assert job2.pages[0].width_mm == pytest.approx(120.0, abs=1.0)
        assert job2.pages[0].height_mm == pytest.approx(180.0, abs=1.0)

        # Recover ipp-a4 to ready, then test declarative transport connection_refused & recovery
        sim.set_state("ipp-a4", {"printer_status": PrinterStatus.READY.value})
        sim.inject_fault(
            FaultRuleConfig(id="ipp-refuse", device_id="ipp-a4", kind="connection_refused")
        )
        with pytest.raises(OSError):
            _ipp_call(uri1, IppOperation.GET_PRINTER_ATTRIBUTES)
        sim.remove_fault("ipp-refuse")
        st_rec, _, g1_rec = _ipp_call(uri1, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert st_rec == IppStatus.SUCCESSFUL_OK
        assert g1_rec[0]["printer-state"] == [int(IppPrinterState.IDLE)]

    # Store unregistered cleanly on shutdown
    assert get_printer_store("ipp-a4") is None
    assert get_printer_store("ipp-custom") is None


@requires_ipp
async def test_declarative_ipp_startup_rollback_on_later_device_failure() -> None:
    """When a later device fails startup, earlier ipp_server rolls back worker, store, and port."""
    # Occupy a port to force device #2 to fail bind
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    occupied_port = blocker.getsockname()[1]

    threads_before = {t.name for t in threading.enumerate()}
    proc = psutil.Process(os.getpid())
    fds_before = proc.num_fds() if hasattr(proc, "num_fds") else -1

    try:
        cfg = EngineConfig(
            devices=[
                DeviceConfig(
                    id="rollback-ipp",
                    protocol="ipp_server",
                    transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                    protocol_options={"isolate_render_process": False},
                ),
                DeviceConfig(
                    id="failing-tcp",
                    protocol="generic_tcp",
                    transport=TransportConfig(type="tcp", host="127.0.0.1", port=occupied_port),
                ),
            ]
        )
        engine = SimulationEngine(cfg)
        with pytest.raises(OSError):
            await engine.start()

        assert not engine.is_running
        assert get_printer_store("rollback-ipp") is None
        # Worker thread stopped & joined cleanly
        new_ipp_threads = [
            t.name
            for t in threading.enumerate()
            if t.name not in threads_before and "rollback-ipp" in t.name
        ]
        assert new_ipp_threads == []
    finally:
        blocker.close()

    if fds_before >= 0:
        assert proc.num_fds() - fds_before <= 1


@requires_full_printing
async def test_mes_packaging_line_declarative_with_ipp_e2e() -> None:
    """Run all 8 devices from examples/mes_packaging_line/profile_with_ipp.yaml declaratively."""
    from examples.mes_packaging_line.line_controller import (
        LineEndpoints,
        run_packaging_cycle,
        submit_ipp_dispatch_manifest,
    )

    cfg = EngineConfig.from_file(MES_IPP_PROFILE)
    async with SimulationHarness(cfg, ephemeral_ports=True) as harness:
        endpoints = LineEndpoints(
            weigh_scale=harness.get_address("weigh-scale"),
            conveyor_plc=harness.get_address("conveyor-plc"),
            energy_meter=harness.get_address("line-energy-meter"),
            temp_controller=harness.get_address("sealer-temp-ctrl"),
            product_labeler=harness.get_address("product-labeler"),
            shipping_labeler=harness.get_address("shipping-labeler"),
            packing_receipt=harness.get_address("packing-receipt"),
        )
        cycle = await run_packaging_cycle(endpoints, lot_id="LOT-M40-IPP", copies=1)

        ipp_host, ipp_port = harness.get_address("dispatch-ipp-printer")
        ipp_uri = f"ipp://{ipp_host}:{ipp_port}/ipp/print"
        bol = build_synthetic_pdf(
            [SyntheticPdfPage(width_mm=210.0, height_mm=297.0, title=f"BOL {cycle.lot_id}")]
        )
        qa = build_synthetic_pdf(
            [SyntheticPdfPage(width_mm=210.0, height_mm=297.0, title=f"QA {cycle.lot_id}")]
        )
        res = await asyncio.to_thread(
            submit_ipp_dispatch_manifest,
            ipp_uri,
            cycle,
            [("bol.pdf", bol), ("qa.pdf", qa)],
        )
        assert res.job_state == int(IppJobState.COMPLETED)
        assert res.documents_submitted == 2
        assert res.impressions_completed == 2

        ipp_store = get_printer_store("dispatch-ipp-printer")
        assert ipp_store is not None
        jobs = ipp_store.list_jobs()
        assert len(jobs) == 1
        assert jobs[0].completeness == RenderCompleteness.COMPLETE
        assert jobs[0].page_count == 2


@requires_ipp
def test_virtrig_run_cli_with_declarative_ipp_profile(tmp_path: Path) -> None:
    """Launch ``virtrig run`` subprocess with a YAML ``ipp_server`` profile and print live."""
    profile = tmp_path / "cli_ipp.yaml"
    profile.write_text(
        "seed: 40\n"
        "devices:\n"
        "  - id: cli-ipp\n"
        "    protocol: ipp_server\n"
        "    transport:\n"
        "      type: tcp\n"
        "      host: 127.0.0.1\n"
        "      port: 0\n"
        "    protocol_options:\n"
        "      printer_name: CLI-Declarative-IPP\n"
        "      default_media: a4\n"
        "      isolate_render_process: false\n",
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "virtrig.cli", "run", str(profile)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        ready_line = ""
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            line = proc.stdout.readline()
            if "READY cli-ipp ->" in line:
                ready_line = line.strip()
                break
            if proc.poll() is not None:
                break
        stderr_tail = proc.stderr.read() if (not ready_line and proc.stderr is not None) else ""
        assert ready_line, f"Did not receive READY line; rc={proc.poll()} stderr={stderr_tail!r}"
        # Format: READY cli-ipp -> 127.0.0.1:<port> (protocol=ipp_server)
        addr_part = ready_line.split("->", 1)[1].strip().split(" ", 1)[0]
        uri = f"ipp://{addr_part}/ipp/print"
        st, _, groups = _ipp_call(uri, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert st == IppStatus.SUCCESSFUL_OK
        assert groups[0]["printer-name"] == ["CLI-Declarative-IPP"]
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5.0)

    # Also verify graceful timed shutdown via --duration
    res = subprocess.run(
        [sys.executable, "-m", "virtrig.cli", "run", str(profile), "--duration", "0.3"],
        capture_output=True,
        text=True,
        timeout=15.0,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert "READY cli-ipp ->" in res.stdout


@requires_ipp
def test_declarative_ipp_initial_fault_expect_continue_and_cancel_job() -> None:
    """Verify initial_state fault, HTTP Expect: 100-continue, and Cancel-Job recovery."""
    cfg = EngineConfig(
        seed=40,
        devices=[
            DeviceConfig(
                id="ipp-fault-init",
                protocol="ipp_server",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                initial_state={"printer_status": PrinterStatus.COVER_OPEN.value},
                protocol_options={"isolate_render_process": False},
            )
        ],
    )
    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        host, port = sim.get_address("ipp-fault-init")
        uri = f"ipp://{host}:{port}/ipp/print"

        # Initial cover_open reflected immediately on Get-Printer-Attributes
        st, _, groups = _ipp_call(uri, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert st == IppStatus.SUCCESSFUL_OK
        assert groups[0]["printer-state"] == [int(IppPrinterState.STOPPED)]
        assert "cover-open-error" in groups[0]["printer-state-reasons"]

        # Recover to ready and send Create-Job with Expect: 100-continue over raw TCP
        sim.set_state("ipp-fault-init", {"printer_status": PrinterStatus.READY.value})
        req_body = build_ipp_request_bytes(
            int(IppOperation.CREATE_JOB),
            request_id=7,
            operation_attrs=[
                (0x47, "attributes-charset", "utf-8"),
                (0x48, "attributes-natural-language", "en"),
                (0x45, "printer-uri", uri),
                (0x42, "requesting-user-name", "tester"),
                (0x42, "job-name", "Cancel-Me"),
            ],
        )
        headers = (
            f"POST /ipp/print HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Content-Type: application/ipp\r\n"
            f"Expect: 100-continue\r\n"
            f"Content-Length: {len(req_body)}\r\n"
            f"Connection: close\r\n\r\n"
        ).encode("ascii")
        with socket.create_connection((host, port), timeout=5.0) as sock:
            sock.sendall(headers)
            interim = sock.recv(1024)
            assert interim.startswith(b"HTTP/1.1 100 Continue\r\n\r\n")
            sock.sendall(req_body)
            resp_buf = bytearray()
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                resp_buf.extend(chunk)
        _, raw_ipp = bytes(resp_buf).split(b"\r\n\r\n", 1)
        st_c, _, _, cg = decode_ipp_response(raw_ipp)
        assert st_c == IppStatus.SUCCESSFUL_OK
        job_id = int(cg[0]["job-id"][0])

        # Cancel held job cleanly
        st_cancel, _, _ = _ipp_call(
            uri,
            IppOperation.CANCEL_JOB,
            request_id=8,
            op_attrs=[(0x21, "job-id", job_id), (0x42, "requesting-user-name", "tester")],
        )
        assert st_cancel == IppStatus.SUCCESSFUL_OK
        st_get, _, jg = _ipp_call(
            uri,
            IppOperation.GET_JOB_ATTRIBUTES,
            request_id=9,
            op_attrs=[(0x21, "job-id", job_id)],
        )
        assert st_get == IppStatus.SUCCESSFUL_OK
        assert jg[0]["job-state"] == [int(IppJobState.CANCELED)]
