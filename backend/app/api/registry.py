"""
Purpose: In-process runtime state of the HTTP layer: per-session async locks, the bounded registry of
    check-in results, and the sets that keep background tasks alive until they finish.
Input: Session ids, result ids, dwell-wrapped result tasks, and background tasks.
Output: Lock context managers, registry lookups, and a bounded task shutdown.
Called by: backend.app.main, backend.app.api.guards, backend.app.api.routes.
Calls: backend.app.api.deps, limits, errors, standard library only. Nothing here is serialized or
    reachable from an API model, and no check-in text is ever stored.
If it breaks check: .kiro/specs/c12-api-layer/design.md (ResultRegistry, SessionGate, strong task
    references). The event loop keeps only weak references to tasks, so every task is tracked here.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Final

from backend.app.contracts.decision import CheckinResult

from .deps import ApiDependencies
from .errors import log_exception_type
from .limits import DailyCallCap, SlidingWindowLimiter

__all__ = [
    "COMPONENT",
    "POLL_BUDGET_FACTOR",
    "SHUTDOWN_GRACE_S",
    "ApiRuntime",
    "ResultEntry",
    "ResultRegistry",
    "SessionGate",
    "TaskSet",
    "build_runtime",
]

COMPONENT: Final[str] = "C12"
SHUTDOWN_GRACE_S: Final[float] = 5.0
POLL_BUDGET_FACTOR: Final[int] = 10


@dataclass
class _Slot:
    lock: asyncio.Lock
    users: int


class SessionGate:
    """One asyncio.Lock per session, dropped again when no request uses it.

    IN: lock(session_id) as an async context manager. OUT: exclusive access for that session.
    FAILS-WITH: nothing. The lock map holds only sessions with a running or waiting request.
    """

    def __init__(self) -> None:
        self._slots: dict[str, _Slot] = {}

    @asynccontextmanager
    async def lock(self, session_id: str) -> AsyncIterator[None]:
        """Hold the session's lock for the duration of the block (released on error or cancel)."""
        slot = self._slots.get(session_id)
        if slot is None:
            slot = _Slot(asyncio.Lock(), 0)
            self._slots[session_id] = slot
        slot.users += 1
        try:
            async with slot.lock:
                yield
        finally:
            slot.users -= 1
            if slot.users == 0 and self._slots.get(session_id) is slot:
                del self._slots[session_id]


@dataclass
class ResultEntry:
    """One registered check-in: the dwell wrapper, the C11 task it awaits, and the recipient."""

    task: asyncio.Task[CheckinResult]
    inner: asyncio.Task[CheckinResult]
    recipient_id: str
    nudge_id: str | None = None

    def cancel(self) -> None:
        """Cancel the dwell wrapper and the C11 result task it awaits."""
        self.task.cancel()
        self.inner.cancel()


class ResultRegistry:
    """Bounded map from (session id, result id) to a ResultEntry, oldest evicted first.

    IN: max_per_session (int >= 1); register, get, drop_session.
    OUT: entries or None. An evicted or foreign id looks exactly like an unknown id.
    FAILS-WITH: nothing. Eviction never cancels a task; the TaskSet keeps it alive.
    """

    def __init__(self, max_per_session: int) -> None:
        self._max = max_per_session
        self._entries: dict[str, OrderedDict[str, ResultEntry]] = {}

    def register(
        self,
        session_id: str,
        result_id: str,
        task: asyncio.Task[CheckinResult],
        inner: asyncio.Task[CheckinResult],
        recipient_id: str,
    ) -> None:
        """Add an entry and evict the oldest entries of the session beyond the bound."""
        entries = self._entries.setdefault(session_id, OrderedDict())
        entries[result_id] = ResultEntry(task=task, inner=inner, recipient_id=recipient_id)
        while len(entries) > self._max:
            entries.popitem(last=False)

    def get(self, session_id: str, result_id: str) -> ResultEntry | None:
        """Return the session's entry for a result id, or None."""
        entries = self._entries.get(session_id)
        if entries is None:
            return None
        return entries.get(result_id)

    def drop_session(self, session_id: str) -> list[ResultEntry]:
        """Remove and return every entry of a session."""
        entries = self._entries.pop(session_id, None)
        return list(entries.values()) if entries is not None else []


class TaskSet:
    """Strong references to tasks until they finish, with a bounded shutdown.

    IN: track(task); shutdown(grace_s). OUT: None.
    FAILS-WITH: nothing. A task that ends with an exception is logged once by type name only.
    """

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[Any]] = set()

    def track(self, task: asyncio.Task[Any]) -> None:
        """Keep `task` referenced until it is done."""
        self._tasks.add(task)
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            log_exception_type(exc)

    async def shutdown(self, grace_s: float) -> None:
        """Wait up to `grace_s` seconds for the tasks, then cancel what is still running."""
        pending = {task for task in self._tasks if not task.done()}
        if not pending:
            return
        _, still = await asyncio.wait(pending, timeout=grace_s)
        for task in still:
            task.cancel()
        if still:
            await asyncio.wait(still)


@dataclass(frozen=True)
class ApiRuntime:
    """The mutable runtime objects of one app: limits, locks, registry, and task sets."""

    limiter: SlidingWindowLimiter
    poll_limiter: SlidingWindowLimiter
    cap: DailyCallCap
    gate: SessionGate
    registry: ResultRegistry
    dwell_tasks: TaskSet
    background_tasks: TaskSet


def build_runtime(deps: ApiDependencies) -> ApiRuntime:
    """Build the runtime objects from validated dependencies.

    IN: deps (a validated ApiDependencies). OUT: ApiRuntime.
    FAILS-WITH: AppError(component C12, VALIDATION_ERROR) from a limiter or cap constructor.
    """
    settings = deps.settings
    return ApiRuntime(
        limiter=SlidingWindowLimiter(settings.limits.per_session_rate, settings.rate_window_s),
        poll_limiter=SlidingWindowLimiter(
            settings.limits.per_session_rate * POLL_BUDGET_FACTOR, settings.rate_window_s
        ),
        cap=DailyCallCap(settings.limits.daily_call_cap, deps.wall_clock),
        gate=SessionGate(),
        registry=ResultRegistry(settings.max_results_per_session),
        dwell_tasks=TaskSet(),
        background_tasks=TaskSet(),
    )
