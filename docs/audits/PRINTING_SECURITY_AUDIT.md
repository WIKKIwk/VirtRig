# Virtual Printing Lab — Security Qualification Audit (`v0.7.0-rc.1`)

> **Audit Date:** `2026-12-11`  
> **Release Candidate:** `v0.7.0-rc.1` (`virtrig==0.7.0rc1`)  
> **Scope:** `src/virtrig/printing/` (`zpl_parser.py`, `escpos_parser.py`, `backends.py`, `adapters.py`, `barcodes.py`, `document_renderer.py`, `_render_worker.py`, `ipp.py`, `inspector.py`, `store.py`, `media.py`, `models.py`)

---

## 1. Security Model & Honest Sandbox Boundary

All incoming print streams (ZPL II, ESC/POS, IPP PDF, PWG Raster, JPEG/PNG, plain text) are treated as **untrusted input**. VirtRig enforces defense-in-depth bounds across size, page count, per-page and cumulative pixel counts, rendering time, output size, loopback network binding, symlink guards, and subprocess separation.

> **Explicit Unresolved Security Boundary:** Running `pypdfium2` inside a dedicated short-lived child Python subprocess (`virtrig.printing._render_worker`) with `timeout=max_render_seconds`, `RLIMIT_CPU`, and `RLIMIT_FSIZE` provides **crash containment and resource/DoS protection**, **NOT a complete operating-system kernel security sandbox**. The child worker runs under the invoking user's UID without OS-level `seccomp-bpf`, AppArmor/SELinux, macOS Seatbelt, or Linux network-namespace isolation. Processing adversarial, untrusted PDFs from hostile external networks should additionally run inside an OS container or unprivileged sandboxed CI runner.

---

## 2. Confirmed Defects Found & Remediated Before `v0.7.0-rc.1`

Every finding below was identified during Milestone 20 security qualification, fixed in `src/virtrig/printing/`, and covered by automated regression tests in [`tests/test_printing_reliability_and_security.py`](../../tests/test_printing_reliability_and_security.py):

| ID | Severity | Affected Module(s) | Finding | Remediation & Verification |
| :--- | :---: | :--- | :--- | :--- |
| **`SEC-P1`** | Medium | `models.py`, `document_renderer.py`, `backends.py` | `max_pixels` was enforced per page only; a 50-page PDF or multi-label ZPL stream near the per-page cap could allocate up to `50 × 16M` pixels (~2.25 GB RGB). | Added `SecurityLimits.max_total_pixels_per_job` (default `64_000_000`) and cumulative pixel accounting across multi-page PDF, PWG Raster, and multi-label ZPL rendering (`MAX_TOTAL_PIXELS_EXCEEDED`). Verified by unit tests. |
| **`SEC-P2`** | Medium | `ipp.py` | `ippeveprinter` was invoked with `-k` (keep spool files) without unlinking ingested spool files or `.prn` sidecars, allowing unbounded disk growth; `_process_envelope` also lacked an explicit `is_symlink()` check prior to `.resolve()`. | Added explicit `is_symlink()` refusal, verified resolved parent equals private `0o700` spool dir, and deterministically unlinked ingested spool + `.prn` files in a `finally:` block. Verified `0` leftover spool files after 100 IPP jobs. |
| **`SEC-P3`** | Low | `ipp.py` | `_SAFE_PRINTER_NAME_RE` allowed a leading hyphen (e.g., `"-v"` or `"--pam-service"`), which `ippeveprinter` would parse as a CLI flag rather than the positional printer name. | Tightened regex to `^[A-Za-z0-9][A-Za-z0-9._ -]{0,63}$` so option-flag injection is impossible. Verified by `test_sec_p3_rejects_leading_dash_cli_argument_injection`. |
| **`SEC-P4`** | Low | `document_renderer.py`, `_render_worker.py` | Parent read worker `response.json` without checking file size first, and worker enforced `RLIMIT_CPU` without `RLIMIT_FSIZE`. | Added `max_resp_bytes` check before reading `resp_path` (`RENDER_OUTPUT_TOO_LARGE`) and POSIX `RLIMIT_FSIZE` cap inside `_render_worker.py`. |
| **`SEC-P5`** | Low | `inspector.py`, `store.py` | `PrintJobInspectorServer` lacked `Content-Security-Policy`, `X-Frame-Options`, `Cache-Control: no-store`, and `Content-Disposition: attachment` on `/raw`; `host="::1"` failed due to default `AF_INET`; `store.export_job` did not reject pre-existing target symlinks before writing. | Added full defensive HTTP headers, `Content-Disposition: attachment` on `/raw`, `_IPv6ThreadingHTTPServer` (`AF_INET6`) + `[::1]` URL formatting, and explicit `is_symlink()` check in `PrintJobStore.export_job()`. Verified by `test_sec_p5_inspector_security_headers_ipv6_and_export_symlink_guard`. |
| **`SEC-P6`** | High (Reliability/DoS) | `ipp.py` | `ippeveprinter` was launched with `stdout=subprocess.PIPE` without a reader, causing a 64 KiB pipe-buffer deadlock after ~40–60 IPP jobs. | Redirected `ippeveprinter` output to a private `0o700` temporary log file closed on termination and cleaned up on `stop()`. Verified by 100-job IPP stress test (`0` deadlocks). |

