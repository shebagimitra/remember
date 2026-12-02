"""
Purpose: Pure helpers for the demo clock. Validate and move an injected `now`. Never read the system clock.
Input: A timezone-aware datetime (`now`), a ClockState, and a non-negative timedelta.
Output: A validated aware datetime, a ClockState, or a new ClockState with `now` moved forward.
Called by: C2 (inline replacement), C3, C4, C12, C14.
Calls: backend.app.contracts.errors (AppError, config_missing_error, validation_error),
    backend.app.contracts.interactions (ClockState), backend.app.contracts.vocab (ErrorCode).
If it breaks check: docs/build_guide.md section 1.10 for ClockState; ensure no system clock calls
    and that all helpers are pure functions of their arguments.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final

from backend.app.contracts.errors import AppError
from backend.app.contracts.interactions import ClockState
from backend.app.contracts.vocab import ErrorCode

COMPONENT: Final[str] = "C3"


def require_aware_now(now: object, *, component: str, step: str = "validate_now") -> datetime:
    """Return the datetime if it is timezone-aware; otherwise raise VALIDATION_ERROR.

    IN: now (any), component (str), step (str, default "validate_now").
    OUT: the same datetime object if it is timezone-aware (tzinfo is not None and utcoffset() not None).
    FAILS-WITH: AppError(component=component, step=step, code=VALIDATION_ERROR, retryable=False) if
        now is not a datetime, or is naive (tzinfo is None or utcoffset() returns None).
    """
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise AppError(
            component=component,
            step=step,
            code=ErrorCode.VALIDATION_ERROR,
            message_dev=f"{step}: now must be a timezone-aware datetime, got {type(now).__name__}",
            retryable=False,
        )
    return now


def clock_state_from(now: object) -> ClockState:
    """Build a ClockState from an aware datetime; raise VALIDATION_ERROR otherwise.

    IN: now (any).
    OUT: a frozen ClockState whose `now` field equals the argument.
    FAILS-WITH: AppError(component=C3, step=validate_now, code=VALIDATION_ERROR, retryable=False)
        if now is not a timezone-aware datetime.
    """
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise AppError(
            component=COMPONENT,
            step="validate_now",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev=f"validate_now: now must be a timezone-aware datetime, got {type(now).__name__}",
            retryable=False,
        )
    return ClockState(now=now)


def advance_clock(state: ClockState, delta: timedelta) -> ClockState:
    """Return a new ClockState at `state.now + delta`; preserve the UTC offset.

    IN: state (ClockState), delta (timedelta, must be zero or positive).
    OUT: a new frozen ClockState whose `now` is `state.now + delta` with the same UTC offset.
    FAILS-WITH:
        - step=validate_state: state is not a ClockState.
        - step=validate_delta: delta is not a timedelta or is negative.
        - step=advance_clock: the sum overflows datetime range (OverflowError caught).
    """
    if not isinstance(state, ClockState):
        raise AppError(
            component=COMPONENT,
            step="validate_state",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev=f"validate_state: state must be a ClockState, got {type(state).__name__}",
            retryable=False,
        )
    if not isinstance(delta, timedelta):
        raise AppError(
            component=COMPONENT,
            step="validate_delta",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev=f"validate_delta: delta must be a timedelta, got {type(delta).__name__}",
            retryable=False,
        )
    if delta.total_seconds() < 0:
        raise AppError(
            component=COMPONENT,
            step="validate_delta",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev="validate_delta: delta must be zero or positive",
            retryable=False,
        )
    try:
        new_now = state.now + delta
    except OverflowError as exc:
        raise AppError(
            component=COMPONENT,
            step="advance_clock",
            code=ErrorCode.VALIDATION_ERROR,
            message_dev=f"advance_clock: adding delta to now caused an overflow: {exc}",
            retryable=False,
        ) from None
    return ClockState(now=new_now)
