"""Isolated subprocess worker for bounded, untrusted document rendering."""

from __future__ import annotations

import base64
import json
import math
import sys
from pathlib import Path

from virtrig.printing.document_renderer import (
    ColorMode,
    DocumentRenderOptions,
    render_document_in_process,
)
from virtrig.printing.media import MediaConfig, Orientation
from virtrig.printing.models import SecurityLimits


def _apply_posix_rlimits(max_seconds: float, max_output_bytes: int) -> None:
    if sys.platform == "win32":
        return
    try:
        import resource

        cpu_cap = max(2, math.ceil(max_seconds) + 1)
        soft, hard = resource.getrlimit(resource.RLIMIT_CPU)
        new_soft = cpu_cap if soft < 0 else min(soft, cpu_cap)
        new_hard = hard if hard < 0 else max(new_soft, min(hard, cpu_cap + 2))
        resource.setrlimit(resource.RLIMIT_CPU, (new_soft, new_hard))

        fsize_cap = max(16 * 1024 * 1024, max_output_bytes)
        fsoft, fhard = resource.getrlimit(resource.RLIMIT_FSIZE)
        new_fsoft = fsize_cap if fsoft < 0 else min(fsoft, fsize_cap)
        new_fhard = fhard if fhard < 0 else max(new_fsoft, min(fhard, fsize_cap))
        resource.setrlimit(resource.RLIMIT_FSIZE, (new_fsoft, new_fhard))
    except (ImportError, OSError, ValueError):
        return


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        sys.stderr.write(
            "Usage: python -m virtrig.printing._render_worker <req.json> <resp.json>\n"
        )
        return 2

    req_path = Path(args[0]).resolve()
    resp_path = Path(args[1]).resolve()
    req = json.loads(req_path.read_text(encoding="utf-8"))

    limits = SecurityLimits.model_validate(req["limits"])
    _apply_posix_rlimits(limits.max_render_seconds, limits.max_store_bytes * 2)

    doc_path = Path(req["doc_path"]).resolve()
    raw_bytes = doc_path.read_bytes()

    opt_raw = req["options"]
    media = MediaConfig.model_validate(opt_raw["media"])
    orientation = Orientation(opt_raw["orientation"]) if opt_raw.get("orientation") else None
    options = DocumentRenderOptions(
        media=media,
        dpi=int(opt_raw["dpi"]),
        orientation=orientation,
        color_mode=ColorMode(opt_raw["color_mode"]),
        copies=int(opt_raw["copies"]),
        job_name=str(opt_raw.get("job_name", "")),
        isolate_process=False,
    )

    job = render_document_in_process(
        raw_bytes,
        str(req["content_type"]),
        device_id=str(req["device_id"]),
        job_id=str(req["job_id"]),
        limits=limits,
        options=options,
    )

    response = {
        "backend_name": job.backend_name,
        "completeness": job.completeness.value,
        "copies": job.copies,
        "media": job.media.model_dump(mode="json"),
        "diagnostics": [d.to_dict() for d in job.diagnostics],
        "pages": [
            {
                "page_index": p.page_index,
                "width_px": p.width_px,
                "height_px": p.height_px,
                "dpi": p.dpi,
                "width_mm": p.width_mm,
                "height_mm": p.height_mm,
                "png_b64": base64.b64encode(p.png_bytes).decode("ascii"),
                "clipped": p.clipped,
                "extracted_texts": list(p.extracted_texts),
            }
            for p in job.pages
        ],
    }
    resp_path.write_text(json.dumps(response), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
