"""Instrumented IPP workload benchmark with strict document/page accounting assertions.

Verifies generated PDF fixture page counts independently with ``pypdfium2``,
measures concurrent multi-document ``VirtualIppServer`` throughput (both in-process
and isolated subprocess rendering), verifies mid-render ``Cancel-Job`` turnaround,
and enforces hard accounting assertions so reported document/page counts can never
diverge from actual rendered artifacts.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import http.client
import json
import os
import statistics
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import psutil

from virtrig.printing import (
    IppJobState,
    IppOperation,
    IppServerConfig,
    IppStatus,
    SyntheticPdfPage,
    VirtualIppServer,
    build_ipp_request_bytes,
    build_synthetic_pdf,
    decode_ipp_response,
)

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def inspect_pdf_page_count(pdf_bytes: bytes) -> int:
    """Independently inspect a PDF payload's page count using ``pypdfium2``."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        return len(doc)
    finally:
        doc.close()


def validate_ipp_benchmark_accounting(
    *,
    jobs_submitted: int,
    doc_page_counts: tuple[int, ...],
    jobs_completed: int,
    documents_rendered: int,
    pages_rendered: int,
    impressions_completed_total: int,
    verified_png_pages: int,
    errors: int,
) -> None:
    """Assert exact correspondence between submitted workload and rendered IPP artifacts."""
    if jobs_submitted <= 0:
        raise AssertionError(f"jobs_submitted must be positive, got {jobs_submitted}")
    if not doc_page_counts or any(p <= 0 for p in doc_page_counts):
        raise AssertionError(f"doc_page_counts must contain positive counts, got {doc_page_counts}")

    expected_docs_per_job = len(doc_page_counts)
    expected_pages_per_job = sum(doc_page_counts)
    expected_docs_total = jobs_submitted * expected_docs_per_job
    expected_pages_total = jobs_submitted * expected_pages_per_job

    if errors != 0:
        raise AssertionError(f"Expected 0 benchmark errors, got {errors}")
    if jobs_completed != jobs_submitted:
        raise AssertionError(
            f"Completed job count mismatch: expected {jobs_submitted}, got {jobs_completed}"
        )
    if documents_rendered != expected_docs_total:
        raise AssertionError(
            f"Rendered document count mismatch: expected {expected_docs_total} "
            f"({jobs_submitted} jobs x {expected_docs_per_job} docs/job), got {documents_rendered}"
        )
    if pages_rendered != expected_pages_total:
        raise AssertionError(
            f"Rendered page count mismatch: expected {expected_pages_total} "
            f"({jobs_submitted} jobs x {expected_pages_per_job} pages/job from {doc_page_counts}), "
            f"got {pages_rendered}"
        )
    if impressions_completed_total != expected_pages_total:
        raise AssertionError(
            f"IPP job-impressions-completed mismatch: expected {expected_pages_total}, "
            f"got {impressions_completed_total}"
        )
    if verified_png_pages != expected_pages_total:
        raise AssertionError(
            f"Verified rendered PNG page count mismatch: expected {expected_pages_total}, "
            f"got {verified_png_pages}"
        )


def _send_ipp(
    uri: str,
    op: IppOperation,
    *,
    op_attrs: list[tuple[int, str, Any]] | None = None,
    document_data: bytes = b"",
) -> tuple[int, list[dict[str, list[Any]]]]:
    parsed = urlparse(uri)
    base_op: list[tuple[int, str, Any]] = [
        (0x47, "attributes-charset", "utf-8"),
        (0x48, "attributes-natural-language", "en"),
        (0x45, "printer-uri", uri),
    ]
    if op_attrs:
        base_op.extend(op_attrs)
    payload = build_ipp_request_bytes(int(op), operation_attrs=base_op, document_data=document_data)
    conn = http.client.HTTPConnection(
        parsed.hostname or "127.0.0.1", parsed.port or 631, timeout=30.0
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
            raise RuntimeError(f"Unexpected HTTP {resp.status}: {body[:160]!r}")
    finally:
        conn.close()
    st, _rid, _rop, groups = decode_ipp_response(body)
    return st, groups


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, round((p / 100.0) * (len(s) - 1))))
    return round(s[idx], 3)


