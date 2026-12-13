"""Small shared rules for cleanup, including repeated cancellation on Python 3.11+."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Coroutine, Iterator
from contextlib import contextmanager
from typing import Any, TypeVar

_T = TypeVar("_T")


@contextmanager
def preserve_error(primary: BaseException | None) -> Iterator[None]:
    """Keep the operation's exception and attach the cleanup failure to its traceback."""
    try:
        yield
    except BaseException as failure:
        if primary is None:
            raise
        primary.add_note(f"Cleanup also failed: {failure!r}")
        if failure is not primary:
            for note in tuple(getattr(failure, "__notes__", ())):
                primary.add_note(note)


@contextmanager
def cleanup_on_exit(callback: Callable[[], object]) -> Iterator[None]:
    """Release on scope exit. Only a failure in this scope takes precedence."""
    try:
        yield
    except BaseException as exc:
        with preserve_error(exc):
            callback()
        raise
    else:
        callback()


def spawn(coro: Coroutine[Any, Any, _T]) -> asyncio.Task[_T]:
    """Transfer a coroutine to the loop, or close it if task creation fails."""
    try:
        return asyncio.create_task(coro)
    except BaseException:
        coro.close()
        raise


async def start_cleanup(work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
    """Create a joinable cleanup task, falling back to inline release on rejection."""
    try:
        return asyncio.create_task(work)
    except BaseException as exc:
        with preserve_error(exc):
            await work
        raise


async def finish_cleanup(
    work: Coroutine[Any, Any, None] | asyncio.Task[None], *, prefer_failure: bool = False
) -> None:
    """Join owned cleanup even after repeated cancellation.

    A transport cancels its worker as part of normal shutdown. Let that worker
    report a failed release to the transport instead of returning a cancellation
    that the transport expects and discards. Public callers retain cancellation.
    """
    task = work if isinstance(work, asyncio.Task) else await start_cleanup(work)
    cancelled: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as exc:
            if cancelled is None:
                cancelled = exc
        except BaseException:
            # Retrieve the original exception below, including any cleanup notes.
            if not task.done():
                raise
    with preserve_error(None if prefer_failure else cancelled):
        task.result()
    if cancelled is not None:
        raise cancelled


async def close_all(*operations: Callable[[], Awaitable[None]]) -> None:
    """Attempt every step in order, reporting any failures to the owner."""
    errors: list[BaseException] = []
    for operation in operations:
        try:
            await operation()
        except BaseException as exc:
            errors.append(exc)
    if len(errors) == 1:
        raise errors[0]
    if errors:
        raise BaseExceptionGroup("Multiple cleanup failures", errors)
