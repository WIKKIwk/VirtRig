"""Optional, read-only, loopback-only local browser inspector for Virtual Printing Lab.

Security & architectural boundaries:
    - Binds strictly to loopback (``127.0.0.1``, ``localhost``, or ``::1``);
      non-loopback hosts are rejected.
    - Pure Python standard library (zero extra web dependencies or JS frameworks).
    - Strictly read-only inspection of ``PrintJobStore`` artifacts
      (HTML/JSON/PNG/PDF/SVG/raw); exposes zero VirtRig engine/fault/scenario
      control endpoints (preserves Issue #5).
    - Strict ``Content-Security-Policy: default-src 'none'`` (no inline scripts)
      and full ``html.escape`` on all dynamic fields to prevent HTML/XSS injection.
"""

from __future__ import annotations

import contextlib
import html
import json
import re
import socket
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from virtrig._cleanup import preserve_error
from virtrig.printing.models import (
    DiagnosticSeverity,
    PrintJob,
    RenderCompleteness,
)
from virtrig.printing.store import PrintJobStore

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_VALID_ZOOMS: tuple[str, ...] = ("fit", "50", "100", "150", "200")
_MAX_INLINE_RAW_PREVIEW_BYTES = 4096
_MAX_VISIBLE_PAGE_LINKS = 12


def _safe_filename(value: str, fallback: str = "job") -> str:
    return _SAFE_FILENAME_RE.sub("_", value).strip("._") or fallback


def _build_query_url(
    *,
    device: str | None = None,
    job: str | None = None,
    page: int | None = None,
    zoom: str | None = None,
) -> str:
    params: dict[str, str] = {}
    if device:
        params["device"] = device
    if job:
        params["job"] = job
    if page is not None and page > 0:
        params["page"] = str(page)
    if zoom and zoom != "fit" and zoom in _VALID_ZOOMS:
        params["zoom"] = zoom
    if not params:
        return "/"
    return "/?" + urlencode(params)


def _format_raw_preview(raw_bytes: bytes, language: str) -> tuple[str, bool]:
    """Return a bounded, HTML-safe textual or hex+ASCII preview of raw print bytes."""
    truncated = len(raw_bytes) > _MAX_INLINE_RAW_PREVIEW_BYTES
    sample = raw_bytes[:_MAX_INLINE_RAW_PREVIEW_BYTES]
    if not sample:
        return "(empty payload — 0 bytes)", False

    # Text-oriented command streams (ZPL, plain text) render directly if printable
    if language in ("zpl", "text", "tspl") and not sample.startswith(b"%PDF-"):
        decoded = sample.decode("utf-8", errors="replace")
        cleaned = "".join(
            ch if (ch in "\n\r\t" or 32 <= ord(ch) < 127 or ord(ch) > 159) else "."
            for ch in decoded
        )
        return cleaned, truncated

    # Binary streams (ESC/POS, PDF, PWG Raster, PNG/JPEG) use bounded 16-byte hex+ASCII rows
    lines: list[str] = []
    for off in range(0, len(sample), 16):
        chunk = sample[off : off + 16]
        hex_part = " ".join(f"{b:02X}" for b in chunk)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{off:04X}  {hex_part:<47}  |{ascii_part}|")
    return "\n".join(lines), truncated


def _completeness_badge_class(comp: RenderCompleteness) -> str:
    if comp == RenderCompleteness.COMPLETE:
        return "badge ok"
    if comp == RenderCompleteness.PARTIAL:
        return "badge warn"
    return "badge err"


def _severity_badge_class(sev: DiagnosticSeverity) -> str:
    if sev == DiagnosticSeverity.ERROR:
        return "badge err"
    if sev == DiagnosticSeverity.WARNING:
        return "badge warn"
    return "badge info"


