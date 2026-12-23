"""Advanced RFC 8010/8011 IPP printer simulation tests (Milestone 37 Phase 3).

Covers multi-page documents, multi-document jobs (Create-Job + multiple
Send-Document + Close-Job), Cancel-Job during submission and mid-rendering,
printer/job state transitions, paper-out/cover-open/paused/offline/busy faults,
concurrent bounded queues, abrupt TCP disconnection recovery, media geometry,
and real independent CUPS ``ipptool`` verification.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import http.client
import importlib.util
import os
import socket
import subprocess
import time
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest

from virtrig.printing import (
    IppJobState,
    IppOperation,
    IppPrinterConfig,
    IppPrinterState,
    IppServerConfig,
    IppStatus,
    MediaConfig,
    PrintAssertions,
    PrinterStatus,
    RenderCompleteness,
    SecurityLimits,
    SyntheticPdfPage,
    VirtualIppPrinter,
    VirtualIppServer,
    build_ipp_request_bytes,
    build_synthetic_pdf,
    decode_ipp_response,
    detect_ippeveprinter,
)

HAS_IPP_RENDER = (
    importlib.util.find_spec("PIL") is not None
    and importlib.util.find_spec("pypdfium2") is not None
)
PROVIDER = detect_ippeveprinter()
HAS_IPPTOOL = HAS_IPP_RENDER and PROVIDER.ipptool_path is not None
HAS_LIVE_CUPS = HAS_IPP_RENDER and PROVIDER.available and PROVIDER.ipptool_path is not None

_NO_PROXY_ENV = {
    k: v
    for k, v in os.environ.items()
    if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
}

requires_ipp_render = pytest.mark.skipif(
    not HAS_IPP_RENDER,
    reason="Optional virtrig[printing-ipp] dependencies (Pillow, pypdfium2) not installed",
)


def _send_ipp(
    uri: str,
    op: IppOperation,
    *,
    request_id: int = 1,
    op_attrs: list[tuple[int, str, Any]] | None = None,
    job_attrs: list[tuple[int, str, Any]] | None = None,
    document_data: bytes = b"",
    chunked: bool = False,
    timeout: float = 10.0,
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
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        if chunked:
            conn.putrequest("POST", "/ipp/print")
            conn.putheader("Content-Type", "application/ipp")
            conn.putheader("Transfer-Encoding", "chunked")
            conn.endheaders()
            step = 1024
            for i in range(0, len(payload), step):
                chunk = payload[i : i + step]
                conn.send(f"{len(chunk):x}\r\n".encode("ascii") + chunk + b"\r\n")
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
        assert resp.status == 200, f"HTTP {resp.status}: {body[:200]!r}"
    finally:
        conn.close()
    status, _rid, resp_op, groups = decode_ipp_response(body)
    return status, resp_op, groups


def _wait_job_state(
    uri: str, job_id: int, target: set[int], *, timeout: float = 10.0
) -> dict[str, list[Any]]:
    deadline = time.monotonic() + timeout
    last: dict[str, list[Any]] = {}
    while time.monotonic() < deadline:
        st, _op, groups = _send_ipp(
            uri,
            IppOperation.GET_JOB_ATTRIBUTES,
            op_attrs=[(0x21, "job-id", job_id), (0x42, "requesting-user-name", "tester")],
        )
        assert st == IppStatus.SUCCESSFUL_OK
        assert groups
        last = groups[0]
        if int(last["job-state"][0]) in target:
            return last
        time.sleep(0.02)
    raise AssertionError(f"Job {job_id} did not reach {target}; last={last}")


def test_ipp_server_config_security_guardrails() -> None:
    cfg = IppServerConfig()
    assert cfg.host == "127.0.0.1"
    assert cfg.max_queued_jobs == 16
    assert cfg.isolate_render_process is True

    with pytest.raises(ValueError, match="loopback"):
        IppServerConfig(host="0.0.0.0")
    with pytest.raises(ValueError, match="Privileged ports"):
        IppServerConfig(port=631)


@requires_ipp_render
def test_ipp_server_multidoc_create_send_close_and_multipage_geometry() -> None:
    """Create-Job + multiple Send-Document (last-document=false/true) + Close-Job + geometry."""
    doc1 = build_synthetic_pdf(
        [
            SyntheticPdfPage(210.0, 297.0, title="DOC1 PAGE1 A4"),
            SyntheticPdfPage(210.0, 297.0, title="DOC1 PAGE2 A4"),
        ]
    )
    doc2 = build_synthetic_pdf(
        [
            SyntheticPdfPage(210.0, 297.0, title="DOC2 PAGE1 A4"),
        ]
    )

    with VirtualIppServer(
        IppServerConfig(
            device_id="ipp-adv-multi",
            printer_name="AdvMultiDoc",
            render_dpi=150,
            custom_media=(
                MediaConfig(name="Badge120x180", width_mm=120.0, height_mm=180.0, dpi=150),
            ),
            isolate_render_process=False,
        )
    ) as srv:
        # 1) Capabilities advertise multiple-document-jobs-supported=True
        st, _op, groups = _send_ipp(srv.uri, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert st == IppStatus.SUCCESSFUL_OK
        pattrs = groups[0]
        assert pattrs["multiple-document-jobs-supported"] == [True]
        assert pattrs["printer-state"] == [int(IppPrinterState.IDLE)]
        assert pattrs["printer-state-reasons"] == ["none"]

        # 2) Validate-Job accepts valid PDF & rejects unsupported format/media
        st_ok, _, _ = _send_ipp(
            srv.uri,
            IppOperation.VALIDATE_JOB,
            op_attrs=[(0x49, "document-format", "application/pdf")],
            job_attrs=[(0x44, "media", "iso_a4_210x297mm"), (0x21, "copies", 2)],
        )
        assert st_ok == IppStatus.SUCCESSFUL_OK

        st_bad_fmt, _, _ = _send_ipp(
            srv.uri,
            IppOperation.VALIDATE_JOB,
            op_attrs=[(0x49, "document-format", "application/postscript")],
        )
        assert st_bad_fmt == IppStatus.CLIENT_ERROR_DOCUMENT_FORMAT_NOT_SUPPORTED

        st_bad_media, _, _ = _send_ipp(
            srv.uri,
            IppOperation.VALIDATE_JOB,
            job_attrs=[(0x44, "media", "iso_a0_841x1189mm")],
        )
        assert st_bad_media == IppStatus.CLIENT_ERROR_ATTRIBUTES_OR_VALUES_NOT_SUPPORTED

        # 3) Multi-document job via Create-Job -> Send-Document(false) -> Send-Document(true)
        st, _, jg = _send_ipp(
            srv.uri,
            IppOperation.CREATE_JOB,
            op_attrs=[
                (0x42, "requesting-user-name", "tester"),
                (0x42, "job-name", "MultiDoc-Dispatch"),
            ],
            job_attrs=[(0x44, "media", "iso_a4_210x297mm"), (0x21, "copies", 2)],
        )
        assert st == IppStatus.SUCCESSFUL_OK
        jid = int(jg[0]["job-id"][0])
        assert int(jg[0]["job-state"][0]) == int(IppJobState.PENDING_HELD)

        st, _, jg1 = _send_ipp(
            srv.uri,
            IppOperation.SEND_DOCUMENT,
            op_attrs=[
                (0x21, "job-id", jid),
                (0x42, "requesting-user-name", "tester"),
                (0x42, "document-name", "invoice.pdf"),
                (0x49, "document-format", "application/pdf"),
                (0x22, "last-document", False),
            ],
            document_data=doc1,
            chunked=True,  # exercise Transfer-Encoding: chunked too
        )
        assert st == IppStatus.SUCCESSFUL_OK
        assert int(jg1[0]["job-state"][0]) == int(IppJobState.PENDING_HELD)
        assert int(jg1[0]["number-of-documents"][0]) == 1

        st, _, jg2 = _send_ipp(
            srv.uri,
            IppOperation.SEND_DOCUMENT,
            op_attrs=[
                (0x21, "job-id", jid),
                (0x42, "requesting-user-name", "tester"),
                (0x42, "document-name", "packing-slip.pdf"),
                (0x49, "document-format", "application/pdf"),
                (0x22, "last-document", True),
            ],
            document_data=doc2,
        )
        assert st == IppStatus.SUCCESSFUL_OK
        assert int(jg2[0]["number-of-documents"][0]) == 2

        done = _wait_job_state(srv.uri, jid, {int(IppJobState.COMPLETED)})
        assert int(done["job-impressions-completed"][0]) == 6  # 3 pages * 2 copies

        # Subsequent Send-Document to closed/completed job rejected per RFC 8011
        st_late, _, _ = _send_ipp(
            srv.uri,
            IppOperation.SEND_DOCUMENT,
            op_attrs=[
                (0x21, "job-id", jid),
                (0x49, "document-format", "application/pdf"),
                (0x22, "last-document", True),
            ],
            document_data=doc2,
        )
        assert st_late == IppStatus.CLIENT_ERROR_NOT_POSSIBLE

        assertions = PrintAssertions(srv.store, device_id="ipp-adv-multi")
        stored = assertions.wait_for_jobs(1, timeout=5.0)[0]
        assertions.assert_complete(stored)
        assert stored.page_count == 3
        assert stored.copies == 2
        assertions.assert_text_present(stored, "DOC1 PAGE1 A4", page_index=0)
        assertions.assert_text_present(stored, "DOC1 PAGE2 A4", page_index=1)
        assertions.assert_text_present(stored, "DOC2 PAGE1 A4", page_index=2)
        doc_diags = [d for d in stored.diagnostics if d.code == "IPP_DOCUMENT_METADATA"]
        assert len(doc_diags) == 2

        # 4) Create-Job + Send-Document(last=false) + Close-Job + Landscape A5 & 300 DPI geometry
        a5_pdf = build_synthetic_pdf([SyntheticPdfPage(148.0, 210.0, title="A5 LANDSCAPE 300DPI")])
        st, _, cg = _send_ipp(
            srv.uri,
            IppOperation.CREATE_JOB,
            op_attrs=[(0x42, "job-name", "CloseJob-A5")],
            job_attrs=[
                (0x44, "media", "iso_a5_148x210mm"),
                (0x23, "orientation-requested", 4),  # landscape
                (0x44, "print-color-mode", "monochrome"),
                (0x32, "printer-resolution", (300, 300, 3)),
            ],
        )
        assert st == IppStatus.SUCCESSFUL_OK
        jid2 = int(cg[0]["job-id"][0])
        st, _, _ = _send_ipp(
            srv.uri,
            IppOperation.SEND_DOCUMENT,
            op_attrs=[
                (0x21, "job-id", jid2),
                (0x49, "document-format", "application/pdf"),
                (0x22, "last-document", False),
            ],
            document_data=a5_pdf,
        )
        assert st == IppStatus.SUCCESSFUL_OK
        st, _, _ = _send_ipp(
            srv.uri,
            IppOperation.CLOSE_JOB,
            op_attrs=[(0x21, "job-id", jid2)],
        )
        assert st == IppStatus.SUCCESSFUL_OK
        _wait_job_state(srv.uri, jid2, {int(IppJobState.COMPLETED)})

        job2 = assertions.wait_for_jobs(2, timeout=5.0)[1]
        assert job2.pages[0].dpi == 300
        assert job2.pages[0].width_px > job2.pages[0].height_px
        assert abs(job2.pages[0].width_px - round(210.0 * 300 / 25.4)) <= 3
        assert abs(job2.pages[0].height_px - round(148.0 * 300 / 25.4)) <= 3
        from PIL import Image

        with Image.open(BytesIO(job2.pages[0].png_bytes)) as im:
            assert im.mode == "L"


@requires_ipp_render
def test_ipp_server_cancel_during_submission_and_during_rendering() -> None:
    """Cancel-Job works both during multi-doc submission (pending-held) and mid-rendering."""
    pdf = build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, title="Cancel Target")])

    with VirtualIppServer(
        IppServerConfig(
            device_id="ipp-adv-cancel",
            printer_name="AdvCancel",
            isolate_render_process=False,
        )
    ) as srv:
        # A) Cancel during document submission (after Create-Job + Send-Document(last=false))
        st, _, cg = _send_ipp(
            srv.uri, IppOperation.CREATE_JOB, op_attrs=[(0x42, "job-name", "CancelDuringSubmit")]
        )
        assert st == IppStatus.SUCCESSFUL_OK
        jid_sub = int(cg[0]["job-id"][0])

        st, _, _ = _send_ipp(
            srv.uri,
            IppOperation.SEND_DOCUMENT,
            op_attrs=[
                (0x21, "job-id", jid_sub),
                (0x49, "document-format", "application/pdf"),
                (0x22, "last-document", False),
            ],
            document_data=pdf,
        )
        assert st == IppStatus.SUCCESSFUL_OK

        st, _, cresp = _send_ipp(
            srv.uri, IppOperation.CANCEL_JOB, op_attrs=[(0x21, "job-id", jid_sub)]
        )
        assert st == IppStatus.SUCCESSFUL_OK
        assert int(cresp[0]["job-state"][0]) == int(IppJobState.CANCELED)
        assert cresp[0]["job-state-reasons"] == ["job-canceled-by-user"]

        # Further Send-Document on canceled job MUST fail
        st_after, _, _ = _send_ipp(
            srv.uri,
            IppOperation.SEND_DOCUMENT,
            op_attrs=[
                (0x21, "job-id", jid_sub),
                (0x49, "document-format", "application/pdf"),
                (0x22, "last-document", True),
            ],
            document_data=pdf,
        )
        assert st_after == IppStatus.CLIENT_ERROR_NOT_POSSIBLE
        assert len(srv.store.list_jobs()) == 0

        # B) Cancel mid-rendering (while processing)
        srv.set_processing_delay(2.0)
        st, _, pg = _send_ipp(
            srv.uri,
            IppOperation.PRINT_JOB,
            op_attrs=[
                (0x42, "job-name", "CancelMidRender"),
                (0x49, "document-format", "application/pdf"),
            ],
            document_data=pdf,
        )
        assert st == IppStatus.SUCCESSFUL_OK
        jid_rend = int(pg[0]["job-id"][0])

        _wait_job_state(srv.uri, jid_rend, {int(IppJobState.PROCESSING)})
        # Printer state must reflect processing(4)
        _, _, pattrs = _send_ipp(srv.uri, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert pattrs[0]["printer-state"] == [int(IppPrinterState.PROCESSING)]

        t0 = time.monotonic()
        st, _, c2 = _send_ipp(
            srv.uri, IppOperation.CANCEL_JOB, op_attrs=[(0x21, "job-id", jid_rend)]
        )
        assert st == IppStatus.SUCCESSFUL_OK
        assert int(c2[0]["job-state"][0]) == int(IppJobState.CANCELED)
        # Worker must wake immediately (well under the 2.0s delay)
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            _, _, pa = _send_ipp(srv.uri, IppOperation.GET_PRINTER_ATTRIBUTES)
            if pa[0]["printer-state"] == [int(IppPrinterState.IDLE)]:
                break
            time.sleep(0.02)
        assert time.monotonic() - t0 < 1.2
        assert len(srv.store.list_jobs()) == 0

        # Canceling an already-canceled job returns client-error-not-possible
        st_dup, _, _ = _send_ipp(
            srv.uri, IppOperation.CANCEL_JOB, op_attrs=[(0x21, "job-id", jid_rend)]
        )
        assert st_dup == IppStatus.CLIENT_ERROR_NOT_POSSIBLE


@requires_ipp_render
def test_ipp_server_faults_paused_cover_paperout_busy_offline_and_recovery() -> None:
    """Verify paper-out, cover-open, paused, busy, and offline transitions + recovery."""
    pdf = build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, title="Fault Recovery Doc")])

    with VirtualIppServer(
        IppServerConfig(
            device_id="ipp-adv-faults",
            printer_name="AdvFaults",
            isolate_render_process=False,
        )
    ) as srv:
        # Paper-out, cover-open, paused all report STOPPED(5) with RFC 8011 state-reasons
        for status, expected_reason in (
            (PrinterStatus.MEDIA_OUT, "media-empty-error"),
            (PrinterStatus.COVER_OPEN, "cover-open-error"),
            (PrinterStatus.PAUSED, "paused"),
        ):
            srv.set_status(status)
            st, _, pa = _send_ipp(srv.uri, IppOperation.GET_PRINTER_ATTRIBUTES)
            assert st == IppStatus.SUCCESSFUL_OK
            assert pa[0]["printer-state"] == [int(IppPrinterState.STOPPED)]
            assert pa[0]["printer-state-reasons"] == [expected_reason]

        # Job submitted while PAUSED pauses in processing-stopped(6) and resumes on READY
        st, _, pg = _send_ipp(
            srv.uri,
            IppOperation.PRINT_JOB,
            op_attrs=[
                (0x42, "job-name", "PausedJob"),
                (0x49, "document-format", "application/pdf"),
            ],
            document_data=pdf,
        )
        assert st == IppStatus.SUCCESSFUL_OK
        jid = int(pg[0]["job-id"][0])
        paused_state = _wait_job_state(srv.uri, jid, {int(IppJobState.PROCESSING_STOPPED)})
        assert paused_state["job-state-reasons"] == ["printer-stopped"]

        srv.set_status(PrinterStatus.READY)
        _wait_job_state(srv.uri, jid, {int(IppJobState.COMPLETED)})
        assert len(srv.store.list_jobs()) == 1

        # Busy / buffer-full rejects new jobs with server-error-busy (0x0507)
        srv.set_status(PrinterStatus.BUFFER_FULL)
        _, _, pa_busy = _send_ipp(srv.uri, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert pa_busy[0]["printer-is-accepting-jobs"] == [False]
        assert pa_busy[0]["printer-state-reasons"] == ["spool-area-full-warning"]
        st_busy, _, _ = _send_ipp(
            srv.uri,
            IppOperation.PRINT_JOB,
            op_attrs=[(0x49, "document-format", "application/pdf")],
            document_data=pdf,
        )
        assert st_busy == IppStatus.SERVER_ERROR_BUSY
        srv.set_status(PrinterStatus.READY)

        # Offline refuses TCP connections, then recovers on exact same port & URI
        saved_port = srv.port
        saved_uri = srv.uri
        srv.set_offline(True)
        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", saved_port), timeout=0.5)

        srv.set_offline(False)
        assert srv.port == saved_port
        st_up, _, pa_up = _send_ipp(saved_uri, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert st_up == IppStatus.SUCCESSFUL_OK
        assert pa_up[0]["printer-state"] == [int(IppPrinterState.IDLE)]


@requires_ipp_render
def test_ipp_server_concurrent_jobs_bounded_queue_and_disconnect_recovery() -> None:
    """Verify bounded queue backpressure, concurrent completion, and disconnect recovery."""
    pdf = build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, title="Queued Job")])

    with VirtualIppServer(
        IppServerConfig(
            device_id="ipp-adv-queue",
            printer_name="AdvQueue",
            max_queued_jobs=2,
            processing_delay_seconds=0.25,
            isolate_render_process=False,
        )
    ) as srv:
        # 1) Abrupt TCP disconnects mid-header, mid-body, and mid-chunked stream
        for raw_garbage in (
            b"POST /ipp/print HTTP/1.1\r\nHost: localhost\r\n",
            b"POST /ipp/print HTTP/1.1\r\nContent-Length: 4096\r\n\r\n\x02\x00\x00\x02",
            b"POST /ipp/print HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n100\r\npartial",
        ):
            with socket.create_connection(("127.0.0.1", srv.port), timeout=2.0) as s:
                s.sendall(raw_garbage)
                time.sleep(0.02)

        # 2) Submit 4 concurrent jobs against max_queued_jobs=2 (2 accepted, 2 BUSY)
        def _submit(idx: int) -> tuple[int, int | None]:
            st, _, groups = _send_ipp(
                srv.uri,
                IppOperation.PRINT_JOB,
                request_id=idx + 1,
                op_attrs=[
                    (0x42, "job-name", f"Concurrent-{idx}"),
                    (0x49, "document-format", "application/pdf"),
                ],
                document_data=pdf,
            )
            jid = int(groups[0]["job-id"][0]) if st == IppStatus.SUCCESSFUL_OK and groups else None
            return st, jid

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(_submit, range(4)))

        accepted = [jid for st, jid in results if st == IppStatus.SUCCESSFUL_OK and jid is not None]
        rejected_busy = [st for st, _ in results if st == IppStatus.SERVER_ERROR_BUSY]
        assert len(accepted) == 2
        assert len(rejected_busy) == 2

        for jid in accepted:
            _wait_job_state(srv.uri, jid, {int(IppJobState.COMPLETED)}, timeout=8.0)

        # After queue drains, new job succeeds cleanly & Get-Jobs(completed) lists them
        srv.set_processing_delay(0.0)
        st_post, jid_post = _submit(99)
        assert st_post == IppStatus.SUCCESSFUL_OK and jid_post is not None
        _wait_job_state(srv.uri, jid_post, {int(IppJobState.COMPLETED)})

        st_gj, _, gj_groups = _send_ipp(
            srv.uri,
            IppOperation.GET_JOBS,
            op_attrs=[(0x44, "which-jobs", "completed")],
        )
        assert st_gj == IppStatus.SUCCESSFUL_OK
        assert len(gj_groups) == 3
        assert len(srv.store.list_jobs()) == 3


@pytest.mark.skipif(
    not HAS_IPPTOOL,
    reason="Requires virtrig[printing-ipp] and upstream CUPS ipptool",
)
def test_virtual_ipp_server_validated_by_official_cups_ipptool(tmp_path: Path) -> None:
    """Validate VirtRig's RFC 8010/8011 server directly using upstream CUPS ipptool."""
    assert PROVIDER.ipptool_path is not None
    doc1 = tmp_path / "doc1.pdf"
    doc2 = tmp_path / "doc2.pdf"
    doc1.write_bytes(build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, title="IPPTOOL DOC 1")]))
    doc2.write_bytes(build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, title="IPPTOOL DOC 2")]))

    test_script = tmp_path / "multidoc_rfc8011.test"
    test_script.write_text(
        f"""{{
    NAME "Get-Printer-Attributes advertises multi-doc support"
    OPERATION Get-Printer-Attributes
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    STATUS successful-ok
    EXPECT multiple-document-jobs-supported OF-TYPE boolean WITH-VALUE true
    EXPECT printer-state OF-TYPE enum WITH-VALUE 3
}}
{{
    NAME "Create-Job for 2-document job"
    OPERATION Create-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name ipptool-tester
    ATTR name job-name "ipptool-multidoc"
    GROUP job-attributes-tag
    ATTR keyword media iso_a4_210x297mm
    STATUS successful-ok
    EXPECT job-id OF-TYPE integer DEFINE-VALUE MJID
    EXPECT job-state OF-TYPE enum WITH-VALUE 4
}}
{{
    NAME "Send-Document #1 (last-document=false)"
    OPERATION Send-Document
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR integer job-id $MJID
    ATTR name requesting-user-name ipptool-tester
    ATTR name document-name "doc1.pdf"
    ATTR mimeMediaType document-format application/pdf
    ATTR boolean last-document false
    FILE "{doc1}"
    STATUS successful-ok
    EXPECT job-state OF-TYPE enum WITH-VALUE 4
    EXPECT number-of-documents OF-TYPE integer WITH-VALUE 1
}}
{{
    NAME "Send-Document #2 (last-document=true)"
    OPERATION Send-Document
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR integer job-id $MJID
    ATTR name requesting-user-name ipptool-tester
    ATTR name document-name "doc2.pdf"
    ATTR mimeMediaType document-format application/pdf
    ATTR boolean last-document true
    FILE "{doc2}"
    STATUS successful-ok
    EXPECT number-of-documents OF-TYPE integer WITH-VALUE 2
}}
{{
    NAME "Create-Job and Cancel-Job"
    OPERATION Create-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name ipptool-tester
    ATTR name job-name "ipptool-cancel"
    STATUS successful-ok
    EXPECT job-id OF-TYPE integer DEFINE-VALUE CJID
}}
{{
    NAME "Cancel-Job"
    OPERATION Cancel-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR integer job-id $CJID
    ATTR name requesting-user-name ipptool-tester
    STATUS successful-ok
}}
{{
    NAME "Verify Canceled State"
    OPERATION Get-Job-Attributes
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR integer job-id $CJID
    ATTR name requesting-user-name ipptool-tester
    STATUS successful-ok
    EXPECT job-state OF-TYPE enum WITH-VALUE 7
}}
""",
        encoding="utf-8",
    )

    with VirtualIppServer(
        IppServerConfig(
            device_id="ipp-ipptool-srv",
            printer_name="VirtRig-RFC8011",
            isolate_render_process=True,
        )
    ) as srv:
        res = subprocess.run(
            [PROVIDER.ipptool_path, "-4", "-tv", srv.uri, str(test_script)],
            capture_output=True,
            text=True,
            env=_NO_PROXY_ENV,
            timeout=20.0,
            check=False,
        )
        assert res.returncode == 0, f"ipptool failed:\n{res.stdout}\n{res.stderr}"

        assertions = PrintAssertions(srv.store, device_id="ipp-ipptool-srv")
        job = assertions.wait_for_jobs(1, timeout=10.0)[0]
        assertions.assert_complete(job)
        assert job.page_count == 2
        assertions.assert_text_present(job, "IPPTOOL DOC 1", page_index=0)
        assertions.assert_text_present(job, "IPPTOOL DOC 2", page_index=1)


