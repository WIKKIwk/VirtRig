# VirtualIppServer RFC 8010/8011 Hardening & Audit Report (Milestone 38)

- **Date:** 2026-12-22
- **Hardening Commit:** `9275bf5f4e312c52a11581a875b89cf6460f6071` (`main`)
- **Qualified Commit:** `5135056e89dc583ed072b288e8b56254ca2c7f49` (`main`)
- **Audited Modules:** `src/virtrig/printing/ipp_server.py`, `src/virtrig/printing/document_renderer.py`, `src/virtrig/printing/_render_worker.py`
- **Regression Suite:** `tests/test_ipp_advanced.py` (`26 passed` across `test_ipp_advanced.py`, `test_ipp_virtual_printing.py`, `test_mes_packaging_line.py`)
- **Cross-Platform CI:** [`#51044021035`](https://github.com/WIKKIwk/VirtRig/actions/runs/51044021035) attempt 2 (`15/16` PASS across Linux, macOS, and Windows including all 3 Optional Printing Extras jobs; only `Dependency & License Audit` fails on external `pillow==13.0.0` `GHSA-rr9w-vmjp-9cg9`)

---

## 1. Audit Scope & Protocol References

`VirtualIppServer` was independently audited against:

- **RFC 8010** — *Internet Printing Protocol/1.1: Encoding and Transport* (binary framing, delimiter tags, collection encoding `begCollection` `0x34` / `memberAttrName` `0x4A` / `endCollection` `0x37`, fixed-length value tags, HTTP framing).
- **RFC 8011** — *Internet Printing Protocol/1.1: Model and Semantics* (`version-number`, `request-id`, required operation attributes `attributes-charset`, `attributes-natural-language`, `printer-uri`, status codes `0x0400`/`0x040B`/`0x040D`/`0x0503`/`0x0506`, job & printer state transitions, multi-document `Create-Job`/`Send-Document`/`Close-Job`, `Cancel-Job`).

Existing compatibility with the upstream CUPS `ippeveprinter`-backed `VirtualIppPrinter` was verified preserved unchanged.

---

## 2. Confirmed Defects & Verified Fixes (`IPP-DEF-1` – `IPP-DEF-8`)

| ID | Category | Confirmed Defect | Verified Fix (`9275bf5`) | Regression Test |
| :--- | :--- | :--- | :--- | :--- |
| **`IPP-DEF-1`** | RFC 8010 Encoding | Binary parser lacked `begCollection`/`memberAttrName`/`endCollection` decoding (nested collections like `media-col` failed or corrupted subsequent attributes) and did not enforce exact byte lengths for fixed-size value tags (`integer`, `enum`, `boolean`, `resolution`, `rangeOfInteger`, `textWithLanguage`, `nameWithLanguage`). | Added recursive RFC 8010 collection parser with hard nesting depth cap (`<= 8`), `media-col.media-size-name` fallback resolution, and strict tag-length validation raising malformed-request errors (`0x0400`). | `test_ipp_server_rfc8010_collection_and_rfc8011_validation` |
| **`IPP-DEF-2`** | HTTP Transport / DoS | No concurrent connection cap, no total request timeout (vulnerable to slowloris headers/body), no header-line cap, and permissive handling of conflicting `Content-Length` + `Transfer-Encoding` or malformed chunk sizes. | Added `max_concurrent_connections` (default `64`, excess rejected with `HTTP/1.1 503 Service Unavailable` + clean `write_eof()`), `asyncio.timeout(request_timeout_seconds)` (`408 Request Timeout`), `64`-line header cap (`431`), and strict HTTP smuggling / malformed chunked-encoding rejection (`400 Bad Request`). | `test_ipp_server_http_smuggling_and_malformed_chunks`, `test_ipp_server_slow_client_timeout_connection_cap_and_graceful_shutdown` |
| **`IPP-DEF-3`** | RFC 8011 Semantics | Missing validation of unsupported IPP major versions (`version[0] not in (1, 2)`), non-positive `request-id`, missing `operation-attributes-tag` or mandatory `attributes-charset`/`attributes-natural-language`/`printer-uri`, unsupported charsets, and out-of-range `orientation-requested`/`which-jobs`. | Enforced RFC 8011 status codes: `0x0503` (`version-not-supported`), `0x0400` (`bad-request`), `0x040D` (`charset-not-supported`), and `0x040B` (`attributes-or-values-not-supported`). | `test_ipp_server_rfc8010_collection_and_rfc8011_validation` |
| **`IPP-DEF-4`** | Subprocess Cancellation | `render_document_bytes(..., isolate_render_process=True)` used blocking `subprocess.run(...)`, so `Cancel-Job` or `stop()` could not immediately abort an in-flight PDFium worker subprocess. | Added `cancel_event: threading.Event | None` to `render_document_bytes(...)`, switching to `subprocess.Popen` with responsive poll/wait and immediate `terminate()`/`kill()` cleanup (`0` orphan children). | `test_ipp_server_mid_render_cancellation_aborts_isolated_subprocess` |
| **`IPP-DEF-5`** | Concurrent Fault States | Faults injected mid-processing did not pause active multi-document rendering cleanly, and `set_status(PrinterStatus.READY)` left queued `PROCESSING_STOPPED` jobs stranded instead of transitioning them back to `PENDING`. | Added `_wait_if_faulted_during_processing` check between documents/stages and transitioned all queued `PROCESSING_STOPPED` jobs back to `PENDING` upon `READY` recovery. | `test_ipp_server_concurrent_fault_transitions_and_multi_instance_isolation` |
| **`IPP-DEF-6`** | Offline & Empty Multi-Doc | `set_offline(True)` raced with incoming `Create-Job`/`Print-Job` requests outside `_state_cv`, and empty `Send-Document` payloads with `last-document=false` were silently accepted. | Guarded offline checks inside `_state_cv` returning `SERVER_ERROR_NOT_ACCEPTING_JOBS` (`0x0506`) and rejected empty non-final `Send-Document` requests with `CLIENT_ERROR_BAD_REQUEST` (`0x0400`). | `test_ipp_server_rfc8010_collection_and_rfc8011_validation`, `test_ipp_server_concurrent_fault_transitions_and_multi_instance_isolation` |
| **`IPP-DEF-7`** | Memory Retention | Completed, aborted, and canceled `IppJobRecord.documents` retained raw submitted PDF bytes in memory for the lifetime of the job history. | Added `document_count` tracking and called `rec.documents.clear()` upon terminal state transitions (`COMPLETED`, `ABORTED`, `CANCELED`) while preserving rendered artifacts in `PrintJobStore`. | `test_ipp_server_concurrent_fault_transitions_and_multi_instance_isolation` |
| **`IPP-DEF-8`** | Concurrency Deadlock | `set_offline()` / `set_status()` called `asyncio.run_coroutine_threadsafe(...).result()` while holding `self._lock`, creating an ABBA lock-inversion deadlock if the event loop waited on `self._lock`. | Introduced dedicated `_lifecycle_lock` and moved all cross-thread event-loop synchronization calls outside `self._lock`. | `test_ipp_server_concurrent_fault_transitions_and_multi_instance_isolation` |

---

## 3. Dedicated IPP Workload Benchmark (`5135056` — Corrected in Milestone 39)

> **Correction Notice (Milestone 39, 2026-12-22):** The original Milestone 38 table below described the workloads as `"24 concurrent jobs × 2 PDF docs × 3 pages (72 pages)"` and `"12 concurrent jobs × 2 PDF docs × 3 pages (36 pages)"`, which reads ambiguously as `2 docs × 3 pages/doc = 6 pages/job` (`144` and `72` pages). Independent audit of the original M38 benchmark script confirmed that each job submitted **2 PDF documents totaling 3 pages per job** (`doc1 = 2 pages` + `doc2 = 1 page`), so the originally reported `pages_rendered` (`72` / `36`) and `pages_per_s` (`107.97` / `8.41`) were genuinely measured from `sum(j.page_count)` rather than miscalculated, while the prose wording was misleading and `"documents_rendered"` was computed as `stored_count * 2` instead of reading `IppJobRecord.document_count`.
>
> In Milestone 39, the benchmark was promoted into the version-controlled, fully instrumented [`scripts/ipp_workload_benchmark.py`](../../scripts/ipp_workload_benchmark.py) with independent `pypdfium2` fixture page inspection, actual `IppJobRecord.document_count` and `job-impressions-completed` verification, PNG signature checks on every rendered page, and hard assertions (`validate_ipp_benchmark_accounting`, tested in `tests/test_ipp_advanced.py`). Both the exact `[2, 1]` (`3` pages/job) workload and the symmetric `[3, 3]` (`6` pages/job -> `144` / `72` pages) workload are reported below.

### Original Milestone 38 Measurements (`5135056`, Actual Workload: `2` Docs `[2p, 1p]` = `3` Pages/Job)

| Workload | Actual Workload Composition | Throughput | Latency (`p50 / p95 / p99`) | RSS (`start -> peak -> end`) | Leaks / Errors |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Multi-doc in-process** | `24` concurrent jobs × `2` PDF docs (`doc1=2p`, `doc2=1p` => `3` pages/job, `48` docs, `72` pages, `4` workers) *(originally worded ambiguously as `2 PDF docs × 3 pages`)* | **`35.99 jobs/s`** (`107.97 pages/s`) | `99.60 / 157.09 / 179.02 ms` | `42.91 -> 89.55 -> 89.45 MB` | `0` errors, `fd_delta=0`, `orphan_delta=0` |
| **Multi-doc isolated subprocess** | `12` concurrent jobs × `2` PDF docs (`doc1=2p`, `doc2=1p` => `3` pages/job, `24` docs, `36` pages, `4` workers, `isolate_render_process=True`) | **`2.80 jobs/s`** (`8.41 pages/s`) | `1422.64 / 1430.56 / 1431.19 ms` | parent `89.47 -> 61.66 -> 61.58 MB` | `0` errors, `fd_delta=0`, `orphan_delta=0` |
| **Mid-render cancellation** | `10` trials cancelling active rendering via `Cancel-Job` | — | **`0.359 / 0.455 / 0.455 ms`** (`max 0.455 ms`) | — | `0` leaked jobs, `orphan_delta=0` |

### Instrumented Milestone 39 Measurements (`scripts/ipp_workload_benchmark.py` — Independent `pypdfium2` + PNG Page Verification)

| Workload | Verified Composition (`docs × pages/doc`) | Completed (`jobs / docs / pages / PNGs`) | Throughput (`jobs/s` / `docs/s` / `pages/s`) | Latency (`p50 / p95 / p99`) | Leaks / Errors |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **In-process `[2, 1]`** | `24` jobs × `2` docs (`2p + 1p = 3p/job`, `4` workers) | `24 / 48 / 72 / 72` | `25.61 / 51.23 / 76.84` | `108.04 / 372.22 / 397.64 ms` | `0` errors, `fd_delta=0`, `orphan=0` |
| **Isolated `[2, 1]`** | `12` jobs × `2` docs (`2p + 1p = 3p/job`, `4` workers) | `12 / 24 / 36 / 36` | `2.63 / 5.25 / 7.88` | `1495.47 / 1548.17 / 1567.57 ms` | `0` errors, `fd_delta=0`, `orphan=0` |
| **In-process `[3, 3]`** | `24` jobs × `2` docs (`3p + 3p = 6p/job`, `4` workers) | `24 / 48 / 144 / 144` | `19.60 / 39.21 / 117.62` | `198.82 / 213.44 / 218.32 ms` | `0` errors, `fd_delta=0`, `orphan=0` |
| **Isolated `[3, 3]`** | `12` jobs × `2` docs (`3p + 3p = 6p/job`, `4` workers) | `12 / 24 / 72 / 72` | `2.22 / 4.44 / 13.31` | `1810.22 / 1944.02 / 1958.06 ms` | `0` errors, `fd_delta=0`, `orphan=0` |
| **Mid-render cancellation** | `10` trials cancelling active isolated render | `0` leaked jobs | — | `0.253 / 0.633 / 0.633 ms` (`max 0.633 ms`) | `orphan=0` |

---

## 4. Honest Scope & Security Boundaries

- **Verified:** RFC 8010/8011 subset (`Get-Printer-Attributes`, `Validate-Job`, `Print-Job`, `Create-Job`, `Send-Document`, `Close-Job`, `Cancel-Job`, `Get-Job-Attributes`, `Get-Jobs`), HTTP/1.1 framing & smuggling rejection, bounded connections/timeouts/queues, responsive subprocess cancellation, and cross-platform execution on Linux, macOS, and Windows.
- **Not Claimed:** Official PWG IPP Everywhere™, Apple AirPrint™, or Mopria™ certification; TLS (`ipps://`) or HTTP authentication; LAN mDNS/DNS-SD discovery (intentionally out of scope and preserved for community Issue `#32`); OS kernel sandboxing (`seccomp`/AppArmor/Seatbelt) around `_render_worker`.