---

## 3. Comprehensive Security Checklist

| Security Control Area | Status | Verification Evidence |
| :--- | :---: | :--- |
| **PDFium subprocess isolation** | Verified (Crash/DoS) | `isolate_process=True` default executes `python -m virtrig.printing._render_worker` with `timeout=max_render_seconds`, stripped proxy env vars, `RLIMIT_CPU`, and `RLIMIT_FSIZE`. Corrupt PDFs return `PDF_LOAD_ERROR` cleanly. |
| **Native memory beyond `tracemalloc`** | Measured & Bounded | Measured OS `ru_maxrss` during full 1,000 ZPL + 1,000 ESC/POS + 100 multi-page IPP stress run (`71.70 MiB` steady max RSS). Native PDFium allocations are bounded indirectly via `max_job_bytes`, `max_pixels`, `max_total_pixels_per_job`, and short-lived worker process exit (OS reclaims all native memory after every job). |
| **Decompression & allocation bombs** | Verified | `Pillow` `Image.MAX_IMAGE_PIXELS = limits.max_pixels` catches forged 50,000×50,000 PNG headers; PWG Raster validates `width * height` and cumulative pixels before allocating buffers; ZPL `^GF` validates `total_bytes <= max_job_bytes` and `bw * bh <= max_pixels`. |
| **Malformed PDF & PWG Raster inputs** | Verified | Corrupt PDF (`PDF_LOAD_ERROR`), truncated PWG Raster (`TRUNCATED_PWG_RASTER` / `INVALID_PWG_RASTER`), and `application/postscript` (`UNSUPPORTED_FORMAT`, never invokes Ghostscript) all fail cleanly with explicit diagnostics. |
| **Path traversal & symlink handling** | Verified | `PrintJobStore.export_job()` sanitizes job IDs, rejects symlinks, and enforces `candidate.parent == base`; ZPL host-file commands (`^DF`, `^XF`, `^XG`, `^ID`, `^IL`, `^IS`) are blocked; IPP `_process_envelope()` rejects symlinks and external paths. |
| **Subprocess argument & shell injection** | Verified | No `shell=True` anywhere; `ippeveprinter` hook trampoline quotes internal paths with `shlex.quote` and forwards `"$1"` strictly quoted; `printer_name` enforces `^[A-Za-z0-9][A-Za-z0-9._ -]{0,63}$`. |
| **Concurrent state mutations** | Verified | `PrintJobStore` and `VirtualIppPrinter` guard shared state with `threading.RLock`; thermal adapter `on_disconnect` / `_ingest_and_render_job` ordering verified across 15× rapid fault/recovery race loops. |
| **Inspector server exposure** | Verified | Strictly loopback-only (`127.0.0.1`, `localhost`, `::1`), strictly read-only (`GET` only, zero VirtRig control endpoints, preserving Issue #5), HTML-escaped, `nosniff`, `X-Frame-Options: DENY`, `CSP`, `Cache-Control: no-store`, `Content-Disposition: attachment` on `/raw`. |
| **IPv4 & IPv6 loopback binding** | Verified | `VirtualIppPrinter` (`-n localhost -r off --no-web-forms`) verified via `lsof` listening solely on `127.0.0.1:<port>` + `[::1]:<port>`; `PrintJobInspectorServer` verified on both `127.0.0.1` and `::1`. |
| **Dependency vulnerabilities & licenses** | Verified | Core runtime (`pydantic`, `PyYAML`, `pymodbus`): `0` OSV CVEs, permissive MIT/BSD/PSF. Optional extras (`pillow==13.0.0`, `python-barcode==0.16.1`, `segno==1.6.6`, `zxing-cpp==3.2.1`, `pypdfium2==5.15.2`): `0` OSV CVEs, 100% permissive licenses. |

---

## 4. Documented Unresolved Security Boundaries

1. **No OS kernel sandbox around PDFium:** As noted in §1, child-process isolation contains crashes and CPU/file/time blowups, not kernel-level privilege/filesystem/network syscalls if a zero-day memory-corruption vulnerability in native C++ PDFium were exploited. Use container isolation when rendering untrusted third-party PDFs in multi-tenant environments.
2. **POSIX `RLIMIT_AS` intentionally omitted:** Setting tight virtual-address-space limits (`RLIMIT_AS`) breaks PDFium/Python shared-library `mmap` reservations on 64-bit Linux and macOS even when physical RSS is small (`< 80 MiB`). Memory bounds are therefore enforced via `max_job_bytes`, `max_pixels`, `max_total_pixels_per_job`, `max_pages_per_job`, and process-per-job OS reclamation.
3. **Optional mDNS (`enable_mdns=True`):** Disabled by default (`-r off`). Enabling it broadcasts the virtual printer on the local subnet and should only be used on isolated lab networks.