def _render_inspector_html(
    store: PrintJobStore,
    *,
    selected_device: str | None,
    selected_job_id: str | None,
    requested_page: int,
    zoom: str,
) -> str:
    all_jobs = list(reversed(store.list_jobs()))
    device_counts: dict[str, int] = {}
    for j in all_jobs:
        device_counts[j.device_id] = device_counts.get(j.device_id, 0) + 1

    active_device = (
        selected_device if (selected_device and selected_device in device_counts) else None
    )
    filtered_jobs = [j for j in all_jobs if active_device is None or j.device_id == active_device]

    active_job: PrintJob | None = None
    if filtered_jobs:
        if selected_job_id:
            for j in filtered_jobs:
                if j.job_id == selected_job_id:
                    active_job = j
                    break
        if active_job is None:
            active_job = filtered_jobs[0]

    # Device filter bar
    filter_links: list[str] = []
    all_cls = "pill active" if active_device is None else "pill"
    filter_links.append(
        f"<a class='{all_cls}' href='{html.escape(_build_query_url(zoom=zoom))}'>"
        f"All printers ({len(all_jobs)})</a>"
    )
    for dev_id in sorted(device_counts):
        cls = "pill active" if active_device == dev_id else "pill"
        href = _build_query_url(device=dev_id, zoom=zoom)
        filter_links.append(
            f"<a class='{cls}' href='{html.escape(href)}'>"
            f"{html.escape(dev_id)} ({device_counts[dev_id]})</a>"
        )

    # Sidebar job history
    history_items: list[str] = []
    for j in filtered_jobs:
        is_sel = active_job is not None and j.job_id == active_job.job_id
        cls = "job-item selected" if is_sel else "job-item"
        href = _build_query_url(device=active_device, job=j.job_id, zoom=zoom)
        badge_cls = _completeness_badge_class(j.completeness)
        clip_tag = " <span class='badge warn'>CLIPPED</span>" if j.has_clipping else ""
        history_items.append(
            f"<a class='{cls}' href='{html.escape(href)}'>"
            f"<div class='job-row'><strong>{html.escape(j.job_id)}</strong>"
            f"<span class='{badge_cls}'>{html.escape(j.completeness.value.upper())}</span></div>"
            f"<div class='job-meta'>"
            f"<code>{html.escape(j.device_id)}</code> &middot; "
            f"{html.escape(j.language.upper())} &middot; "
            f"{j.page_count}p &times; {j.copies}c &middot; "
            f"{html.escape(j.printer_status_at_ingest.value)}{clip_tag}"
            f"</div></a>"
        )

    # Main active job panel
    if active_job is None:
        detail_html = (
            "<div class='empty-state'>"
            "<h2>No print jobs captured yet</h2>"
            "<p>Send ZPL, ESC/POS, or IPP print jobs to a VirtRig virtual printer sharing this "
            "<code>PrintJobStore</code>, then refresh this page.</p>"
            "</div>"
        )
    else:
        s = active_job.summary_dict()
        media = active_job.media
        safe_jid = html.escape(active_job.job_id)
        raw_ext = (
            "zpl"
            if active_job.language == "zpl"
            else ("pdf" if active_job.raw_bytes.startswith(b"%PDF-") else "bin")
        )
        page_count = len(active_job.pages)
        page_idx = max(0, min(requested_page, page_count - 1)) if page_count > 0 else 0

        # Zoom controls
        zoom_links: list[str] = []
        for z in _VALID_ZOOMS:
            z_label = "Fit" if z == "fit" else (f"{z}% (1:1)" if z == "100" else f"{z}%")
            z_cls = "pill active" if zoom == z else "pill"
            z_href = _build_query_url(
                device=active_device, job=active_job.job_id, page=page_idx, zoom=z
            )
            zoom_links.append(
                f"<a class='{z_cls}' href='{html.escape(z_href)}'>{html.escape(z_label)}</a>"
            )

        # Preview + page navigation
        export_links: list[str] = [
            (
                f"<a class='btn' href='/jobs/{safe_jid}/raw'>"
                f"Raw (.{raw_ext}, {len(active_job.raw_bytes):,} B)</a>"
            ),
            f"<a class='btn' href='/jobs/{safe_jid}/summary.json'>JSON metadata</a>",
        ]

        if page_count == 0:
            st_val = html.escape(active_job.printer_status_at_ingest.value)
            preview_html = (
                "<div class='empty-state err-box'>"
                "<h3>No rendered pages (job failed or blocked)</h3>"
                f"<p>Printer status at ingest: <code>{st_val}</code>. "
                "Inspect the diagnostics below to see why rendering did not produce a page.</p>"
                "</div>"
            )
            pager_html = ""
        else:
            page = active_job.pages[page_idx]
            export_links.insert(
                0,
                f"<a class='btn' href='/jobs/{safe_jid}/page/{page.page_index}.png?download=1'>"
                f"Download PNG (Page {page_idx + 1})</a>",
            )
            if page.pdf_bytes is not None:
                export_links.append(
                    f"<a class='btn' href='/jobs/{safe_jid}/page/{page.page_index}.pdf'>"
                    f"Download PDF</a>"
                )
            if page.svg_text is not None:
                export_links.append(
                    f"<a class='btn' href='/jobs/{safe_jid}/page/{page.page_index}.svg'>"
                    f"Download SVG</a>"
                )

            if zoom == "fit":
                img_style = "max-width:100%;height:auto;"
            else:
                scaled_w = max(40, round(page.width_px * (int(zoom) / 100.0)))
                img_style = f"width:{scaled_w}px;height:auto;image-rendering:pixelated;"

            # Bounded page navigation for large documents
            pager_parts: list[str] = []
            if page_count > 1:
                if page_idx > 0:
                    prev_url = _build_query_url(
                        device=active_device, job=active_job.job_id, page=page_idx - 1, zoom=zoom
                    )
                    pager_parts.append(
                        f"<a class='pill' href='{html.escape(prev_url)}'>&larr; Prev</a>"
                    )
                start_p = max(0, page_idx - (_MAX_VISIBLE_PAGE_LINKS // 2))
                end_p = min(page_count, start_p + _MAX_VISIBLE_PAGE_LINKS)
                start_p = max(0, end_p - _MAX_VISIBLE_PAGE_LINKS)
                for p_i in range(start_p, end_p):
                    p_cls = "pill active" if p_i == page_idx else "pill"
                    p_url = _build_query_url(
                        device=active_device, job=active_job.job_id, page=p_i, zoom=zoom
                    )
                    pager_parts.append(
                        f"<a class='{p_cls}' href='{html.escape(p_url)}'>{p_i + 1}</a>"
                    )
                if page_idx + 1 < page_count:
                    next_url = _build_query_url(
                        device=active_device, job=active_job.job_id, page=page_idx + 1, zoom=zoom
                    )
                    pager_parts.append(
                        f"<a class='pill' href='{html.escape(next_url)}'>Next &rarr;</a>"
                    )
                pager_html = (
                    f"<div class='toolbar'><span>Page <strong>{page_idx + 1}</strong> of "
                    f"<strong>{page_count}</strong>:</span> {''.join(pager_parts)}</div>"
                )
            else:
                pager_html = ""

            page_clip = (
                "<span class='badge warn'>CLIPPED</span>"
                if page.clipped
                else "<span class='badge ok'>IN BOUNDS</span>"
            )
            cut_badge = (
                " &middot; <span class='badge info'>CUT</span>" if page.cut_performed else ""
            )
            preview_html = (
                f"<div class='page-bar'>"
                f"<span>Page {page_idx + 1}/{page_count}: "
                f"<strong>{page.width_px} &times; {page.height_px} px</strong> "
                f"({page.width_mm:.2f} &times; {page.height_mm:.2f} mm @ {page.dpi} DPI) "
                f"{page_clip}{cut_badge}</span>"
                f"<div class='zoom-bar'><span>Zoom:</span> {''.join(zoom_links)}</div>"
                f"</div>"
                f"{pager_html}"
                f"<div class='canvas-stage'>"
                f"<img src='/jobs/{safe_jid}/page/{page.page_index}.png' "
                f"alt='Page {page_idx + 1} of {safe_jid}' loading='lazy' "
                f"style='{img_style}border:1px solid #94a3b8;background:#fff;"
                "box-shadow:0 2px 8px rgba(0,0,0,0.08)'/>"
                "</div>"
            )

        # Diagnostics list
        if active_job.diagnostics:
            diag_rows = "".join(
                f"<li><span class='{_severity_badge_class(d.severity)}'>"
                f"{html.escape(d.severity.value.upper())}</span> "
                f"<code>{html.escape(d.code)}</code>"
                f"{' (' + html.escape(d.command) + ')' if d.command else ''}"
                f"{f' @ byte {d.offset}' if d.offset is not None else ''}: "
                f"{html.escape(d.message)}</li>"
                for d in active_job.diagnostics
            )
            diags_html = (
                f"<h3>Diagnostics ({len(active_job.diagnostics)})</h3>"
                f"<ul class='diag-list'>{diag_rows}</ul>"
            )
        else:
            diags_html = "<h3>Diagnostics</h3><p class='muted'>No warnings or errors reported.</p>"

        # Bounded raw command / hex preview
        raw_preview, raw_truncated = _format_raw_preview(active_job.raw_bytes, active_job.language)
        raw_len = len(active_job.raw_bytes)
        trunc_note = (
            f" (showing first {_MAX_INLINE_RAW_PREVIEW_BYTES:,} of {raw_len:,} bytes)"
            if raw_truncated
            else f" ({raw_len:,} bytes)"
        )
        raw_html = (
            f"<details{' open' if active_job.language == 'zpl' else ''}>"
            f"<summary><strong>Original command bytes</strong>{html.escape(trunc_note)}</summary>"
            f"<pre class='code-box'>{html.escape(raw_preview)}</pre>"
            "</details>"
        )

        pbox = media.printable_box_dots
        pw_dots = pbox[2] - pbox[0]
        ph_dots = pbox[3] - pbox[1]
        ingest_status = html.escape(active_job.printer_status_at_ingest.value)
        media_desc = (
            f"{html.escape(media.media_type.value)}, {html.escape(media.orientation.value)}"
        )
        detail_html = (
            "<div class='job-header'>"
            f"<div><h2>{safe_jid} "
            f"<span class='{_completeness_badge_class(active_job.completeness)}'>"
            f"{html.escape(active_job.completeness.value.upper())}</span></h2>"
            f"<div class='muted'>Device: <code>{html.escape(active_job.device_id)}</code> &middot; "
            f"Language: <code>{html.escape(active_job.language)}</code> &middot; "
            f"Backend: <code>{html.escape(active_job.backend_name)}</code> &middot; "
            f"Status at ingest: <code>{ingest_status}</code> &middot; "
            f"Render: {s['render_duration_ms']} ms</div></div>"
            "</div>"
            "<div class='spec-grid'>"
            f"<div><span class='label'>Media</span><strong>{html.escape(media.name)}</strong>"
            f" ({media_desc})</div>"
            f"<div><span class='label'>Physical Size</span>"
            f"<strong>{media.effective_width_mm:.1f} &times; "
            f"{media.effective_height_mm:.1f} mm</strong></div>"
            f"<div><span class='label'>Resolution</span>"
            f"<strong>{media.dots_per_mm:.3f} dots/mm</strong> ({media.effective_dpi} DPI)</div>"
            f"<div><span class='label'>Printable Area</span>"
            f"<strong>{pw_dots} &times; {ph_dots} dots</strong> "
            f"({pbox[0]},{pbox[1]}&ndash;{pbox[2]},{pbox[3]})</div>"
            f"<div><span class='label'>Pages / Copies</span>"
            f"<strong>{active_job.page_count} page(s) &times; "
            f"{active_job.copies} copy(ies)</strong></div>"
            f"<div><span class='label'>Interrupted</span>"
            f"<strong>{'Yes' if active_job.interrupted else 'No'}</strong></div>"
            "</div>"
            f"<div class='export-bar'>{''.join(export_links)}</div>"
            f"{preview_html}"
            f"{diags_html}"
            f"{raw_html}"
        )

    store_kb = store.total_bytes / 1024.0
    max_mb = store.limits.max_store_bytes / (1024.0 * 1024.0)
    history_html = (
        "".join(history_items)
        if history_items
        else "<p class='muted'>No jobs match this filter.</p>"
    )
    css = (
        "*{box-sizing:border-box}"
        "body{font-family:system-ui,-apple-system,sans-serif;margin:0;"
        "background:#f1f5f9;color:#0f172a}"
        "header{background:#0f172a;color:#f8fafc;padding:14px 20px;display:flex;"
        "justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px}"
        "header h1{margin:0;font-size:1.1rem}"
        "header a{color:#93c5fd;text-decoration:none;font-size:0.9rem}"
        ".subbar{background:#fff;border-bottom:1px solid #cbd5e1;padding:10px 20px;"
        "display:flex;flex-wrap:wrap;gap:8px;align-items:center}"
        ".layout{display:grid;grid-template-columns:300px 1fr;gap:16px;"
        "padding:16px 20px;max-width:1440px;margin:0 auto}"
        "@media(max-width:860px){.layout{grid-template-columns:1fr}}"
        "aside{background:#fff;border:1px solid #cbd5e1;border-radius:8px;"
        "padding:10px;max-height:82vh;overflow:auto}"
        "main{background:#fff;border:1px solid #cbd5e1;border-radius:8px;padding:16px;min-width:0}"
        ".pill{display:inline-block;padding:4px 10px;border-radius:999px;"
        "border:1px solid #cbd5e1;background:#f8fafc;color:#1e293b;"
        "text-decoration:none;font-size:0.82rem}"
        ".pill.active{background:#1d4ed8;color:#fff;border-color:#1d4ed8}"
        ".btn{display:inline-block;padding:5px 10px;border-radius:6px;"
        "border:1px solid #94a3b8;background:#f8fafc;color:#0f172a;"
        "text-decoration:none;font-size:0.82rem}"
        ".btn:hover{background:#e2e8f0}"
        ".job-item{display:block;padding:8px 10px;border:1px solid #e2e8f0;"
        "border-radius:6px;margin-bottom:8px;text-decoration:none;color:inherit}"
        ".job-item.selected{border-color:#2563eb;background:#eff6ff}"
        ".job-row{display:flex;justify-content:space-between;align-items:center;"
        "gap:6px;font-size:0.85rem}"
        ".job-meta{font-size:0.78rem;color:#475569;margin-top:4px;word-break:break-word}"
        ".badge{display:inline-block;padding:1px 6px;border-radius:4px;"
        "font-size:0.72rem;font-weight:600}"
        ".badge.ok{background:#dcfce7;color:#166534}"
        ".badge.warn{background:#fef3c7;color:#92400e}"
        ".badge.err{background:#fee2e2;color:#991b1b}"
        ".badge.info{background:#e0f2fe;color:#075985}"
        ".spec-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));"
        "gap:8px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;"
        "padding:10px;margin:12px 0;font-size:0.84rem}"
        ".spec-grid .label{display:block;font-size:0.72rem;color:#64748b;"
        "text-transform:uppercase}"
        ".export-bar,.toolbar,.page-bar,.zoom-bar{display:flex;flex-wrap:wrap;"
        "gap:8px;align-items:center;margin:10px 0}"
        ".page-bar{justify-content:space-between;font-size:0.86rem}"
        ".canvas-stage{background:#e2e8f0;border:1px solid #cbd5e1;border-radius:6px;"
        "padding:14px;overflow:auto;max-height:70vh;text-align:center}"
        ".diag-list{padding-left:18px;font-size:0.86rem}.diag-list li{margin:4px 0}"
        ".code-box{background:#0f172a;color:#e2e8f0;padding:12px;border-radius:6px;"
        "overflow:auto;max-height:320px;font-size:0.8rem;line-height:1.4}"
        ".muted{color:#475569;font-size:0.84rem}"
        ".empty-state{padding:24px;text-align:center;color:#475569;"
        "background:#f8fafc;border-radius:6px}"
        ".err-box{border:1px solid #fecaca;background:#fef2f2;color:#7f1d1d}"
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>VirtRig Virtual Printing Lab — Inspector</title>"
        f"<style>{css}</style></head><body>"
        "<header>"
        "<h1>VirtRig Virtual Printing Lab (Read-Only Local Inspector)</h1>"
        f"<div>Stored: {store.count()}/{store.limits.max_stored_jobs} jobs "
        f"({store_kb:.1f} KiB / {max_mb:.0f} MiB, evicted: {store.evicted_count}) &middot; "
        "<a href='/jobs.json'>JSON feed</a></div>"
        "</header>"
        f"<div class='subbar'><strong>Printers:</strong> {''.join(filter_links)}</div>"
        "<div class='layout'>"
        "<aside><h3 style='margin:4px 0 10px 0;font-size:0.9rem'>"
        f"Job History ({len(filtered_jobs)})</h3>"
        f"{history_html}</aside>"
        f"<main>{detail_html}</main>"
        "</div></body></html>"
    )


class _InspectorHTTPServer(ThreadingHTTPServer):
    """Close incomplete requests before joining the standard server's workers."""

    daemon_threads = False

    def server_activate(self) -> None:
        self._clients: set[socket.socket] = set()
        self._clients_lock = threading.Lock()
        super().server_activate()

    def get_request(self) -> tuple[socket.socket, Any]:
        connection, address = super().get_request()
        with self._clients_lock:
            self._clients.add(connection)
        return connection, address

    def close_request(self, request: socket.socket | tuple[bytes, socket.socket]) -> None:
        assert isinstance(request, socket.socket)
        with self._clients_lock:
            self._clients.discard(request)
        super().close_request(request)

    def server_close(self) -> None:
        # bind() may have failed before server_activate.
        if hasattr(self, "_clients_lock"):
            with self._clients_lock:
                for client in self._clients:
                    with contextlib.suppress(OSError):
                        client.shutdown(socket.SHUT_RDWR)
        super().server_close()


class _IPv6ThreadingHTTPServer(_InspectorHTTPServer):
    address_family = socket.AF_INET6


class PrintJobInspectorServer:
    """Lightweight, optional loopback-only HTTP server to preview rendered virtual print jobs."""

    def __init__(
        self,
        store: PrintJobStore,
        *,
        host: str = "127.0.0.1",
        port: int = 0,
    ) -> None:
        if host not in _LOOPBACK_HOSTS:
            raise ValueError(
                f"PrintJobInspectorServer only allows loopback hosts ({sorted(_LOOPBACK_HOSTS)}), "
                f"got {host!r}"
            )
        self.store = store
        self.host = host
        self._requested_port = port
        self._lifecycle_lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        if self._server is None:
            raise RuntimeError("Inspector server is not running")
        addr = self._server.server_address
        host_str = addr[0].decode("ascii") if isinstance(addr[0], bytes) else str(addr[0])
        if ":" in host_str:
            return f"http://[{host_str}]:{addr[1]}"
        return f"http://{host_str}:{addr[1]}"

    @property
    def port(self) -> int:
        if self._server is None:
            raise RuntimeError("Inspector server is not running")
        return int(self._server.server_address[1])

    def start(self) -> PrintJobInspectorServer:
        store = self.store

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send(
                self,
                code: int,
                content_type: str,
                body: bytes,
                *,
                extra_headers: dict[str, str] | None = None,
                csp: str = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'",
            ) -> None:
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", csp)
                if extra_headers:
                    for hk, hv in extra_headers.items():
                        self.send_header(hk, hv)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                parsed_url = urlsplit(self.path)
                path = unquote(parsed_url.path)
                qs = parse_qs(parsed_url.query, keep_blank_values=False)

                if path == "/jobs.json":
                    dev_filter = qs.get("device", [None])[0]
                    jobs = (
                        store.list_jobs(device_id=dev_filter) if dev_filter else store.list_jobs()
                    )
                    payload = [job.summary_dict() for job in reversed(jobs)]
                    self._send(
                        HTTPStatus.OK,
                        "application/json; charset=utf-8",
                        json.dumps({"jobs": payload}, indent=2).encode("utf-8"),
                    )
                    return

                if path == "/":
                    selected_device = qs.get("device", [None])[0]
                    selected_job = qs.get("job", [None])[0]
                    raw_page = qs.get("page", ["0"])[0]
                    try:
                        req_page = max(0, int(raw_page))
                    except ValueError:
                        req_page = 0
                    req_zoom = qs.get("zoom", ["fit"])[0]
                    zoom = req_zoom if req_zoom in _VALID_ZOOMS else "fit"
                    body = _render_inspector_html(
                        store,
                        selected_device=selected_device,
                        selected_job_id=selected_job,
                        requested_page=req_page,
                        zoom=zoom,
                    )
                    self._send(HTTPStatus.OK, "text/html; charset=utf-8", body.encode("utf-8"))
                    return

                parts = [p for p in path.split("/") if p]
                if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "raw":
                    found_raw = store.get(parts[1])
                    if found_raw is None:
                        self._send(HTTPStatus.NOT_FOUND, "text/plain", b"Job not found")
                        return
                    safe_name = _safe_filename(found_raw.job_id)
                    raw_ext = (
                        "zpl"
                        if found_raw.language == "zpl"
                        else (
                            "tspl"
                            if found_raw.language == "tspl"
                            else ("pdf" if found_raw.raw_bytes.startswith(b"%PDF-") else "bin")
                        )
                    )
                    self._send(
                        HTTPStatus.OK,
                        "application/octet-stream",
                        found_raw.raw_bytes,
                        extra_headers={
                            "Content-Disposition": f'attachment; filename="{safe_name}.{raw_ext}"'
                        },
                    )
                    return

                if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "summary.json":
                    found_job = store.get(parts[1])
                    if found_job is None:
                        self._send(HTTPStatus.NOT_FOUND, "text/plain", b"Job not found")
                        return
                    safe_name = _safe_filename(found_job.job_id)
                    self._send(
                        HTTPStatus.OK,
                        "application/json; charset=utf-8",
                        json.dumps(found_job.summary_dict(), indent=2).encode("utf-8"),
                        extra_headers={
                            "Content-Disposition": f'attachment; filename="{safe_name}.json"'
                        },
                    )
                    return

                if len(parts) == 4 and parts[0] == "jobs" and parts[2] == "page":
                    found_page_job = store.get(parts[1])
                    fname = parts[3]
                    ext = ""
                    if fname.endswith(".png"):
                        ext = "png"
                    elif fname.endswith(".pdf"):
                        ext = "pdf"
                    elif fname.endswith(".svg"):
                        ext = "svg"
                    if not ext:
                        self._send(HTTPStatus.NOT_FOUND, "text/plain", b"Not found")
                        return
                    try:
                        page_idx = int(fname[: -(len(ext) + 1)])
                    except ValueError:
                        self._send(HTTPStatus.BAD_REQUEST, "text/plain", b"Invalid page index")
                        return
                    if found_page_job is None or not (0 <= page_idx < len(found_page_job.pages)):
                        self._send(HTTPStatus.NOT_FOUND, "text/plain", b"Page not found")
                        return
                    page = found_page_job.pages[page_idx]
                    safe_name = _safe_filename(found_page_job.job_id)
                    if ext == "png":
                        extra = (
                            {
                                "Content-Disposition": (
                                    f'attachment; filename="{safe_name}_page{page_idx + 1}.png"'
                                )
                            }
                            if qs.get("download", ["0"])[0] == "1"
                            else None
                        )
                        self._send(
                            HTTPStatus.OK,
                            "image/png",
                            page.png_bytes,
                            extra_headers=extra,
                        )
                        return
                    if ext == "pdf":
                        if page.pdf_bytes is None:
                            self._send(HTTPStatus.NOT_FOUND, "text/plain", b"PDF not generated")
                            return
                        self._send(
                            HTTPStatus.OK,
                            "application/pdf",
                            page.pdf_bytes,
                            extra_headers={
                                "Content-Disposition": (
                                    f'attachment; filename="{safe_name}_page{page_idx + 1}.pdf"'
                                )
                            },
                        )
                        return
                    if ext == "svg":
                        if page.svg_text is None:
                            self._send(HTTPStatus.NOT_FOUND, "text/plain", b"SVG not generated")
                            return
                        self._send(
                            HTTPStatus.OK,
                            "image/svg+xml; charset=utf-8",
                            page.svg_text.encode("utf-8"),
                            extra_headers={
                                "Content-Disposition": (
                                    f'attachment; filename="{safe_name}_page{page_idx + 1}.svg"'
                                )
                            },
                            csp="sandbox",
                        )
                        return

                self._send(HTTPStatus.NOT_FOUND, "text/plain", b"Not found")

        with self._lifecycle_lock:
            if self._server is not None:
                return self
            server_cls = _IPv6ThreadingHTTPServer if self.host == "::1" else _InspectorHTTPServer
            server = server_cls((self.host, self._requested_port), _Handler)
            thread = None
            try:
                thread = threading.Thread(
                    target=server.serve_forever,
                    name="virtrig-print-inspector",
                    daemon=True,
                )
                thread.start()
            except BaseException as exc:
                if thread is not None and thread.ident is not None:
                    with preserve_error(exc):
                        server.shutdown()
                        thread.join(timeout=3.0)
                with preserve_error(exc):
                    server.server_close()
                raise
            self._server, self._thread = server, thread
        return self

    def stop(self) -> None:
        with self._lifecycle_lock:
            if self._server is not None:
                self._server.shutdown()
                self._server.server_close()
                self._server = None
            if self._thread is not None:
                self._thread.join(timeout=3.0)
                if self._thread.is_alive():
                    raise TimeoutError("Inspector worker did not stop")
                self._thread = None

    def __enter__(self) -> PrintJobInspectorServer:
        return self.start()

    def __exit__(self, _kind: object, exc: BaseException | None, _tb: object) -> None:
        with preserve_error(exc):
            self.stop()