@pytest.mark.skipif(
    not HAS_LIVE_CUPS,
    reason="Requires virtrig[printing-ipp] plus upstream CUPS ippeveprinter and ipptool",
)
def test_cups_ippeveprinter_mid_processing_cancel_busy_and_disconnect_recovery(
    tmp_path: Path,
) -> None:
    """Verify CUPS ippeveprinter busy rejection, mid-processing cancel, and TCP recovery."""
    assert PROVIDER.ipptool_path is not None
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, title="CUPS Recovery")]))

    t_print = tmp_path / "print.test"
    t_print.write_text(
        f"""{{
    NAME "Print-Job"
    OPERATION Print-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name tester
    ATTR name job-name "cups-job"
    ATTR mimeMediaType document-format application/pdf
    FILE "{pdf}"
    STATUS successful-ok
    EXPECT job-id OF-TYPE integer DEFINE-VALUE JID
}}
""",
        encoding="utf-8",
    )
    t_busy = tmp_path / "busy.test"
    t_busy.write_text(
        f"""{{
    NAME "Concurrent Print-Job Expect Busy"
    OPERATION Print-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR name requesting-user-name tester
    ATTR name job-name "busy-job"
    ATTR mimeMediaType document-format application/pdf
    FILE "{pdf}"
    STATUS server-error-busy
}}
""",
        encoding="utf-8",
    )
    t_cancel = tmp_path / "cancel1.test"
    t_cancel.write_text(
        """{
    NAME "Cancel Processing Job 1"
    OPERATION Cancel-Job
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    ATTR integer job-id 1
    ATTR name requesting-user-name tester
    STATUS successful-ok
}
""",
        encoding="utf-8",
    )

    with VirtualIppPrinter(
        IppPrinterConfig(
            device_id="cups-adv-1",
            printer_name="CupsAdvProbe",
            limits=SecurityLimits(),
            isolate_render_process=False,
        )
    ) as printer:
        # 1) Mid-processing busy + Cancel-Job
        printer.set_processing_delay(2.5)
        r1 = subprocess.run(
            [PROVIDER.ipptool_path, "-4", "-t", printer.uri, str(t_print)],
            capture_output=True,
            text=True,
            env=_NO_PROXY_ENV,
            timeout=10.0,
            check=False,
        )
        assert r1.returncode == 0, r1.stdout + r1.stderr
        time.sleep(0.25)

        r_busy = subprocess.run(
            [PROVIDER.ipptool_path, "-4", "-t", printer.uri, str(t_busy)],
            capture_output=True,
            text=True,
            env=_NO_PROXY_ENV,
            timeout=10.0,
            check=False,
        )
        assert r_busy.returncode == 0, r_busy.stdout + r_busy.stderr

        r_cancel = subprocess.run(
            [PROVIDER.ipptool_path, "-4", "-t", printer.uri, str(t_cancel)],
            capture_output=True,
            text=True,
            env=_NO_PROXY_ENV,
            timeout=10.0,
            check=False,
        )
        assert r_cancel.returncode == 0, r_cancel.stdout + r_cancel.stderr

        # 2) Clear delay and poll printer-state until idle (avoid fixed sleep across CUPS versions)
        printer.set_processing_delay(0.0)
        t_idle = tmp_path / "idle.test"
        t_idle.write_text(
            """{
    NAME "Check Printer Idle"
    OPERATION Get-Printer-Attributes
    GROUP operation-attributes-tag
    ATTR charset attributes-charset utf-8
    ATTR naturalLanguage attributes-natural-language en
    ATTR uri printer-uri $uri
    STATUS successful-ok
    EXPECT printer-state OF-TYPE enum WITH-VALUE 3
}
""",
            encoding="utf-8",
        )
        idle_deadline = time.monotonic() + 8.0
        while time.monotonic() < idle_deadline:
            r_idle = subprocess.run(
                [PROVIDER.ipptool_path, "-4", "-t", printer.uri, str(t_idle)],
                capture_output=True,
                text=True,
                env=_NO_PROXY_ENV,
                timeout=5.0,
                check=False,
            )
            if r_idle.returncode == 0:
                break
            time.sleep(0.1)
        else:
            raise AssertionError("CUPS ippeveprinter did not return to idle after Cancel-Job")

        with socket.create_connection(("127.0.0.1", printer.port), timeout=2.0) as s:
            s.sendall(
                b"POST /ipp/print HTTP/1.1\r\nHost: localhost\r\n"
                b"Content-Type: application/ipp\r\nContent-Length: 4096\r\n\r\n\x02\x00"
            )
            time.sleep(0.05)

        r2 = subprocess.run(
            [PROVIDER.ipptool_path, "-4", "-t", printer.uri, str(t_print)],
            capture_output=True,
            text=True,
            env=_NO_PROXY_ENV,
            timeout=10.0,
            check=False,
        )
        assert r2.returncode == 0, r2.stdout + r2.stderr
        assertions = PrintAssertions(printer.store, device_id="cups-adv-1")
        jobs = assertions.wait_for_jobs(1, timeout=10.0)
        assert jobs[-1].completeness == RenderCompleteness.COMPLETE


