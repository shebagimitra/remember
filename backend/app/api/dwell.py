"""
Purpose: Hold every check-in outcome for the same minimum time, so the speed of a "nothing yet"
    answer never hints whether eligible notes exist. Time arrives only through injected callables.
Input: The C11 result task, a ticker, a sleeper, and the minimum dwell in seconds.
Output: The C11 result, unchanged, once the dwell has elapsed.
Called by: backend.app.api.routes (post_checkin).
Calls: asyncio (task primitives only), no clock, no sleep of its own.
If it breaks check: .kiro/specs/c12-api-layer/design.md (Minimum dwell, Property 14). The wrapper
    holds no lock, opens no sandbox, calls no model, and writes no nudge.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Final, TypeVar

__all__ = ["COMPONENT", "with_dwell"]

COMPONENT: Final[str] = "C12"

_T = TypeVar("_T")


async def with_dwell(
    inner: asyncio.Future[_T],
    ticker: Callable[[], float],
    sleeper: Callable[[float], Awaitable[None]],
    min_dwell_s: float,
) -> _T:
    """Await `inner`, then wait out whatever is left of the minimum dwell.

    IN: inner (the C11 result task), ticker (monotonic seconds), sleeper (awaits a number of
        seconds), min_dwell_s (>= 0).
    OUT: the object `inner` produced. The sleeper is called at most once, with a value greater
        than zero and at most min_dwell_s, so every outcome finishes at the same ticker time when
        `inner` finishes within the dwell.
    FAILS-WITH: the exception of `inner`, if any (C11 results never raise). When this coroutine is
        cancelled, `inner` is cancelled too and CancelledError propagates.
    """
    started = ticker()
    try:
        result = await inner
    except asyncio.CancelledError:
        inner.cancel()
        raise
    remaining = min_dwell_s - (ticker() - started)
    if remaining > 0:
        await sleeper(remaining)
    return result
