"""C4 unit tests: the session-id gate.

Purpose: Prove `validate_session_id` accepts exactly 32 lowercase hex characters, rejects everything
    else with a typed `AppError` that never echoes the rejected value, and `new_session_id` makes
    valid, distinct ids.
Input: Valid ids and a list of hostile strings and non-string values.
Output: pytest pass/fail results.
Called by: `python scripts/verify.py --component c04`, `python scripts/verify.py`.
Calls: `backend.app.db`, `backend.app.contracts.*`.
If it breaks check: `.kiro/specs/c4-database-sandbox/requirements.md` requirement 1. Do not edit
    this file to make it pass.
"""

# ruff: noqa: I001  (import order of backend.app.db flips once C4 exists; keep lint stable)

from __future__ import annotations

import re
from typing import Any

import pytest

from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode
from backend.app.db import new_session_id, validate_session_id

GOOD = "0123456789abcdef" * 2
BAD: list[Any] = [
    "", " ", GOOD[:31], GOOD + "0", GOOD.upper(), GOOD + "\n", "\n" + GOOD, GOOD + " ", GOOD + ".", GOOD + ".db",
    GOOD[:-1] + "g", "../" + GOOD[:29], "..\\" + GOOD[:29], "/" + GOOD[:31], "C:\\" + GOOD[:29],
    GOOD[:30] + ":x", "a/" + GOOD[:30], GOOD[:31] + "\x00", GOOD[:31] + "\u0663", "\uff10" * 32,
    "CON", "aux.db", None, 7, 1.5, b"0" * 32, ["a"], {"a": 1}, True,
]  # fmt: skip


def test_valid_id_is_returned_unchanged() -> None:
    assert validate_session_id(GOOD, step="open_sandbox") == GOOD


@pytest.mark.parametrize("bad", BAD, ids=[repr(b)[:30] for b in BAD])
def test_invalid_id_raises_typed_error_without_echoing_the_value(bad: Any) -> None:
    with pytest.raises(AppError) as exc:
        validate_session_id(bad, step="open_sandbox")
    err = exc.value
    assert (err.component, err.step, err.code, err.retryable) == (
        "C4", "open_sandbox", ErrorCode.VALIDATION_ERROR, False,
    )  # fmt: skip
    if isinstance(bad, str) and len(bad) > 3:
        assert bad not in err.message_dev


def test_error_carries_the_callers_step() -> None:
    with pytest.raises(AppError) as exc:
        validate_session_id("FIXTURE-bad", step="reset_sandbox")
    assert exc.value.step == "reset_sandbox"
    assert "FIXTURE-bad" not in exc.value.message_dev


def test_new_session_id_is_valid_and_distinct() -> None:
    ids = {new_session_id() for _ in range(50)}
    assert len(ids) == 50
    assert all(re.fullmatch(r"[0-9a-f]{32}", i) for i in ids)
    assert all(validate_session_id(i, step="open_sandbox") == i for i in ids)