def run_multidoc_benchmark(
    *,
    isolate: bool,
    n_jobs: int,
    workers: int,
    doc_page_counts: tuple[int, ...],
    label: str,
) -> dict[str, Any]:
    """Run an instrumented multi-document IPP workload with strict page/doc assertions."""
    pdf_fixtures: list[bytes] = []
    verified_fixture_pages: list[int] = []
    for doc_idx, page_cnt in enumerate(doc_page_counts, start=1):
        pages = [
            SyntheticPdfPage(210.0, 297.0, title=f"IPP BENCH {label} DOC{doc_idx} P{p_idx}")
            for p_idx in range(1, page_cnt + 1)
        ]
        pdf_bytes = build_synthetic_pdf(pages)
        actual_pdf_pages = inspect_pdf_page_count(pdf_bytes)
        if actual_pdf_pages != page_cnt:
            raise AssertionError(
                f"Fixture DOC{doc_idx} expected {page_cnt} PDF pages, "
                f"pypdfium2 inspected {actual_pdf_pages}"
            )
        pdf_fixtures.append(pdf_bytes)
        verified_fixture_pages.append(actual_pdf_pages)

    proc = psutil.Process(os.getpid())
    fds_before = proc.num_fds() if hasattr(proc, "num_fds") else -1
    rss_start = proc.memory_info().rss / (1024 * 1024)
    children_before = len(proc.children(recursive=True))

    latencies_ms: list[float] = []
    impressions_reported: list[int] = []
    errors = 0

    with VirtualIppServer(
        IppServerConfig(
            device_id=f"ipp-bench-{label}",
            max_queued_jobs=max(32, n_jobs),
            max_documents_per_job=max(8, len(doc_page_counts)),
            isolate_render_process=isolate,
        )
    ) as srv:

        def _submit_one(idx: int) -> tuple[float, int]:
            t0 = time.perf_counter()
            st, g = _send_ipp(
                srv.uri,
                IppOperation.CREATE_JOB,
                op_attrs=[(0x42, "job-name", f"{label}-{idx}")],
            )
            if st != IppStatus.SUCCESSFUL_OK:
                raise RuntimeError(f"Create-Job failed with status 0x{st:04x}")
            jid = int(g[0]["job-id"][0])
            for d_idx, doc_bytes in enumerate(pdf_fixtures):
                is_last = d_idx == len(pdf_fixtures) - 1
                sd_st, _ = _send_ipp(
                    srv.uri,
                    IppOperation.SEND_DOCUMENT,
                    op_attrs=[
                        (0x21, "job-id", jid),
                        (0x49, "document-format", "application/pdf"),
                        (0x22, "last-document", is_last),
                    ],
                    document_data=doc_bytes,
                )
                if sd_st != IppStatus.SUCCESSFUL_OK:
                    raise RuntimeError(f"Send-Document {d_idx + 1} failed with 0x{sd_st:04x}")
            deadline = time.monotonic() + 60.0
            while time.monotonic() < deadline:
                stg, gg = _send_ipp(
                    srv.uri, IppOperation.GET_JOB_ATTRIBUTES, op_attrs=[(0x21, "job-id", jid)]
                )
                if stg != IppStatus.SUCCESSFUL_OK:
                    raise RuntimeError(f"Get-Job-Attributes failed with 0x{stg:04x}")
                if int(gg[0]["job-state"][0]) == int(IppJobState.COMPLETED):
                    impr = int(gg[0].get("job-impressions-completed", [0])[0])
                    return (time.perf_counter() - t0) * 1000.0, impr
                time.sleep(0.01)
            raise TimeoutError(f"Job {jid} timed out")

        t_start = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_submit_one, i) for i in range(n_jobs)]
            for f in concurrent.futures.as_completed(futs):
                try:
                    lat, impr = f.result()
                    latencies_ms.append(lat)
                    impressions_reported.append(impr)
                except Exception:
                    errors += 1
        elapsed = time.perf_counter() - t_start
        rss_peak = proc.memory_info().rss / (1024 * 1024)

        stored_jobs = srv.store.list_jobs()
        stored_count = len(stored_jobs)
        total_pages = sum(j.page_count for j in stored_jobs)
        verified_png_pages = sum(
            1 for j in stored_jobs for p in j.pages if p.png_bytes.startswith(_PNG_SIGNATURE)
        )
        ipp_records = srv.list_job_records()
        documents_rendered = sum(r.document_count for r in ipp_records)
        impressions_total = sum(impressions_reported)

    time.sleep(0.1)
    fds_after = proc.num_fds() if hasattr(proc, "num_fds") else -1
    rss_end = proc.memory_info().rss / (1024 * 1024)
    children_after = len(proc.children(recursive=True))

    validate_ipp_benchmark_accounting(
        jobs_submitted=n_jobs,
        doc_page_counts=tuple(verified_fixture_pages),
        jobs_completed=stored_count,
        documents_rendered=documents_rendered,
        pages_rendered=total_pages,
        impressions_completed_total=impressions_total,
        verified_png_pages=verified_png_pages,
        errors=errors,
    )

    return {
        "label": label,
        "isolate_render_process": isolate,
        "jobs_submitted": n_jobs,
        "documents_per_job": len(verified_fixture_pages),
        "pages_per_document": verified_fixture_pages,
        "pages_per_job": sum(verified_fixture_pages),
        "jobs_completed": stored_count,
        "documents_rendered": documents_rendered,
        "pages_rendered": total_pages,
        "impressions_completed_total": impressions_total,
        "verified_png_pages": verified_png_pages,
        "workers": workers,
        "duration_s": round(elapsed, 3),
        "jobs_per_s": round(stored_count / elapsed, 2),
        "documents_per_s": round(documents_rendered / elapsed, 2),
        "pages_per_s": round(total_pages / elapsed, 2),
        "latency_ms": {
            "p50": _pct(latencies_ms, 50),
            "p95": _pct(latencies_ms, 95),
            "p99": _pct(latencies_ms, 99),
            "mean": round(statistics.mean(latencies_ms), 3) if latencies_ms else 0.0,
        },
        "rss_start_mb": round(rss_start, 2),
        "rss_peak_mb": round(rss_peak, 2),
        "rss_end_mb": round(rss_end, 2),
        "fd_delta": (fds_after - fds_before) if fds_before >= 0 else None,
        "orphan_children_delta": children_after - children_before,
        "errors": errors,
    }


