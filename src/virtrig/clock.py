"""Clock abstractions enabling both real-time execution and deterministic virtual time."""

from __future__ import annotations

import asyncio
import heapq
import time
from typing import Protocol


class Clock(Protocol):
    """Abstract time source for reproducible delays and timestamps."""

    def now(self) -> float:
        """Return current monotonic time in seconds."""
        ...

    async def sleep(self, seconds: float) -> None:
        """Suspend execution for ``seconds`` according to this clock."""
        ...


class SystemClock:
    """Real-time monotonic clock backed by ``time.monotonic`` and ``asyncio.sleep``."""

    def now(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        if seconds <= 0:
            await asyncio.sleep(0)
            return
        await asyncio.sleep(seconds)


class ManualClock:
    """Controllable deterministic clock for unit and scenario testing.

    Calling ``sleep(seconds)`` suspends the caller until ``advance(delta)`` moves
    the virtual time to or past the scheduled wake-up timestamp.
    """

    def __init__(self, initial_time: float = 0.0) -> None:
        self._now = float(initial_time)
        self._waiters: list[tuple[float, int, asyncio.Future[None]]] = []
        self._seq = 0

    def now(self) -> float:
        return self._now

    async def sleep(self, seconds: float) -> None:
        if seconds <= 0:
            await asyncio.sleep(0)
            return
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[None] = loop.create_future()
        wake_at = self._now + seconds
        self._seq += 1
        heapq.heappush(self._waiters, (wake_at, self._seq, fut))
        try:
            await fut
        except asyncio.CancelledError:
            if not fut.done():
                fut.cancel()
            raise

    async def advance(self, seconds: float) -> float:
        """Advance virtual time by ``seconds`` and wake all due sleepers."""
        if seconds < 0:
            raise ValueError("Cannot advance ManualClock backwards")
        self._now += seconds
        while self._waiters and self._waiters[0][0] <= self._now:
            _, _, fut = heapq.heappop(self._waiters)
            if not fut.done():
                fut.set_result(None)
        # Yield control so newly awakened coroutines can run.
        await asyncio.sleep(0)
        return self._now

    @property
    def pending_sleepers(self) -> int:
        """Count of non-cancelled sleepers waiting on this clock."""
        return sum(1 for _, _, fut in self._waiters if not fut.done())
