"""Structured event bus for observability, live inspection, and test assertions."""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from contextlib import ExitStack
from dataclasses import dataclass, field
from typing import Any

from virtrig._cleanup import finish_cleanup, start_cleanup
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
        self._subscribers: list[tuple[EventHandler, Callable[[], None] | None]] = []
        self._subscriber_tasks: set[asyncio.Future[None]] = set()
        self._closing = False
        self._drain_task: asyncio.Task[None] | None = None
        self._waiters: list[tuple[Callable[[Event], bool], asyncio.Future[Event]]] = []

    @property
    def pending_subscriber_tasks(self) -> int:
        """Number of currently running async subscriber tasks."""
        return len(self._subscriber_tasks)

    @property
    def in_subscriber(self) -> bool:
        return asyncio.current_task() in self._subscriber_tasks

    def subscribe(
        self, handler: EventHandler, *, on_close: Callable[[], None] | None = None
    ) -> Callable[[], None]:
        """Register a session-scoped subscriber and return its unique unsubscribe callback."""
        if self._closing:
            raise RuntimeError("Event bus is closing")
        subscription = (handler, on_close)
        self._subscribers.append(subscription)

        def unsubscribe() -> None:
            self._subscribers = [s for s in self._subscribers if s is not subscription]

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
            try:
                matches = predicate(event)
            except Exception as exc:
                fut.set_exception(exc)
                continue
            if matches:
                fut.set_result(event)
            else:
                remaining_waiters.append((predicate, fut))
        self._waiters = remaining_waiters

        # Dispatch to subscribers.
        for handler, _ in list(self._subscribers):
            try:
                result = handler(event)
            except Exception:
                _LOGGER.exception("Event subscriber raised an error for event %s", event.kind)
                continue
            if inspect.isawaitable(result):
                try:
                    asyncio.get_running_loop()
                    task = asyncio.ensure_future(result)
                except BaseException as exc:
                    if inspect.iscoroutine(result):
                        result.close()
                    if not isinstance(exc, RuntimeError):
                        raise
                    _LOGGER.exception("Could not schedule subscriber for %s", kind)
                    continue
                self._subscriber_tasks.add(task)
                task.add_done_callback(self._subscriber_done)
        return event

    def _subscriber_done(self, task: asyncio.Future[None]) -> None:
        self._subscriber_tasks.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            _LOGGER.error("Async event subscriber failed", exc_info=error)

    async def close(self) -> None:
        """Detach session subscriptions, cancel waiters and drain subscriber tasks."""
        if self._closing:
            # A subscriber finalizing inside the drain cannot join itself.
            if self._drain_task is not None and not self.in_subscriber:
                await finish_cleanup(self._drain_task)
            return
        self._closing = True
        try:
            subscriptions, self._subscribers = self._subscribers, []
            for _, fut in self._waiters:
                if not fut.done():
                    fut.cancel()
            self._waiters.clear()
            tasks = [task for task in self._subscriber_tasks if task is not asyncio.current_task()]
            for task in tasks:
                task.cancel()

            async def drain() -> None:
                with ExitStack() as cleanup:
                    for _, on_close in subscriptions:
                        if on_close is not None:
                            cleanup.callback(on_close)
                    if tasks:
                        await asyncio.gather(*tasks, return_exceptions=True)
                        self._subscriber_tasks.difference_update(tasks)

            # A direct caller may be cancelled while a subscriber is finalizing.
            # Detached recorder callbacks still belong to this close operation.
            if tasks:
                self._drain_task = await start_cleanup(drain())
                await finish_cleanup(self._drain_task)
            else:
                await drain()
        finally:
            self._drain_task = None
            self._closing = False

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
        if self._closing:
            raise RuntimeError("Event bus is closing")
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
