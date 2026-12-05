"""Structured event bus for observability, live inspection, and test assertions."""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from virtrig.clock import Clock, SystemClock

EventHandler = Callable[["Event"], Awaitable[None] | None]
_LOGGER = logging.getLogger("virtrig.events")


@dataclass(frozen=True, slots=True)
class Event:
    """Immutable timestamped event emitted by the simulation engine."""

    kind: str
    timestamp: float
    device_id: str | None = None
    connection_id: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


class EventBus:
    """In-process pub/sub event bus with bounded history and async waiting."""

    def __init__(self, clock: Clock | None = None, max_history: int = 10_000) -> None:
        self._clock: Clock = clock or SystemClock()
        self._history: deque[Event] = deque(maxlen=max_history)
        self._subscribers: list[EventHandler] = []
        self._subscriber_tasks: set[asyncio.Task[None]] = set()
        self._waiters: list[tuple[Callable[[Event], bool], asyncio.Future[Event]]] = []

    @property
    def pending_subscriber_tasks(self) -> int:
        """Number of currently running async subscriber tasks."""
        return len(self._subscriber_tasks)

    def subscribe(self, handler: EventHandler) -> Callable[[], None]:
        """Register a sync or async event subscriber. Returns an unsubscribe callback."""
        self._subscribers.append(handler)

        def unsubscribe() -> None:
            if handler in self._subscribers:
                self._subscribers.remove(handler)

        return unsubscribe

    def emit(
        self,
        kind: str,
        *,
        device_id: str | None = None,
        connection_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> Event:
        """Record an event, resolve matching waiters, and notify subscribers."""
        event = Event(
            kind=kind,
            timestamp=self._clock.now(),
            device_id=device_id,
            connection_id=connection_id,
            data=dict(data) if data is not None else {},
        )
        self._history.append(event)

        # Resolve any matching wait_for futures.
        remaining_waiters: list[tuple[Callable[[Event], bool], asyncio.Future[Event]]] = []
        for predicate, fut in self._waiters:
            if fut.done():
                continue
            if predicate(event):
                fut.set_result(event)
            else:
                remaining_waiters.append((predicate, fut))
        self._waiters = remaining_waiters

        # Dispatch to subscribers.
        for handler in list(self._subscribers):
            try:
                result = handler(event)
            except Exception:
                _LOGGER.exception("Event subscriber raised an error for event %s", event.kind)
                continue
            if inspect.isawaitable(result):
                try:
                    loop = asyncio.get_running_loop()
                    task = loop.create_task(self._consume_awaitable(result, event.kind))
                    self._subscriber_tasks.add(task)
                    task.add_done_callback(self._subscriber_tasks.discard)
                except RuntimeError:
                    pass

        return event

    @staticmethod
    async def _consume_awaitable(awaitable: Awaitable[None], event_kind: str) -> None:
        try:
            await awaitable
        except asyncio.CancelledError:
            raise
        except Exception:
            _LOGGER.exception("Async event subscriber raised an error for event %s", event_kind)

    async def close(self) -> None:
        """Cancel pending waiters and await/cancel any in-flight async subscriber tasks."""
        for _, fut in self._waiters:
            if not fut.done():
                fut.cancel()
        self._waiters.clear()

        tasks = list(self._subscriber_tasks)
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._subscriber_tasks.clear()

    def history(
        self,
        *,
        kind: str | None = None,
        device_id: str | None = None,
    ) -> list[Event]:
        """Return recorded events, optionally filtered by kind and/or device_id."""
        events = list(self._history)
        if kind is not None:
            events = [ev for ev in events if ev.kind == kind]
        if device_id is not None:
            events = [ev for ev in events if ev.device_id == device_id]
        return events

    def clear_history(self) -> None:
        """Clear recorded event history."""
        self._history.clear()

    async def wait_for(
        self,
        predicate: Callable[[Event], bool],
        *,
        timeout: float = 5.0,  # noqa: ASYNC109
        include_history: bool = False,
    ) -> Event:
        """Wait until an event matching ``predicate`` is emitted (or exists in history)."""
        if include_history:
            for existing in self._history:
                if predicate(existing):
                    return existing

        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Event] = loop.create_future()
        self._waiters.append((predicate, fut))
        try:
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._waiters = [(p, f) for p, f in self._waiters if f is not fut]
