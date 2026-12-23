"""Bounded, thread-safe print job storage and safe artifact export."""

from __future__ import annotations

import re
import threading
from collections import deque
from pathlib import Path

from virtrig.printing.models import PrintJob, SecurityLimits

_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_segment(value: str) -> str:
    cleaned = _SAFE_SEGMENT_RE.sub("_", value).strip("._")
    if not cleaned:
        raise ValueError(f"Unsafe or empty path segment: {value!r}")
    return cleaned


class PrintJobStore:
    """In-memory bounded FIFO store for captured and rendered print jobs.

    Enforces both ``max_stored_jobs`` and ``max_store_bytes`` so long-running
    virtual printers cannot exhaust host memory.
    """

    def __init__(self, limits: SecurityLimits | None = None) -> None:
        self._limits = limits or SecurityLimits()
        self._lock = threading.RLock()
        self._jobs: deque[PrintJob] = deque()
        self._total_bytes = 0
        self._evicted_count = 0
        self._rejected_count = 0

    def __deepcopy__(self, _memo: object) -> PrintJobStore:
        """Preserve shared store identity if embedded in a Pydantic DeviceConfig copy."""
        return self

    @property
    def limits(self) -> SecurityLimits:
        return self._limits

    @property
    def total_bytes(self) -> int:
        with self._lock:
            return self._total_bytes

    @property
    def evicted_count(self) -> int:
        with self._lock:
            return self._evicted_count

    @property
    def rejected_count(self) -> int:
        """Jobs too large to retain even in an otherwise empty store."""
        with self._lock:
            return self._rejected_count

    def add(self, job: PrintJob) -> None:
        """Append a print job, evicting oldest entries when count or byte caps are exceeded."""
        with self._lock:
            job_size = job.storage_bytes
            if job_size > self._limits.max_store_bytes:
                self._rejected_count += 1
                return
            self._jobs.append(job)
            self._total_bytes += job_size
            while len(self._jobs) > self._limits.max_stored_jobs or (
                self._total_bytes > self._limits.max_store_bytes
            ):
                oldest = self._jobs.popleft()
                self._total_bytes = max(0, self._total_bytes - oldest.storage_bytes)
                self._evicted_count += 1

    def list_jobs(self, *, device_id: str | None = None) -> list[PrintJob]:
        """Return stored jobs in chronological order, optionally filtered by ``device_id``."""
        with self._lock:
            if device_id is None:
                return list(self._jobs)
            return [j for j in self._jobs if j.device_id == device_id]

    def get(self, job_id: str) -> PrintJob | None:
        with self._lock:
            for job in self._jobs:
                if job.job_id == job_id:
                    return job
            return None

    def latest(self, *, device_id: str | None = None) -> PrintJob | None:
        with self._lock:
            for job in reversed(self._jobs):
                if device_id is None or job.device_id == device_id:
                    return job
            return None

    def count(self, *, device_id: str | None = None) -> int:
        return len(self.list_jobs(device_id=device_id))

    def clear(self) -> None:
        with self._lock:
            self._jobs.clear()
            self._total_bytes = 0

    @staticmethod
    def export_job_object(
        job: PrintJob,
        output_dir: str | Path,
        *,
        formats: tuple[str, ...] = ("png",),
        include_raw: bool = True,
    ) -> list[Path]:
        """Safely export a ``PrintJob`` into ``output_dir`` with path-traversal protection."""
        base = Path(output_dir).resolve()
        base.mkdir(parents=True, exist_ok=True)
        safe_job = _safe_segment(job.job_id)
        written: list[Path] = []

        def _safe_target(filename: str) -> Path:
            raw_path = base / filename
            if raw_path.is_symlink():
                raise ValueError(f"Refusing to write through symlink: {raw_path}")
            candidate = raw_path.resolve()
            if candidate.parent != base:
                raise ValueError(f"Refusing path outside output_dir: {candidate}")
            return candidate

        if include_raw:
            if job.language == "zpl":
                raw_ext = "zpl"
            elif job.raw_bytes.startswith(b"%PDF-"):
                raw_ext = "pdf"
            else:
                raw_ext = "bin"
            raw_path = _safe_target(f"{safe_job}.{raw_ext}")
            raw_path.write_bytes(job.raw_bytes)
            written.append(raw_path)

        for page in job.pages:
            idx = page.page_index + 1
            for fmt in formats:
                fmt_l = fmt.lower()
                if fmt_l == "png":
                    p = _safe_target(f"{safe_job}_page{idx}.png")
                    p.write_bytes(page.png_bytes)
                    written.append(p)
                elif fmt_l == "pdf" and page.pdf_bytes is not None:
                    p = _safe_target(f"{safe_job}_page{idx}.pdf")
                    p.write_bytes(page.pdf_bytes)
                    written.append(p)
                elif fmt_l == "svg" and page.svg_text is not None:
                    p = _safe_target(f"{safe_job}_page{idx}.svg")
                    p.write_text(page.svg_text, encoding="utf-8")
                    written.append(p)

        return written

    def export_job(
        self,
        job_id: str,
        output_dir: str | Path,
        *,
        formats: tuple[str, ...] = ("png",),
        include_raw: bool = True,
    ) -> list[Path]:
        """Safely export rendered job outputs into ``output_dir`` with path-traversal protection."""
        job = self.get(job_id)
        if job is None:
            raise KeyError(f"Print job not found: {job_id!r}")
        return self.export_job_object(job, output_dir, formats=formats, include_raw=include_raw)