# ---------------------------------------------------------------------------
# Milestone 38 Phase 3: Deep VirtualIppServer RFC 8010/8011 & Security Hardening
# ---------------------------------------------------------------------------


def _raw_http_exchange(port: int, raw: bytes, *, chunk_size: int = 0) -> bytes:
    with socket.create_connection(("127.0.0.1", port), timeout=5.0) as sock:
        sock.settimeout(5.0)
        if chunk_size > 0:
            for i in range(0, len(raw), chunk_size):
                sock.sendall(raw[i : i + chunk_size])
        else:
            sock.sendall(raw)
        out = bytearray()
        while True:
            try:
                data = sock.recv(4096)
            except (TimeoutError, ConnectionResetError):
                break
            if not data:
                break
            out.extend(data)
        return bytes(out)


@requires_ipp_render
def test_ipp_server_rfc8010_collections_malformed_attrs_and_http_smuggling_guards() -> None:
    """Regression for IPP-DEF-1, IPP-DEF-2, IPP-DEF-3: collections, RFC 8011 validation & HTTP."""
    from virtrig.printing.ipp_server import decode_ipp_request

    # 1) RFC 8010 media-col collection attribute (begCollection 0x34 / memberAttrName 0x4A / 0x37)
    def _pack_raw(tag: int, name: bytes, val: bytes) -> bytes:
        return (
            bytes([tag]) + len(name).to_bytes(2, "big") + name + len(val).to_bytes(2, "big") + val
        )

    pdf = build_synthetic_pdf([SyntheticPdfPage(148.0, 210.0, title="MEDIA-COL A5")])
    with VirtualIppServer(
        IppServerConfig(device_id="ipp-harden-1", isolate_render_process=False)
    ) as srv:
        ipp_buf = bytearray(b"\x02\x00\x00\x02\x00\x00\x00\x01\x01")
        ipp_buf.extend(_pack_raw(0x47, b"attributes-charset", b"utf-8"))
        ipp_buf.extend(_pack_raw(0x48, b"attributes-natural-language", b"en"))
        ipp_buf.extend(_pack_raw(0x45, b"printer-uri", srv.uri.encode("ascii")))
        ipp_buf.extend(_pack_raw(0x49, b"document-format", b"application/pdf"))
        ipp_buf.append(0x02)  # job-attributes-tag
        ipp_buf.extend(_pack_raw(0x34, b"media-col", b""))
        ipp_buf.extend(_pack_raw(0x4A, b"", b"media-size-name"))
        ipp_buf.extend(_pack_raw(0x44, b"", b"iso_a5_148x210mm"))
        ipp_buf.extend(_pack_raw(0x37, b"", b""))
        ipp_buf.append(0x03)
        ipp_buf.extend(pdf)

        parsed = decode_ipp_request(bytes(ipp_buf))
        assert parsed.job_attrs["media-col"] == [{"media-size-name": ["iso_a5_148x210mm"]}]

        # Deliver over 1-byte fragmented TCP HTTP request!
        http_req = (
            f"POST /ipp/print HTTP/1.1\r\nHost: 127.0.0.1\r\n"
            f"Content-Type: application/ipp\r\nContent-Length: {len(ipp_buf)}\r\n\r\n"
        ).encode("ascii") + bytes(ipp_buf)
        raw_resp = _raw_http_exchange(srv.port, http_req, chunk_size=1)
        assert raw_resp.startswith(b"HTTP/1.1 200 OK\r\n")
        resp_body = raw_resp.split(b"\r\n\r\n", 1)[1]
        st, _rid, _op, groups = decode_ipp_response(resp_body)
        assert st == IppStatus.SUCCESSFUL_OK
        assert groups[0]["media"] == ["iso_a5_148x210mm"]
        jid = int(groups[0]["job-id"][0])
        _wait_job_state(srv.uri, jid, {int(IppJobState.COMPLETED)})

        # IPP-DEF-7: completed job clears raw document buffers while preserving document_count
        rec = srv.get_job_record(jid)
        assert rec is not None
        assert rec.document_count == 1
        assert rec.documents == []

        # 2) Reject unsupported IPP major version (9.0), unsupported charset, missing attrs, bad op
        bad_ver = build_ipp_request_bytes(
            int(IppOperation.GET_PRINTER_ATTRIBUTES),
            version=(9, 0),
            operation_attrs=[
                (0x47, "attributes-charset", "utf-8"),
                (0x48, "attributes-natural-language", "en"),
                (0x45, "printer-uri", srv.uri),
            ],
        )
        r_ver = _raw_http_exchange(
            srv.port,
            f"POST /ipp/print HTTP/1.1\r\nContent-Length: {len(bad_ver)}\r\n\r\n".encode("ascii")
            + bad_ver,
        )
        assert decode_ipp_response(r_ver.split(b"\r\n\r\n", 1)[1])[0] == (
            IppStatus.SERVER_ERROR_VERSION_NOT_SUPPORTED
        )

        bad_cs = build_ipp_request_bytes(
            int(IppOperation.GET_PRINTER_ATTRIBUTES),
            operation_attrs=[
                (0x47, "attributes-charset", "iso-8859-1"),
                (0x48, "attributes-natural-language", "en"),
                (0x45, "printer-uri", srv.uri),
            ],
        )
        r_cs = _raw_http_exchange(
            srv.port,
            f"POST /ipp/print HTTP/1.1\r\nContent-Length: {len(bad_cs)}\r\n\r\n".encode("ascii")
            + bad_cs,
        )
        assert decode_ipp_response(r_cs.split(b"\r\n\r\n", 1)[1])[0] == (
            IppStatus.CLIENT_ERROR_CHARSET_NOT_SUPPORTED
        )

        # Invalid orientation-requested & invalid which-jobs
        st_ori, _, _ = _send_ipp(
            srv.uri,
            IppOperation.VALIDATE_JOB,
            job_attrs=[(0x23, "orientation-requested", 99)],
        )
        assert st_ori == IppStatus.CLIENT_ERROR_ATTRIBUTES_OR_VALUES_NOT_SUPPORTED

        st_wj, _, _ = _send_ipp(
            srv.uri,
            IppOperation.GET_JOBS,
            op_attrs=[(0x44, "which-jobs", "bogus-filter")],
        )
        assert st_wj == IppStatus.CLIENT_ERROR_ATTRIBUTES_OR_VALUES_NOT_SUPPORTED

        # Empty Send-Document with last-document=false rejected per RFC 8011
        st_cj, _, cg = _send_ipp(srv.uri, IppOperation.CREATE_JOB)
        assert st_cj == IppStatus.SUCCESSFUL_OK
        cjid = int(cg[0]["job-id"][0])
        st_empty, _, _ = _send_ipp(
            srv.uri,
            IppOperation.SEND_DOCUMENT,
            op_attrs=[(0x21, "job-id", cjid), (0x22, "last-document", False)],
            document_data=b"",
        )
        assert st_empty == IppStatus.CLIENT_ERROR_BAD_REQUEST
        _send_ipp(srv.uri, IppOperation.CANCEL_JOB, op_attrs=[(0x21, "job-id", cjid)])

        # 3) HTTP smuggling & malformed chunked / header framing guards
        for bad_http, expected_prefix in (
            (
                b"POST /ipp/print HTTP/1.1\r\nContent-Length: 10\r\nContent-Length: 20\r\n\r\n",
                b"HTTP/1.1 400",
            ),
            (
                b"POST /ipp/print HTTP/1.1\r\n"
                b"Transfer-Encoding: chunked\r\nContent-Length: 5\r\n\r\n",
                b"HTTP/1.1 400",
            ),
            (
                b"POST /ipp/print HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n-5\r\nabcde\r\n",
                b"HTTP/1.1 400",
            ),
            (
                b"POST /ipp/print HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n4\r\nabcdXX",
                b"HTTP/1.1 400",
            ),
            (
                b"POST /ipp/print HTTP/1.1\r\n" + b"X-Pad: " + b"A" * 17000 + b"\r\n\r\n",
                b"HTTP/1.1 431",
            ),
        ):
            resp = _raw_http_exchange(srv.port, bad_http)
            assert resp.startswith(expected_prefix), (bad_http[:60], resp[:80])


