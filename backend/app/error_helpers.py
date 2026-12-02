"""
Purpose: Small helpers to build the two most common typed errors without boilerplate.
Input: component, step, and message_dev strings.
Output: An AppError instance (never raises).
Called by: Every component in the backend.
Calls: backend.app.contracts.errors (AppError), backend.app.contracts.vocab (ErrorCode).
If it breaks check: docs/build_guide.md section 1.2 for the AppError constructor; ensure
    validation_error and config_missing_error return, not raise, and never alter arguments.
"""

from __future__ import annotations

from typing import Final

from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode

COMPONENT: Final[str] = "C3"


def validation_error(component: str, step: str, message_dev: str) -> AppError:
    """Build a VALIDATION_ERROR AppError without raising.

    IN: component (str), step (str), message_dev (str).
    OUT: an AppError with code=VALIDATION_ERROR, retryable=False, and the caller's arguments untouched.
    FAILS-WITH: pydantic.ValidationError on blank component or step at call time, but those are programmer errors.
    """
    return AppError(
        component=component,
        step=step,
        code=ErrorCode.VALIDATION_ERROR,
        message_dev=message_dev,
        retryable=False,
    )


def config_missing_error(component: str, step: str, message_dev: str) -> AppError:
    """Build a CONFIG_MISSING AppError without raising.

    IN: component (str), step (str), message_dev (str).
    OUT: an AppError with code=CONFIG_MISSING, retryable=False, and the caller's arguments untouched.
    FAILS-WITH: pydantic.ValidationError on blank component or step at call time, but those are programmer errors.
    """
    return AppError(
        component=component,
        step=step,
        code=ErrorCode.CONFIG_MISSING,
        message_dev=message_dev,
        retryable=False,
    )
