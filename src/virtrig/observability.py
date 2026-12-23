"""Structured logging and communication observability helpers."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from virtrig.events import Event, EventBus


def format_wire_preview(
    payload: bytes,
    max_bytes: int = 64,
    *,
    include_full_hex: bool = True,
) -> dict[str, Any]:
    """Return a concise, safe hex and ASCII preview of wire bytes for logs."""
    truncated = len(payload) > max_bytes
    sample = payload[:max_bytes]
    ascii_preview = "".join(chr(b) if 32 <= b < 127 else "." for b in sample)
    result: dict[str, Any] = {
        "bytes": len(payload),
        "hex": sample.hex(),
        "preview": ascii_preview,
        "truncated": truncated,
    }
    if truncated and include_full_hex:
        result["payload_hex"] = payload.hex()
    return result


class _JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        event_data = getattr(record, "virtrig_event", None)
        if isinstance(event_data, dict):
            payload.update(event_data)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", *, json_format: bool = False) -> logging.Logger:
    """Configure the ``virtrig`` logger hierarchy for CLI or test diagnostics."""
    logger = logging.getLogger("virtrig")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()
    handler = logging.StreamHandler()
    if json_format:
        handler.setFormatter(_JsonLogFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


def attach_event_logger(
    bus: EventBus,
    logger: logging.Logger | None = None,
) -> Callable[[], None]:
    """Attach a subscriber that logs VirtRig events to Python's logging framework."""
    target_logger = logger or logging.getLogger("virtrig.events")

    def _on_event(event: Event) -> None:
        extra = {
            "virtrig_event": {
                "event_kind": event.kind,
                "timestamp": round(event.timestamp, 6),
                "device_id": event.device_id,
                "connection_id": event.connection_id,
                "data": event.data,
            }
        }
        device_part = f" device={event.device_id}" if event.device_id else ""
        conn_part = f" conn={event.connection_id}" if event.connection_id else ""
        detail_part = f" {event.data}" if event.data else ""
        target_logger.info(
            "%s%s%s%s",
            event.kind,
            device_part,
            conn_part,
            detail_part,
            extra=extra,
        )

    return bus.subscribe(_on_event)