@requires_ipp_render
def test_ipp_server_slow_client_timeout_connection_cap_and_graceful_shutdown() -> None:
    """Regression for IPP-DEF-2 & IPP-DEF-8: slowloris 408, connection cap 503, offline/shutdown."""
    pdf = build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, title="Slowloris Survivor")])

    with VirtualIppServer(
        IppServerConfig(
            device_id="ipp-harden-slow",
            max_concurrent_connections=2,
            request_timeout_seconds=0.4,
            isolate_render_process=False,
        )
    ) as srv:
        # 1) Hold 2 slow sockets -> 3rd connection rejected with 503 Service Unavailable
        s1 = socket.create_connection(("127.0.0.1", srv.port), timeout=2.0)
        s2 = socket.create_connection(("127.0.0.1", srv.port), timeout=2.0)
        try:
            s1.sendall(b"POST /ipp/print HTTP/1.1\r\nHost: 127.0.0.1\r\n")
            s2.sendall(b"POST /ipp/print HTTP/1.1\r\nHost: 127.0.0.1\r\n")
            time.sleep(0.05)

            r503 = _raw_http_exchange(
                srv.port, b"POST /ipp/print HTTP/1.1\r\nContent-Length: 0\r\n\r\n"
            )
            assert r503.startswith(b"HTTP/1.1 503"), r503[:80]

            # Wait for slow clients to hit total request_timeout_seconds -> 408 Request Timeout
            s1.settimeout(2.0)
            s1_reply = s1.recv(256)
            assert s1_reply.startswith(b"HTTP/1.1 408"), s1_reply
        finally:
            s1.close()
            s2.close()

        time.sleep(0.1)
        # Server recovers cleanly and processes Print-Job
        st, _, pg = _send_ipp(
            srv.uri,
            IppOperation.PRINT_JOB,
            op_attrs=[(0x49, "document-format", "application/pdf")],
            document_data=pdf,
        )
        assert st == IppStatus.SUCCESSFUL_OK
        _wait_job_state(srv.uri, int(pg[0]["job-id"][0]), {int(IppJobState.COMPLETED)})

        # IPP-DEF-8: concurrent set_offline toggling alongside active polling must not deadlock
        def _poll_loop() -> None:
            for _ in range(10):
                with contextlib.suppress(OSError, http.client.HTTPException):
                    _send_ipp(srv.uri, IppOperation.GET_PRINTER_ATTRIBUTES, timeout=0.5)
                time.sleep(0.01)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_poll_loop)
            srv.set_offline(True)
            time.sleep(0.05)
            srv.set_offline(False)
            f1.result(timeout=5.0)

        st_ok, _, _ = _send_ipp(srv.uri, IppOperation.GET_PRINTER_ATTRIBUTES)
        assert st_ok == IppStatus.SUCCESSFUL_OK


