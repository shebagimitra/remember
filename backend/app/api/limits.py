"""
Purpose: The two request budgets of the HTTP layer: a per-session sliding-window rate limit and a
    process-wide daily cap of model-call units. Both are synchronous, with no suspension point.
Input: A session id and a monotonic tick (limiter), or a unit count (cap).
Output: Nothing on admission; a typed AppError of component C12 on rejection.
Called by: backend.app.api.guards (limiter), backend.app.api.routes (cap), backend.app.main.
Calls: backend.app.api.errors, standard library only. Time arrives through injected values.
If it breaks check: .kiro/specs/c12-api-layer/design.md (Sliding-window limiter, Daily cap).
    A rejected request is never recorded and never changes a total.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final

from backend.app.contracts.vocab import ErrorCode

from .errors import api_error

__all__ = ["COMPONENT", "DailyCallCap", "SlidingWindowLimiter"]

COMPONENT: Final[str] = "C12"


class SlidingWindowLimiter:
    """Admit at most `limit` hits per session in any interval of `window_s` seconds.

    IN: limit (int >= 1), window_s (float > 0); hit(session_id, tick) with non-decreasing ticks.
    OUT: None on admission. State holds only sessions with a hit inside the window.
    FAILS-WITH: AppError(component C12, step rate_limit, code RATE_LIMIT_EXCEEDED, retryable True)
        carrying a Retry-After of at least 1 second; AppError(step validate_limiter,
        VALIDATION_ERROR) for a bad constructor argument. A rejected hit is not recorded.
    """

    def __init__(self, limit: int, window_s: float) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise api_error("validate_limiter", ErrorCode.VALIDATION_ERROR, "limit must be >= 1")
        if not isinstance(window_s, (int, float)) or isinstance(window_s, bool) or window_s <= 0:
            raise api_error("validate_limiter", ErrorCode.VALIDATION_ERROR, "window_s must be > 0")
        self._limit = limit
        self._window_s = float(window_s)
        self._hits: dict[str, deque[float]] = {}
        self._last_sweep: float | None = None

    def _sweep(self, tick: float) -> None:
        cutoff = tick - self._window_s
        for session_id in list(self._hits):
            window = self._hits[session_id]
            while window and window[0] <= cutoff:
                window.popleft()
            if not window:
                del self._hits[session_id]
        self._last_sweep = tick

    def hit(self, session_id: str, tick: float) -> None:
        """Record one request for a session or reject it.

        IN: session_id (str), tick (monotonic seconds). OUT: None.
        FAILS-WITH: AppError RATE_LIMIT_EXCEEDED (see the class docstring).
        """
        cutoff = tick - self._window_s
        window = self._hits.get(session_id)
        if window is not None:
            while window and window[0] <= cutoff:
                window.popleft()
            if not window:
                del self._hits[session_id]
                window = None
        if window is not None and len(window) >= self._limit:
            retry_after = max(1, math.ceil(window[0] + self._window_s - tick))
            raise api_error(
                "rate_limit",
                ErrorCode.RATE_LIMIT_EXCEEDED,
                "the session exceeded its request allowance",
                retryable=True,
                retry_after=retry_after,
            )
        if window is None:
            window = deque()
            self._hits[session_id] = window
        window.append(tick)
        if self._last_sweep is None or tick - self._last_sweep >= self._window_s:
            self._sweep(tick)


class DailyCallCap:
    """Count model-call units per UTC day and refuse any request that would pass the cap.

    IN: cap (int >= 1), wall_clock (returns an aware datetime); acquire(units) with units >= 1.
    OUT: None on admission. The check and the increment happen in one synchronous step.
    FAILS-WITH: AppError(component C12, step daily_cap, code DAILY_CAP_EXCEEDED, retryable False)
        and the total unchanged; AppError(step validate_cap or validate_units, VALIDATION_ERROR)
        for bad arguments.
    """

    def __init__(self, cap: int, wall_clock: Callable[[], datetime]) -> None:
        if isinstance(cap, bool) or not isinstance(cap, int) or cap < 1:
            raise api_error("validate_cap", ErrorCode.VALIDATION_ERROR, "cap must be >= 1")
        if not callable(wall_clock):
            raise api_error("validate_cap", ErrorCode.VALIDATION_ERROR, "wall_clock must be callable")
        self._cap = cap
        self._wall_clock = wall_clock
        self._day = self._wall_clock().astimezone(UTC).date()
        self._used = 0

    def acquire(self, units: int) -> None:
        """Take `units` from today's budget or reject.

        IN: units (int >= 1). OUT: None. FAILS-WITH: DAILY_CAP_EXCEEDED (see the class docstring).
        """
        if isinstance(units, bool) or not isinstance(units, int) or units < 1:
            raise api_error("validate_units", ErrorCode.VALIDATION_ERROR, "units must be >= 1")
        today = self._wall_clock().astimezone(UTC).date()
        if today != self._day:
            self._day = today
            self._used = 0
        if self._used + units > self._cap:
            raise api_error(
                "daily_cap",
                ErrorCode.DAILY_CAP_EXCEEDED,
                "the daily call cap would be exceeded",
                retryable=False,
            )
        self._used += units