def run_mid_render_cancel_benchmark(*, n_trials: int = 10) -> dict[str, Any]:
    """Measure Cancel-Job turnaround during active isolated PDF rendering."""
    pdf = build_synthetic_pdf([SyntheticPdfPage(210.0, 297.0, title="CANCEL TARGET")])
    if inspect_pdf_page_count(pdf) != 1:
        raise AssertionError("Cancel target PDF must contain exactly 1 page")

    proc = psutil.Process(os.getpid())
    children_before = len(proc.children(recursive=True))
    cancel_ms: list[float] = []

    with VirtualIppServer(
        IppServerConfig(
            device_id="ipp-bench-cancel",
            processing_delay_seconds=1.5,
            isolate_render_process=True,
        )
    ) as srv:
        for i in range(n_trials):
            st, g = _send_ipp(
                srv.uri,
                IppOperation.PRINT_JOB,
                op_attrs=[
                    (0x42, "job-name", f"cancel-{i}"),
                    (0x49, "document-format", "application/pdf"),
                ],
                document_data=pdf,
            )
            if st != IppStatus.SUCCESSFUL_OK:
                raise RuntimeError(f"Print-Job failed with 0x{st:04x}")
            jid = int(g[0]["job-id"][0])
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                _, gg = _send_ipp(
                    srv.uri, IppOperation.GET_JOB_ATTRIBUTES, op_attrs=[(0x21, "job-id", jid)]
                )
                if int(gg[0]["job-state"][0]) == int(IppJobState.PROCESSING):
                    break
                time.sleep(0.01)
            t0 = time.perf_counter()
            stc, gc = _send_ipp(srv.uri, IppOperation.CANCEL_JOB, op_attrs=[(0x21, "job-id", jid)])
            if stc != IppStatus.SUCCESSFUL_OK:
                raise RuntimeError(f"Cancel-Job failed with 0x{stc:04x}")
            if int(gc[0]["job-state"][0]) != int(IppJobState.CANCELED):
                raise AssertionError(f"Expected CANCELED, got {gc[0]['job-state']}")
            cancel_ms.append((time.perf_counter() - t0) * 1000.0)
        stored_after = len(srv.store.list_jobs())

    time.sleep(0.1)
    children_after = len(proc.children(recursive=True))
    if stored_after != 0:
        raise AssertionError(f"Canceled jobs leaked into store: {stored_after}")
    if children_after - children_before != 0:
        raise AssertionError(
            f"Orphan child processes left behind: {children_after - children_before}"
        )

    return {
        "trials": n_trials,
        "stored_jobs_leaked": stored_after,
        "cancel_turnaround_ms": {
            "p50": _pct(cancel_ms, 50),
            "p95": _pct(cancel_ms, 95),
            "p99": _pct(cancel_ms, 99),
            "max": round(max(cancel_ms), 3),
        },
        "orphan_children_delta": children_after - children_before,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Instrumented VirtRig IPP workload benchmark")
    parser.add_argument("--json-out", default=None, help="Optional JSON output file path")
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Run a smaller sanity workload (2 jobs per configuration, 2 cancel trials)",
    )
    args = parser.parse_args(argv)

    inproc_jobs = 2 if args.quick else 24
    iso_jobs = 2 if args.quick else 12
    workers = 2 if args.quick else 4
    cancel_trials = 2 if args.quick else 10

    res = {
        "multidoc_in_process_2p_1p": run_multidoc_benchmark(
            isolate=False,
            n_jobs=inproc_jobs,
            workers=workers,
            doc_page_counts=(2, 1),
            label="inproc-2p-1p",
        ),
        "multidoc_isolated_2p_1p": run_multidoc_benchmark(
            isolate=True,
            n_jobs=iso_jobs,
            workers=workers,
            doc_page_counts=(2, 1),
            label="isolated-2p-1p",
        ),
        "multidoc_in_process_3p_3p": run_multidoc_benchmark(
            isolate=False,
            n_jobs=inproc_jobs,
            workers=workers,
            doc_page_counts=(3, 3),
            label="inproc-3p-3p",
        ),
        "multidoc_isolated_3p_3p": run_multidoc_benchmark(
            isolate=True,
            n_jobs=iso_jobs,
            workers=workers,
            doc_page_counts=(3, 3),
            label="isolated-3p-3p",
        ),
        "mid_render_cancellation": run_mid_render_cancel_benchmark(n_trials=cancel_trials),
    }

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