@requires_ipp_render
def test_ipp_server_subprocess_cancel_concurrent_fault_resume_and_multi_printer_isolation() -> None:
    """Regression for IPP-DEF-4, IPP-DEF-5 & multi-printer isolation with isolated PDFium."""
    pdf = build_synthetic_pdf(
        [SyntheticPdfPage(210.0, 297.0, title=f"Page {i}") for i in range(1, 5)]
    )
    with (
        VirtualIppServer(
            IppServerConfig(
                device_id="ipp-iso-a",
                printer_name="PrinterA",
                isolate_render_process=True,
            )
        ) as srv_a,
        VirtualIppServer(
            IppServerConfig(
                device_id="ipp-iso-b",
                printer_name="PrinterB",
                isolate_render_process=True,
            )
        ) as srv_b,
    ):
        assert srv_a.port != srv_b.port

        # 1) Fault on PrinterA pauses 2 queued jobs in PROCESSING_STOPPED; PrinterB stays IDLE
        srv_a.set_status(PrinterStatus.MEDIA_OUT)
        st1, _, g1 = _send_ipp(
            srv_a.uri,
            IppOperation.PRINT_JOB,
            op_attrs=[(0x49, "document-format", "application/pdf")],
            document_data=pdf,
        )
        st2, _, g2 = _send_ipp(
            srv_a.uri,
            IppOperation.PRINT_JOB,
            op_attrs=[(0x49, "document-format", "application/pdf")],
            document_data=pdf,
        )
        assert st1 == IppStatus.SUCCESSFUL_OK and st2 == IppStatus.SUCCESSFUL_OK
        jid1, jid2 = int(g1[0]["job-id"][0]), int(g2[0]["job-id"][0])
        _wait_job_state(srv_a.uri, jid1, {int(IppJobState.PROCESSING_STOPPED)})
        _wait_job_state(srv_a.uri, jid2, {int(IppJobState.PROCESSING_STOPPED)})

        # PrinterB completes jobs independently while PrinterA is faulted
        st_b, _, gb = _send_ipp(
            srv_b.uri,
            IppOperation.PRINT_JOB,
            op_attrs=[(0x49, "document-format", "application/pdf")],
            document_data=pdf,
        )
        assert st_b == IppStatus.SUCCESSFUL_OK
        _wait_job_state(srv_b.uri, int(gb[0]["job-id"][0]), {int(IppJobState.COMPLETED)})
        assert len(srv_b.store.list_jobs()) == 1
        assert len(srv_a.store.list_jobs()) == 0

        # Recover PrinterA -> BOTH queued jobs transition out of PROCESSING_STOPPED and complete
        srv_a.set_status(PrinterStatus.READY)
        _wait_job_state(srv_a.uri, jid1, {int(IppJobState.COMPLETED)}, timeout=15.0)
        _wait_job_state(srv_a.uri, jid2, {int(IppJobState.COMPLETED)}, timeout=15.0)
        assert len(srv_a.store.list_jobs()) == 2

        # 2) Isolated subprocess Cancel-Job + graceful shutdown during active delayed workload
        srv_b.set_processing_delay(1.5)
        st_c, _, gc = _send_ipp(
            srv_b.uri,
            IppOperation.PRINT_JOB,
            op_attrs=[(0x49, "document-format", "application/pdf")],
            document_data=pdf,
        )
        assert st_c == IppStatus.SUCCESSFUL_OK
        jid_c = int(gc[0]["job-id"][0])
        _wait_job_state(srv_b.uri, jid_c, {int(IppJobState.PROCESSING)})
        t0 = time.monotonic()
        st_can, _, _ = _send_ipp(
            srv_b.uri, IppOperation.CANCEL_JOB, op_attrs=[(0x21, "job-id", jid_c)]
        )
        assert st_can == IppStatus.SUCCESSFUL_OK
        assert time.monotonic() - t0 < 1.0
        assert len(srv_b.store.list_jobs()) == 1


