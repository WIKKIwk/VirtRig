"""Optional, read-only, loopback-only local browser inspector for Virtual Printing Lab.

Security & architectural boundaries:
    - Binds strictly to loopback (``127.0.0.1`` or ``::1``); non-loopback hosts are rejected.
    - Pure Python standard library (zero extra web dependencies).
    - Strictly read-only inspection of ``PrintJobStore`` artifacts (HTML/JSON/PNG/raw);
      exposes zero VirtRig engine/fault/scenario control endpoints (preserves Issue #5).
"""

from __future__ import annotations

import html
import json
import re
import socket
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import unquote

from virtrig.printing.store import PrintJobStore

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class _IPv6ThreadingHTTPServer(ThreadingHTTPServer):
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
            ) -> None:
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Cache-Control", "no-store")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'",
                )
                if extra_headers:
                    for hk, hv in extra_headers.items():
                        self.send_header(hk, hv)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                path = unquote(self.path.split("?", 1)[0])
                if path == "/jobs.json":
                    payload = [job.summary_dict() for job in reversed(store.list_jobs())]
                    self._send(
                        HTTPStatus.OK,
                        "application/json; charset=utf-8",
                        json.dumps({"jobs": payload}, indent=2).encode("utf-8"),
                    )
                    return

                if path == "/":
                    cards: list[str] = []
                    for job in reversed(store.list_jobs()):
                        s = job.summary_dict()
                        img_html = "".join(
                            f'<img src="/jobs/{html.escape(job.job_id)}/page/{p.page_index}.png" '
                            f'alt="Page {p.page_index + 1}" '
                            f'style="border:1px solid #ccc;max-width:420px;background:#fff;'
                            f'display:block;margin:8px 0"/>'
                            for p in job.pages
                        )
                        diags_html = "".join(
                            f"<li><code>{html.escape(d.code)}</code>: {html.escape(d.message)}</li>"
                            for d in job.diagnostics
                        )
                        comp = html.escape(job.completeness.value)
                        cards.append(
                            "<section style='border:1px solid #ddd;padding:12px;margin:12px 0'>"
                            f"<h3>{html.escape(job.job_id)} "
                            f"({html.escape(job.language)} / {comp})</h3>"
                            f"<p>Device: <code>{html.escape(job.device_id)}</code> | "
                            f"Media: {s['media']['width_mm']}x{s['media']['height_mm']} mm @ "
                            f"{s['media']['dpi']} DPI | Pages: {job.page_count} | "
                            f"Copies: {job.copies} | Clipped: {job.has_clipping}</p>"
                            f"{img_html}"
                            f"<p><a href='/jobs/{html.escape(job.job_id)}/raw'>Raw bytes "
                            f"({len(job.raw_bytes)} B)</a></p>"
                            f"{'<ul>' + diags_html + '</ul>' if diags_html else ''}"
                            f"</section>"
                        )
                    body = (
                        "<!doctype html><html><head><meta charset='utf-8'>"
                        "<title>VirtRig Virtual Printing Lab — Inspector</title></head>"
                        "<body style='font-family:system-ui,sans-serif;max-width:960px;"
                        "margin:24px auto;background:#f8f9fa'>"
                        "<h1>VirtRig Virtual Printing Lab (Read-Only Local Inspector)</h1>"
                        f"<p>Stored jobs: {store.count()} | "
                        "<a href='/jobs.json'>JSON feed</a></p>"
                        f"{''.join(cards) or '<p>No print jobs captured yet.</p>'}"
                        "</body></html>"
                    )
                    self._send(HTTPStatus.OK, "text/html; charset=utf-8", body.encode("utf-8"))
                    return

                parts = [p for p in path.split("/") if p]
                if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "raw":
                    found_raw = store.get(parts[1])
                    if found_raw is None:
                        self._send(HTTPStatus.NOT_FOUND, "text/plain", b"Job not found")
                        return
                    safe_name = _SAFE_FILENAME_RE.sub("_", found_raw.job_id).strip("._") or "job"
                    self._send(
                        HTTPStatus.OK,
                        "application/octet-stream",
                        found_raw.raw_bytes,
                        extra_headers={
                            "Content-Disposition": f'attachment; filename="{safe_name}.bin"'
                        },
                    )
                    return

                if (
                    len(parts) == 4
                    and parts[0] == "jobs"
                    and parts[2] == "page"
                    and parts[3].endswith(".png")
                ):
                    found_page_job = store.get(parts[1])
                    try:
                        page_idx = int(parts[3][:-4])
                    except ValueError:
                        self._send(HTTPStatus.BAD_REQUEST, "text/plain", b"Invalid page index")
                        return
                    if found_page_job is None or not (0 <= page_idx < len(found_page_job.pages)):
                        self._send(HTTPStatus.NOT_FOUND, "text/plain", b"Page not found")
                        return
                    self._send(HTTPStatus.OK, "image/png", found_page_job.pages[page_idx].png_bytes)
                    return

                self._send(HTTPStatus.NOT_FOUND, "text/plain", b"Not found")

        server_cls: type[ThreadingHTTPServer] = (
            _IPv6ThreadingHTTPServer if self.host == "::1" else ThreadingHTTPServer
        )
        self._server = server_cls((self.host, self._requested_port), _Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="virtrig-print-inspector",
            daemon=True,
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None

    def __enter__(self) -> PrintJobInspectorServer:
        return self.start()

    def __exit__(self, *_exc: object) -> None:
        self.stop()
