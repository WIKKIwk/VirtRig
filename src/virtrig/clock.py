"""Clock abstractions enabling both real-time execution and deterministic virtual time."""

from __future__ import annotations

import asyncio
import heapq
import time
from typing import Protocol

# On Windows with Python <= 3.12, asyncio's event loop clock relies on
# time.monotonic() (GetTickCount64, ~15.625 ms resolution), causing
# asyncio.sleep(d) with d <= resolution to return immediately without waiting.
_LOOP_CLOCK_RESOLUTION = time.get_clock_info("monotonic").resolution


class Clock(Protocol):
    """Abstract time source for reproducible delays and timestamps."""

    def now(self) -> float:
        """Return current monotonic time in seconds."""
        ...

    async def sleep(self, seconds: float) -> None:
        """Suspend execution for ``seconds`` according to this clock."""
        ...


class SystemClock:
    """Real-time high-resolution monotonic clock backed by ``time.perf_counter``."""

    def __init__(self, *, loop_clock_resolution: float | None = None) -> None:
        self._loop_clock_resolution = (
            _LOOP_CLOCK_RESOLUTION
            if loop_clock_resolution is None
            else float(loop_clock_resolution)
        )

    def now(self) -> float:
        return time.perf_counter()

    async def sleep(self, seconds: float) -> None:
        if seconds <= 0:
            await asyncio.sleep(0)
            return

        deadline = time.perf_counter() + seconds
        remaining = seconds
        while remaining > 0:
            # Guard against coarse OS timer resolution (e.g., Windows Python 3.11/3.12)
            # where asyncio.sleep(d) with d <= loop._clock_resolution returns in 0 ms.
            sleep_for = remaining
            if self._loop_clock_resolution > 0.005 and remaining <= self._loop_clock_resolution:
                sleep_for = self._loop_clock_resolution + 0.001
            await asyncio.sleep(sleep_for)
            remaining = deadline - time.perf_counter()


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
            # A cancelled sleeper must not retain the loop until virtual time advances.
            self._waiters = [item for item in self._waiters if item[2] is not fut]
            heapq.heapify(self._waiters)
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