@requires_ipp_render
def test_ipp_workload_benchmark_accounting_assertions() -> None:
    """Verify IPP benchmark independently inspects PDF pages and rejects accounting mismatches."""
    from scripts.ipp_workload_benchmark import (
        inspect_pdf_page_count,
        run_multidoc_benchmark,
        validate_ipp_benchmark_accounting,
    )

    pdf3 = build_synthetic_pdf(
        [SyntheticPdfPage(210.0, 297.0, title=f"Page {i}") for i in range(1, 4)]
    )
    assert inspect_pdf_page_count(pdf3) == 3

    # Exact symmetric 2 docs x 3 pages = 6 pages/job -> 2 jobs = 4 docs, 12 pages
    res = run_multidoc_benchmark(
        isolate=False,
        n_jobs=2,
        workers=2,
        doc_page_counts=(3, 3),
        label="test-3p-3p",
    )
    assert res["documents_per_job"] == 2
    assert res["pages_per_document"] == [3, 3]
    assert res["pages_per_job"] == 6
    assert res["documents_rendered"] == 4
    assert res["pages_rendered"] == 12
    assert res["impressions_completed_total"] == 12
    assert res["verified_png_pages"] == 12
    assert res["errors"] == 0

    # Negative check: mismatched page count (e.g. claiming 2 docs x 3 pages = 6 with only 3 pages)
    with pytest.raises(AssertionError, match="Rendered page count mismatch"):
        validate_ipp_benchmark_accounting(
            jobs_submitted=24,
            doc_page_counts=(3, 3),
            jobs_completed=24,
            documents_rendered=48,
            pages_rendered=72,
            impressions_completed_total=72,
            verified_png_pages=72,
            errors=0,
        )

    # Negative check: mismatched document count
    with pytest.raises(AssertionError, match="Rendered document count mismatch"):
        validate_ipp_benchmark_accounting(
            jobs_submitted=12,
            doc_page_counts=(2, 1),
            jobs_completed=12,
            documents_rendered=12,
            pages_rendered=36,
            impressions_completed_total=36,
            verified_png_pages=36,
            errors=0,
        )
