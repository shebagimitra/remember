"""
Purpose: Session ID validation and generation for C4's sandbox isolation.
Input: A session_id (str) or None. Output: A validated session_id or a fresh one.
Called by: backend.app.db.sandbox (SandboxManager).
Calls: backend.app.contracts.errors (AppError, validation_error), backend.app.contracts.vocab (ErrorCode),
    secrets, re, typing.
If it breaks check: docs/build_guide.md section C4; ensure no session_id value appears in error messages.
"""

from __future__ import annotations

import re
import secrets
from typing import Final

from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode

COMPONENT: Final[str] = "C4"
SESSION_ID_PATTERN: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{32}")


def validate_session_id(session_id: object, *, step: str) -> str:
    """Return session_id if it is a valid 32-char lowercase hex string; otherwise raise AppError.

    IN: session_id (any), step (str).
    OUT: the same session_id string. FAILS-WITH: AppError(component=C4, step=step,
        code=VALIDATION_ERROR, retryable=False) when session_id is not a str or does not
        fully match the pattern. message_dev names the rule, never the value.
    """
    if type(session_id) is not str or SESSION_ID_PATTERN.fullmatch(session_id) is None:
        raise AppError(
            component=COMPONENT,
            step=step,
            code=ErrorCode.VALIDATION_ERROR,
            message_dev=f"{step}: session_id must be exactly 32 lowercase hex characters",
            retryable=False,
        )
    return session_id


def new_session_id() -> str:
    """Return a fresh valid session_id using secrets.token_hex.

    IN: nothing.
    OUT: a 32-char lowercase hex string from secrets.token_hex(16); reads no clock.
    FAILS-WITH: nothing.
    """
    return secrets.token_hex(16)
